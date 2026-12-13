/**
 * Deterministic, seamlessly tileable (toroidal wrap) procedural oil-painting
 * impasto brushstroke texture generator for F3 object-space plank-aligned shading.
 *
 * Channels (RGBA8):
 *   R = normalized impasto stroke height / paint thickness value (centered ~0.5)
 *   G = finite-difference ridge slope dH/du (along plank direction +U, centered at 128)
 *   B = finite-difference ridge slope dH/dv (across plank courses +V, centered at 128)
 *   A = warm/cool pigment dab load variation (centered ~0.5)
 */

const LUT_SIZE = 2048;
const LUT_MASK = LUT_SIZE - 1;
const TWO_PI = Math.PI * 2;
const RAD_TO_LUT = LUT_SIZE / TWO_PI;
const SIN_LUT = new Float32Array(LUT_SIZE);
for (let i = 0; i < LUT_SIZE; i++) {
  SIN_LUT[i] = Math.sin((i / LUT_SIZE) * TWO_PI);
}

function fastSin(rad) {
  return SIN_LUT[((rad * RAD_TO_LUT) | 0) & LUT_MASK];
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function nextRand() {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function smoothstep(edge0, edge1, x) {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)));
  return t * t * (3 - 2 * t);
}

function clamp01(x) {
  return x < 0 ? 0 : (x > 1 ? 1 : x);
}

function toroidalSmoothSeparable(src, size, sideWeight) {
  const centerWeight = 1 - 2 * sideWeight;
  const tmp = new Float32Array(size * size);
  const dst = new Float32Array(size * size);
  const mask = size - 1;
  const isPow2 = (size & mask) === 0;

  for (let y = 0; y < size; y++) {
    const row = y * size;
    for (let x = 0; x < size; x++) {
      const xm1 = isPow2 ? ((x - 1) & mask) : ((x - 1 + size) % size);
      const xp1 = isPow2 ? ((x + 1) & mask) : ((x + 1) % size);
      tmp[row + x] =
        src[row + xm1] * sideWeight +
        src[row + x] * centerWeight +
        src[row + xp1] * sideWeight;
    }
  }

  for (let y = 0; y < size; y++) {
    const ym1 = (isPow2 ? ((y - 1) & mask) : ((y - 1 + size) % size)) * size;
    const y0 = y * size;
    const yp1 = (isPow2 ? ((y + 1) & mask) : ((y + 1) % size)) * size;
    for (let x = 0; x < size; x++) {
      dst[y0 + x] =
        tmp[ym1 + x] * sideWeight +
        tmp[y0 + x] * centerWeight +
        tmp[yp1 + x] * sideWeight;
    }
  }
  return dst;
}

function normalizeAroundHalf(buf, targetStd) {
  const n = buf.length;
  let sum = 0;
  for (let i = 0; i < n; i++) sum += buf[i];
  const mean = sum / n;
  let varSum = 0;
  for (let i = 0; i < n; i++) {
    const d = buf[i] - mean;
    varSum += d * d;
  }
  const std = Math.sqrt(varSum / n);
  const scale = std > 1e-6 ? targetStd / std : 1.0;
  for (let i = 0; i < n; i++) {
    buf[i] = clamp01(0.5 + (buf[i] - mean) * scale);
  }
}

/**
 * Generates deterministic toroidal RGBA8 pixel data for the impasto brush texture.
 * @param {number} seed
 * @param {number} size
 * @returns {Uint8Array}
 */
export function generateImpastoBrushData(seed = 1337, size = 512) {
  const rand = mulberry32(seed);
  const total = size * size;
  const heightBuf = new Float32Array(total);
  const pigmentBuf = new Float32Array(total);
  heightBuf.fill(0.5);
  pigmentBuf.fill(0.5);

  const mask = size - 1;
  const isPow2 = (size & mask) === 0;

  // 420 overlapping elongated flat-bristle oil brushstrokes across 3 painterly passes:
  //   Pass 0 (110): broad under-impasto dabs establishing macro oil planes
  //   Pass 1 (200): primary flat-bristle hull-plank strokes
  //   Pass 2 (110): crisp finishing impasto dabs & bristle ridges
  const layers = [
    {
      count: 110,
      rxMin: 0.18 * size,
      rxMax: 0.34 * size,
      aspectMin: 4.0,
      aspectMax: 6.2,
      opacityMin: 0.44,
      opacityMax: 0.68,
      bristleDepth: 0.24,
      edgeBeadGain: 0.17,
      endRidgeGain: 0.18,
      tiltRad: 0.065,
    },
    {
      count: 200,
      rxMin: 0.12 * size,
      rxMax: 0.25 * size,
      aspectMin: 4.2,
      aspectMax: 6.8,
      opacityMin: 0.50,
      opacityMax: 0.76,
      bristleDepth: 0.30,
      edgeBeadGain: 0.21,
      endRidgeGain: 0.24,
      tiltRad: 0.078,
    },
    {
      count: 110,
      rxMin: 0.08 * size,
      rxMax: 0.18 * size,
      aspectMin: 4.0,
      aspectMax: 7.0,
      opacityMin: 0.46,
      opacityMax: 0.72,
      bristleDepth: 0.34,
      edgeBeadGain: 0.24,
      endRidgeGain: 0.28,
      tiltRad: 0.085,
    },
  ];

  for (let li = 0; li < layers.length; li++) {
    const cfg = layers[li];
    for (let s = 0; s < cfg.count; s++) {
      const cx = rand() * size;
      const cy = rand() * size;
      const rx = cfg.rxMin + rand() * (cfg.rxMax - cfg.rxMin);
      const aspect = cfg.aspectMin + rand() * (cfg.aspectMax - cfg.aspectMin);
      const ry = Math.max(2.5, rx / aspect);

      const angle = (rand() * 2 - 1) * cfg.tiltRad;
      const cosA = Math.cos(angle);
      const sinA = Math.sin(angle);

      const strokeHeight = 0.14 + rand() * 0.72;
      const strokePigment = 0.10 + rand() * 0.80;
      const strokeOpacity = cfg.opacityMin + rand() * (cfg.opacityMax - cfg.opacityMin);

      // Per-stroke flat-bristle striation frequencies & longitudinal paint-load wave
      const bristleFreq = (4.5 + rand() * 6.5) * Math.PI;
      const bristlePhase = rand() * TWO_PI;
      const bristlePhase2 = rand() * TWO_PI;
      const longFreq = (2.2 + rand() * 2.8) * Math.PI;
      const longPhase = rand() * TWO_PI;
      const tailSign = rand() < 0.5 ? 1.0 : -1.0;

      const boundX = Math.ceil(Math.abs(rx * cosA) + Math.abs(ry * sinA)) + 1;
      const boundY = Math.ceil(Math.abs(rx * sinA) + Math.abs(ry * cosA)) + 1;
      const minX = Math.floor(cx) - boundX;
      const maxX = Math.ceil(cx) + boundX;
      const minY = Math.floor(cy) - boundY;
      const maxY = Math.ceil(cy) + boundY;

      const invRx = 1.0 / rx;
      const invRy = 1.0 / ry;

      for (let iy = minY; iy <= maxY; iy++) {
        const dy = iy - cy;
        const wy = isPow2 ? (iy & mask) : (((iy % size) + size) % size);
        const rowOff = wy * size;

        for (let ix = minX; ix <= maxX; ix++) {
          const dx = ix - cx;
          const lx = dx * cosA + dy * sinA;
          const ly = -dx * sinA + dy * cosA;
          const nx = lx * invRx;
          const ny = ly * invRy;

          const ax = nx < 0 ? -nx : nx;
          const ay = ny < 0 ? -ny : ny;
          if (ax >= 1.0 || ay >= 1.0) continue;

          // Rounded flat/filbert brush tip envelope
          const corner = ax * ax * 0.60 + ay * ay;
          if (corner >= 1.08) continue;

          // Asymmetric paint lay-down / feathered bristle lift-off along U
          const uDir = nx * tailSign;
          const tipTaper = uDir > 0
            ? smoothstep(1.0, 0.58, uDir)
            : smoothstep(1.0, 0.78, -uDir);
          const sideTaper = smoothstep(1.0, 0.62, ay);
          const cornerTaper = smoothstep(1.08, 0.82, corner);
          const env = tipTaper * sideTaper * cornerTaper;
          if (env <= 0.002) continue;

          // Multi-harmonic bristle grooves running along U with slight organic wave
          const wave = 0.28 * fastSin(nx * Math.PI + bristlePhase2);
          const b1 = fastSin(ny * bristleFreq + bristlePhase + wave);
          const b2 = fastSin(ny * bristleFreq * 2.07 + bristlePhase2);
          const bristle = 0.5 + 0.30 * b1 + 0.16 * b2;

          // Dry-brush bristle breakup near the lift-off tail
          const tailFeather = uDir > 0.35
            ? (1.0 - 0.36 * smoothstep(0.35, 1.0, uDir) * (1.0 - bristle))
            : 1.0;

          // Impasto paint ridge pushed to the outer lateral borders of the flat brush
          const dEdge = (ay - 0.72) * 3.8;
          const eBell = 1.0 - dEdge * dEdge;
          const edgeBead = eBell > 0 ? (eBell * eBell * eBell * cfg.edgeBeadGain) : 0.0;

          // Impasto paint bead at the brush lay-down / termination end + hand-pressure ripple along U
          const dEnd = (uDir + 0.72) * 4.2;
          const endBell = 1.0 - dEnd * dEnd;
          const endRidge = endBell > 0 ? (endBell * endBell * endBell * cfg.endRidgeGain) : 0.0;
          const pressureRipple = fastSin(nx * longFreq + longPhase) * 0.11;

          const hSample = strokeHeight
            + (bristle - 0.5) * cfg.bristleDepth
            + edgeBead
            + endRidge
            + pressureRipple;

          const alpha = env * tailFeather * strokeOpacity;
          const pigAlpha = alpha * 0.82;

          const wx = isPow2 ? (ix & mask) : (((ix % size) + size) % size);
          const idx = rowOff + wx;

          heightBuf[idx] = heightBuf[idx] * (1.0 - alpha) + hSample * alpha;
          pigmentBuf[idx] = pigmentBuf[idx] * (1.0 - pigAlpha) + strokePigment * pigAlpha;
        }
      }
    }
  }

  // Gentle toroidal smoothing so impasto ridges have clean, alias-free derivatives
  const smoothH = toroidalSmoothSeparable(heightBuf, size, 0.14);
  const smoothP = toroidalSmoothSeparable(pigmentBuf, size, 0.16);

  normalizeAroundHalf(smoothH, 0.19);
  normalizeAroundHalf(smoothP, 0.18);

  // Compute toroidal Sobel finite-difference ridge slopes (dH/du, dH/dv)
  const dU = new Float32Array(total);
  const dV = new Float32Array(total);
  let uSqSum = 0;
  let vSqSum = 0;

  for (let y = 0; y < size; y++) {
    const ym1 = (isPow2 ? ((y - 1) & mask) : ((y - 1 + size) % size)) * size;
    const y0 = y * size;
    const yp1 = (isPow2 ? ((y + 1) & mask) : ((y + 1) % size)) * size;
    for (let x = 0; x < size; x++) {
      const xm1 = isPow2 ? ((x - 1) & mask) : ((x - 1 + size) % size);
      const xp1 = isPow2 ? ((x + 1) & mask) : ((x + 1) % size);

      const tl = smoothH[ym1 + xm1];
      const tc = smoothH[ym1 + x];
      const tr = smoothH[ym1 + xp1];
      const ml = smoothH[y0 + xm1];
      const mr = smoothH[y0 + xp1];
      const bl = smoothH[yp1 + xm1];
      const bc = smoothH[yp1 + x];
      const br = smoothH[yp1 + xp1];

      const gx = (tr + 2.0 * mr + br - tl - 2.0 * ml - bl) * 0.125;
      const gy = (bl + 2.0 * bc + br - tl - 2.0 * tc - tr) * 0.125;

      const idx = y0 + x;
      dU[idx] = gx;
      dV[idx] = gy;
      uSqSum += gx * gx;
      vSqSum += gy * gy;
    }
  }

  // Preserve physical horizontal stroke anisotropy while keeping G(dU) well-resolved in 8-bit
  const rmsAll = Math.sqrt((uSqSum + vSqSum) / total);
  const rmsU = Math.sqrt(uSqSum / total);
  const gainV = rmsAll > 1e-6 ? 0.34 / rmsAll : 1.0;
  const gainU = rmsU > 1e-6 ? Math.min(gainV * 2.4, 0.22 / rmsU) : gainV;

  const pixels = new Uint8Array(total * 4);
  for (let i = 0; i < total; i++) {
    const o = i * 4;
    pixels[o] = Math.max(0, Math.min(255, Math.round(smoothH[i] * 255)));
    pixels[o + 1] = Math.max(0, Math.min(255, Math.round(128 + dU[i] * gainU * 127)));
    pixels[o + 2] = Math.max(0, Math.min(255, Math.round(128 + dV[i] * gainV * 127)));
    pixels[o + 3] = Math.max(0, Math.min(255, Math.round(smoothP[i] * 255)));
  }

  return pixels;
}

/**
 * Creates and uploads the mipmapped, anisotropically filtered 512x512 RGBA8
 * impasto brushstroke texture to WebGL2.
 *
 * @param {WebGL2RenderingContext} gl
 * @param {number} [seed=1337]
 * @param {number} [size=512]
 * @returns {{ texture: WebGLTexture, size: number, byteLength: number }}
 */
export function createImpastoBrushTexture(gl, seed = 1337, size = 512) {
  const pixels = generateImpastoBrushData(seed, size);

  const texture = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, texture);
  gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  gl.texImage2D(
    gl.TEXTURE_2D,
    0,
    gl.RGBA8,
    size,
    size,
    0,
    gl.RGBA,
    gl.UNSIGNED_BYTE,
    pixels
  );
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.generateMipmap(gl.TEXTURE_2D);

  const anisoExt =
    gl.getExtension('EXT_texture_filter_anisotropic') ||
    gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic') ||
    gl.getExtension('MOZ_EXT_texture_filter_anisotropic');
  if (anisoExt) {
    const maxAniso = gl.getParameter(anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT) || 1;
    gl.texParameterf(
      gl.TEXTURE_2D,
      anisoExt.TEXTURE_MAX_ANISOTROPY_EXT,
      Math.min(8, maxAniso)
    );
  }

  gl.bindTexture(gl.TEXTURE_2D, null);

  return {
    texture,
    size,
    byteLength: Math.round(size * size * 4 * 1.3333),
  };
}
