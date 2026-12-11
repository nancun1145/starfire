/**
 * Module 1 (Track B Advanced): 3 Free 3D Whitebox Auxiliary Channels
 * Reusable WebGL2 / PixiJS v7 Interactive Module
 *
 * Exposes:
 *   window.TechLabM1 = { create(containerEl, options) -> instance }
 *
 * Instance API:
 *   - ready: Promise<instance>
 *   - setHour(h)          // 5.5 .. 19.0 (continuous Dawn -> Noon -> Dusk interpolation)
 *   - setLongShadows(b)   // toggle 3D raytraced directional long shadows ON / OFF
 *   - setShowIds(b)       // toggle pixel-exact Object-ID overlay & contours
 *   - setShowPaths(b)     // toggle 3D ground-projected walking paths & depth ticks
 *   - setSelectedId(id)   // programmatically highlight a specific Object-ID hotzone (0..9)
 *   - setTime(t)          // deterministic animation time in seconds (pauses auto-advance if autoplay=false)
 *   - setAutoPlay(b)      // enable / disable continuous requestAnimationFrame walking loop
 *   - renderOnce()        // synchronous deterministic WebGL2 render pass
 *   - getStats()          // returns live state, active hotzone, walker 3D projections, WebGL backend
 *   - destroy()           // cleanly disposes PixiJS renderer, textures, listeners, DOM
 */
(function (global) {
  'use strict';

  const STAGE_W = 1280;
  const STAGE_H = 720;

  const MODULE_BASE_URL = (function () {
    try {
      if (document.currentScript && document.currentScript.src) {
        return new URL('./', document.currentScript.src).href;
      }
    } catch (_) {}
    return './m1_whitebox_aovs/';
  })();

  // -------------------------------------------------------------------------
  // GLSL Fragment Shader: Continuous 3-Angle Sun Long Shadows + Object-ID Overlay & Hotzone Highlight
  // -------------------------------------------------------------------------
  const M1_AOV_FRAG = `
    precision highp float;

    varying vec2 vTextureCoord;
    uniform sampler2D uSampler;
    uniform vec4 inputSize;
    uniform vec4 outputFrame;

    uniform sampler2D uShadowMap;
    uniform sampler2D uObjectIdMap;

    uniform vec2 uStageSize;
    uniform vec3 uShadowWeights;    // R=Dawn, G=Noon, B=Dusk (sum = 1.0)
    uniform float uLongShadowsOn;   // 1.0 = ON, 0.0 = OFF (flat A/B comparison)
    uniform float uShadowStrength;  // directional shadow contrast [0..1]
    uniform vec3 uSunTint;          // warm direct-sun color multiplier
    uniform vec3 uShadowTint;       // cool sky-fill shadow color multiplier
    uniform vec3 uFlatTint;         // uniform grade when long shadows OFF
    uniform vec3 uSkyTint;          // atmospheric sky color grade
    uniform float uSunSideX;        // +1 = East (right, Dawn), -1 = West (left, Dusk), 0 = Noon
    uniform float uWarmHaze;        // subtle low-sun atmospheric glow

    uniform float uShowIds;         // 1.0 = show semantic Object-ID overlay
    uniform float uHoverId;         // 0 = none, 1..9 = hovered hotzone ID
    uniform float uSelectedId;      // 0 = none, 1..9 = clicked/locked hotzone ID

    vec3 idPalette(float id) {
      if (id < 0.5) return vec3(0.086, 0.133, 0.227); // 0 sky
      if (id < 1.5) return vec3(0.494, 0.620, 0.376); // 1 terrain_cliffs
      if (id < 2.5) return vec3(0.180, 0.659, 0.839); // 2 river_water
      if (id < 3.5) return vec3(0.933, 0.776, 0.282); // 3 bridge_deck_road
      if (id < 4.5) return vec3(1.000, 0.322, 0.282); // 4 bridge_front_parapet
      if (id < 5.5) return vec3(0.800, 0.439, 0.910); // 5 acropolis_walls_houses
      if (id < 6.5) return vec3(1.000, 0.659, 0.165); // 6 sun_temple_sanctuary
      if (id < 7.5) return vec3(0.361, 0.878, 0.682); // 7 harbor_warehouses
      if (id < 8.5) return vec3(0.659, 0.494, 0.306); // 8 pier_and_posts
      return vec3(0.345, 0.478, 1.000);               // 9 moored_galley
    }

    float readId(vec2 uv) {
      return floor(texture2D(uObjectIdMap, clamp(uv, 0.0, 1.0)).r * 255.0 + 0.5);
    }

    void main(void) {
      vec4 base = texture2D(uSampler, vTextureCoord);
      vec2 scenePx = vTextureCoord * inputSize.xy + outputFrame.xy;
      vec2 uv = clamp(scenePx / uStageSize, 0.0, 1.0);
      vec2 texel = 1.0 / uStageSize;

      float objId = readId(uv);
      bool isSky = objId < 0.5;

      vec3 col = base.rgb;

      if (isSky) {
        // Sky is never shadowed by ground cast shadows; receives smooth Dawn/Noon/Dusk sky grade
        col = base.rgb * uSkyTint;
        if (uWarmHaze > 0.001) {
          float horizon = smoothstep(0.0, 0.42, uv.y);
          float sideGlow = clamp(0.5 + 0.5 * uSunSideX * (uv.x * 2.0 - 1.0), 0.0, 1.0);
          vec3 hazeCol = mix(vec3(1.0, 0.72, 0.44), vec3(1.0, 0.56, 0.32), step(0.0, -uSunSideX));
          col += hazeCol * (horizon * sideGlow * uWarmHaze * 0.18);
        }
      } else if (uLongShadowsOn > 0.5) {
        // Soft 5-tap painterly penumbra over single packed RGB shadow map (R=Dawn, G=Noon, B=Dusk)
        vec2 shOff = texel * 1.65;
        vec3 shRGB =
          texture2D(uShadowMap, uv).rgb * 0.40 +
          texture2D(uShadowMap, clamp(uv + vec2( shOff.x, 0.0), 0.0, 1.0)).rgb * 0.15 +
          texture2D(uShadowMap, clamp(uv + vec2(-shOff.x, 0.0), 0.0, 1.0)).rgb * 0.15 +
          texture2D(uShadowMap, clamp(uv + vec2(0.0,  shOff.y), 0.0, 1.0)).rgb * 0.15 +
          texture2D(uShadowMap, clamp(uv + vec2(0.0, -shOff.y), 0.0, 1.0)).rgb * 0.15;
        float sunVis = clamp(dot(shRGB, uShadowWeights), 0.0, 1.0);
        // Slightly soften shadow transition while preserving crisp architectural silhouettes
        float litFactor = smoothstep(0.04, 0.94, sunVis);

        vec3 litCol = base.rgb * uSunTint;
        // Subtle directional warm sheen on sunlit architecture & river
        float luma = dot(base.rgb, vec3(0.299, 0.587, 0.114));
        vec3 shadowBase = base.rgb * uShadowTint;
        // Cool atmospheric fill lift in deep shadows so brushwork remains rich, never crushed black
        vec3 coolBounce = vec3(luma) * uShadowTint * 1.12;
        vec3 shCol = mix(shadowBase, coolBounce, 0.24);

        vec3 graded = mix(shCol, litCol, litFactor);
        // Blend between flat lighting and full directional contrast by uShadowStrength
        col = mix(base.rgb * uFlatTint, graded, uShadowStrength);

        // Subtle atmospheric horizon scattering on sun side at low Dawn/Dusk elevations
        if (uWarmHaze > 0.001) {
          float distHaze = smoothstep(0.55, 0.18, uv.y);
          float sideGlow = clamp(0.5 + 0.5 * uSunSideX * (uv.x * 2.0 - 1.0), 0.0, 1.0);
          vec3 hazeCol = vec3(1.0, 0.68, 0.38);
          col = mix(col, col + hazeCol * 0.16, distHaze * sideGlow * uWarmHaze * (0.45 + 0.55 * litFactor));
        }
      } else {
        // Long Shadows OFF: flat uniform time-of-day tint (instant A/B visual comparison!)
        col = base.rgb * uFlatTint;
      }

      // Optional Object-ID Semantic Overlay
      if (uShowIds > 0.5 && !isSky) {
        vec3 pal = idPalette(objId);
        float idL = readId(uv - vec2(texel.x, 0.0));
        float idR = readId(uv + vec2(texel.x, 0.0));
        float idU = readId(uv - vec2(0.0, texel.y));
        float idD = readId(uv + vec2(0.0, texel.y));
        float isBorder = step(0.5, abs(objId - idL) + abs(objId - idR) + abs(objId - idU) + abs(objId - idD));
        float blendAmt = (abs(objId - 4.0) < 0.5) ? 0.58 : 0.36;
        col = mix(col, pal, blendAmt);
        col = mix(col, vec3(0.06, 0.08, 0.11), isBorder * 0.78);
      }

      // Pixel-Exact Hover / Selected Hotzone Highlight (zero-AA contour from object_id.png)
      float activeId = (uSelectedId > 0.5) ? uSelectedId : uHoverId;
      if (activeId > 0.5 && abs(objId - activeId) < 0.5) {
        bool isLocked = (uSelectedId > 0.5 && abs(activeId - uSelectedId) < 0.5);
        vec3 hiCol = isLocked ? vec3(1.0, 0.84, 0.32) : vec3(0.58, 0.94, 1.0);
        // 2px crisp inner contour
        float e1 =
          abs(readId(uv - vec2(texel.x, 0.0)) - activeId) +
          abs(readId(uv + vec2(texel.x, 0.0)) - activeId) +
          abs(readId(uv - vec2(0.0, texel.y)) - activeId) +
          abs(readId(uv + vec2(0.0, texel.y)) - activeId);
        float e2 =
          abs(readId(uv - vec2(texel.x * 2.0, 0.0)) - activeId) +
          abs(readId(uv + vec2(texel.x * 2.0, 0.0)) - activeId) +
          abs(readId(uv - vec2(0.0, texel.y * 2.0)) - activeId) +
          abs(readId(uv + vec2(0.0, texel.y * 2.0)) - activeId);
        float border = step(0.5, e1 + e2);
        col = mix(col, hiCol, isLocked ? 0.24 : 0.16);
        col = mix(col, hiCol, border * (isLocked ? 0.92 : 0.78));
      }

      gl_FragColor = vec4(clamp(col, 0.0, 1.0), base.a);
    }
  `;

  // -------------------------------------------------------------------------
  // Helper: Compute Continuous Sun Lighting Parameters for hour in [5.5, 19.0]
  // -------------------------------------------------------------------------
  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function smoothstep(e0, e1, x) {
    const t = clamp((x - e0) / (e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function lerp3(a, b, t) {
    return [
      a[0] + (b[0] - a[0]) * t,
      a[1] + (b[1] - a[1]) * t,
      a[2] + (b[2] - a[2]) * t,
    ];
  }

  function computeHourLighting(hour) {
    const h = clamp(Number(hour) || 12.0, 5.5, 19.0);
    // Anchor keyframes: Dawn = 6.2, Noon = 12.5, Dusk = 18.2
    let wDawn = 0;
    let wNoon = 0;
    let wDusk = 0;
    let phaseLabel = 'Noon';

    if (h <= 12.5) {
      const t = smoothstep(6.2, 12.2, h);
      wDawn = 1.0 - t;
      wNoon = t;
      wDusk = 0.0;
      phaseLabel = t < 0.35 ? 'Dawn' : t < 0.75 ? 'Morning' : 'Noon';
    } else {
      const t = smoothstep(12.8, 18.2, h);
      wDawn = 0.0;
      wNoon = 1.0 - t;
      wDusk = t;
      phaseLabel = t < 0.25 ? 'Noon' : t < 0.68 ? 'Afternoon' : 'Dusk';
    }

    // Keyframe lighting palettes (calibrated so Style E oil painting stays rich & painterly)
    const DAWN = {
      sunTint:    [1.19, 1.02, 0.84],
      shadowTint: [0.43, 0.49, 0.70],
      flatTint:   [0.98, 0.90, 0.84],
      skyTint:    [1.08, 0.94, 0.86],
      strength:   0.92,
      haze:       0.85,
    };
    const NOON = {
      sunTint:    [1.06, 1.04, 1.00],
      shadowTint: [0.58, 0.62, 0.72],
      flatTint:   [1.02, 1.01, 0.99],
      skyTint:    [1.02, 1.03, 1.05],
      strength:   0.72,
      haze:       0.0,
    };
    const DUSK = {
      sunTint:    [1.24, 0.92, 0.66],
      shadowTint: [0.36, 0.38, 0.60],
      flatTint:   [0.96, 0.81, 0.72],
      skyTint:    [1.10, 0.82, 0.72],
      strength:   0.95,
      haze:       1.0,
    };

    const blend3 = (k) => [
      DAWN[k][0] * wDawn + NOON[k][0] * wNoon + DUSK[k][0] * wDusk,
      DAWN[k][1] * wDawn + NOON[k][1] * wNoon + DUSK[k][1] * wDusk,
      DAWN[k][2] * wDawn + NOON[k][2] * wNoon + DUSK[k][2] * wDusk,
    ];

    return {
      hour: h,
      phaseLabel,
      weights: [wDawn, wNoon, wDusk],
      sunTint: blend3('sunTint'),
      shadowTint: blend3('shadowTint'),
      flatTint: blend3('flatTint'),
      skyTint: blend3('skyTint'),
      shadowStrength: DAWN.strength * wDawn + NOON.strength * wNoon + DUSK.strength * wDusk,
      sunSideX: wDawn - wDusk, // +1 East (right) -> -1 West (left)
      warmHaze: DAWN.haze * wDawn + NOON.haze * wNoon + DUSK.haze * wDusk,
    };
  }

  // -------------------------------------------------------------------------
  // Helper: Sample 3D projected route smoothly at normalized arc progress t in [0, 1]
  // -------------------------------------------------------------------------
  function sampleRouteAt(route, tRaw) {
    const pts = route.points;
    const t = clamp(tRaw, 0, 1);
    if (t <= pts[0].t) return { ...pts[0], dirX: pts[1].px[0] - pts[0].px[0] };
    const last = pts.length - 1;
    if (t >= pts[last].t) return { ...pts[last], dirX: pts[last].px[0] - pts[last - 1].px[0] };

    // Binary search segment
    let lo = 0;
    let hi = last;
    while (lo + 1 < hi) {
      const mid = (lo + hi) >> 1;
      if (pts[mid].t <= t) lo = mid;
      else hi = mid;
    }
    const a = pts[lo];
    const b = pts[hi];
    const span = Math.max(b.t - a.t, 1e-6);
    const f = (t - a.t) / span;

    return {
      u: a.u + (b.u - a.u) * f,
      v: a.v + (b.v - a.v) * f,
      px: [
        a.px[0] + (b.px[0] - a.px[0]) * f,
        a.px[1] + (b.px[1] - a.px[1]) * f,
      ],
      world: [
        a.world[0] + (b.world[0] - a.world[0]) * f,
        a.world[1] + (b.world[1] - a.world[1]) * f,
        a.world[2] + (b.world[2] - a.world[2]) * f,
      ],
      depth: a.depth + (b.depth - a.depth) * f,
      perspectiveScale: a.perspectiveScale + (b.perspectiveScale - a.perspectiveScale) * f,
      occluderId: route.occluderId,
      dirX: b.px[0] - a.px[0],
    };
  }

  function loadImageElement(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = () => resolve(img);
      img.onerror = (e) => reject(new Error('Failed to load image: ' + url));
      img.src = url;
    });
  }

  // -------------------------------------------------------------------------
  // Main Factory: window.TechLabM1.create(containerEl, options)
  // -------------------------------------------------------------------------
  function create(containerEl, options) {
    if (!containerEl) throw new Error('TechLabM1.create requires a valid containerEl');
    if (typeof global.PIXI === 'undefined') {
      throw new Error('PIXI is not loaded. Include pixi-legacy.min.js before m1_module.js.');
    }

    const opts = Object.assign({
      baseUrl: MODULE_BASE_URL,
      paintingUrl: null,
      shadowsUrl: null,
      objectIdUrl: null,
      parapetMaskUrl: null,
      legendUrl: null,
      pathsUrl: null,
      walkersImgUrl: null,
      walkersJsonUrl: null,
      initialHour: 6.4,
      longShadows: true,
      showIds: false,
      showPaths: false,
      autoPlay: true,
      showHudBadge: true,
      walkerBaseHeightScale: 0.35, // ~36px tall on bridge (perspectiveScale=1.0), ~44px on pier, ~27px on acropolis trail
      onHotzoneHover: null,
      onHotzoneClick: null,
    }, options || {});

    const baseHref = new URL(opts.baseUrl, global.location ? global.location.href : undefined).href;
    const urls = {
      painting:    opts.paintingUrl    || new URL('../../exp_whitebox_nb3/track_b_scene/gen_stage2_city.jpg', baseHref).href,
      shadows:     opts.shadowsUrl     || new URL('shadows_packed.webp', baseHref).href,
      objectId:    opts.objectIdUrl    || new URL('object_id.png', baseHref).href,
      parapetMask: opts.parapetMaskUrl || new URL('bridge_parapet_occluder.png', baseHref).href,
      legend:      opts.legendUrl      || new URL('object_id_legend.json', baseHref).href,
      paths:       opts.pathsUrl       || new URL('walk_paths_3d.json', baseHref).href,
      walkersImg:  opts.walkersImgUrl  || new URL('../../assets/scenes_e/bronze_land_cinema_exp/actors/walkers_6f.webp', baseHref).href,
      walkersJson: opts.walkersJsonUrl || new URL('../../assets/scenes_e/bronze_land_cinema_exp/actors/walkers_6f.json', baseHref).href,
    };

    // Host wrapper (relative positioned so HUD badge overlays cleanly)
    const rootEl = document.createElement('div');
    rootEl.className = 'm1-aov-root';
    rootEl.style.cssText = 'position:relative;width:100%;height:100%;background:#0e1218;overflow:hidden;user-select:none;';
    containerEl.appendChild(rootEl);

    // Hotzone interactive HUD pill badge
    const badgeEl = document.createElement('div');
    badgeEl.className = 'm1-hotzone-badge';
    badgeEl.style.cssText = [
      'position:absolute', 'left:12px', 'bottom:12px', 'z-index:10',
      'padding:6px 11px', 'border-radius:6px',
      'background:rgba(14,18,26,0.82)', 'backdrop-filter:blur(6px)',
      'border:1px solid rgba(255,212,110,0.35)',
      'color:#f4efe2', 'font:600 12px/1.35 system-ui,-apple-system,sans-serif',
      'pointer-events:none', 'transition:opacity 0.15s ease',
      opts.showHudBadge ? 'opacity:1' : 'display:none',
    ].join(';');
    badgeEl.textContent = 'Loading 3D Whitebox AOV Channels...';
    rootEl.appendChild(badgeEl);

    // PixiJS v7 Application (native 1280x720 with responsive CSS contain fit)
    const app = new PIXI.Application({
      width: STAGE_W,
      height: STAGE_H,
      resolution: 1,
      antialias: true,
      backgroundColor: 0x0e1218,
      autoStart: false,
      preserveDrawingBuffer: true,
      powerPreference: 'high-performance',
    });
    app.view.style.cssText = 'width:100%;height:100%;object-fit:contain;display:block;cursor:crosshair;';
    rootEl.appendChild(app.view);

    // Internal reactive state
    const state = {
      ready: false,
      destroyed: false,
      hour: clamp(opts.initialHour, 5.5, 19.0),
      longShadows: !!opts.longShadows,
      showIds: !!opts.showIds,
      showPaths: !!opts.showPaths,
      autoPlay: !!opts.autoPlay,
      simTime: 0.0,
      hoverId: 0,
      selectedId: 0,
      lastRafMs: null,
      rafId: null,
      frameCount: 0,
    };

    // Assets & scene graph references populated once async load finishes
    let legendData = null;
    let pathsData = null;
    let walkersMeta = null;
    let oidCpuPixels = null; // Uint8ClampedArray (1280*720*4) for instant O(1) CPU hover/click lookup
    let aovFilter = null;
    let worldLayer = null;
    let bridgeWalkersLayer = null;
    let openWalkersLayer = null;
    let pathsOverlayGfx = null;
    let pathsLabelsLayer = null;
    let walkerActors = [];
    let walkerFrameTextures = [[], []]; // [row][col]
    let ownedTextures = [];

    // 6 Walkers spanning all 3 projected 3D routes (bridge, harbor quay/pier, acropolis terrace)
    const WALKER_DEFS = [
      { id: 'w_br_1', routeId: 'bridge_crossing', variantRow: 0, phase: 0.17, speed: 0.068, dir:  1 },
      { id: 'w_br_2', routeId: 'bridge_crossing', variantRow: 1, phase: 0.50, speed: 0.058, dir: -1 },
      { id: 'w_br_3', routeId: 'bridge_crossing', variantRow: 0, phase: 0.81, speed: 0.064, dir:  1 },
      { id: 'w_hq_1', routeId: 'harbor_quay',     variantRow: 0, phase: 0.28, speed: 0.085, dir:  1 },
      { id: 'w_hq_2', routeId: 'harbor_quay',     variantRow: 1, phase: 0.78, speed: 0.072, dir: -1 },
      { id: 'w_ac_1', routeId: 'acropolis_road',  variantRow: 1, phase: 0.42, speed: 0.052, dir:  1 },
    ];

    function updateBadge() {
      if (!opts.showHudBadge) return;
      const lighting = computeHourLighting(state.hour);
      const hh = Math.floor(state.hour);
      const mm = Math.round((state.hour - hh) * 60);
      const timeStr = String(hh).padStart(2, '0') + ':' + String(mm === 60 ? 0 : mm).padStart(2, '0');
      const activeId = state.selectedId || state.hoverId;
      let zoneStr = 'Click or hover any landmark';
      if (legendData && activeId > 0 && legendData.classes[String(activeId)]) {
        const cls = legendData.classes[String(activeId)];
        const lockTag = state.selectedId === activeId ? ' [LOCKED]' : '';
        zoneStr = `${cls.label} · ${cls.zh} (ID ${cls.id})${lockTag}`;
      }
      badgeEl.innerHTML =
        `<span style="color:#ffd46e">${timeStr} ${lighting.phaseLabel}</span>` +
        ` &nbsp;|&nbsp; Long Shadows: <span style="color:${state.longShadows ? '#5ce0ae' : '#ff8a7a'}">${state.longShadows ? 'ON' : 'OFF'}</span>` +
        ` &nbsp;|&nbsp; <span style="color:#dbe8ff">${zoneStr}</span>`;
    }

    function syncFilterUniforms() {
      if (!aovFilter) return;
      const lighting = computeHourLighting(state.hour);
      const u = aovFilter.uniforms;
      u.uShadowWeights = lighting.weights;
      u.uLongShadowsOn = state.longShadows ? 1.0 : 0.0;
      u.uShadowStrength = lighting.shadowStrength;
      u.uSunTint = lighting.sunTint;
      u.uShadowTint = lighting.shadowTint;
      u.uFlatTint = lighting.flatTint;
      u.uSkyTint = lighting.skyTint;
      u.uSunSideX = lighting.sunSideX;
      u.uWarmHaze = lighting.warmHaze;
      u.uShowIds = state.showIds ? 1.0 : 0.0;
      u.uHoverId = state.hoverId;
      u.uSelectedId = state.selectedId;
    }

    function updateWalkersAtTime(tSec) {
      if (!pathsData || walkerActors.length === 0) return;
      const fps = (walkersMeta && walkersMeta.fps) || 6.8;
      const numFrames = (walkersMeta && walkersMeta.cols) || 6;

      for (let i = 0; i < walkerActors.length; i++) {
        const w = walkerActors[i];
        // Smooth ping-pong traversal along [0.03 .. 0.97] so walkers turn gracefully at path ends
        const raw = (w.phase + tSec * w.speed * w.initialDir) % 2.0;
        const cycle = raw < 0 ? raw + 2.0 : raw;
        const movingForward = cycle <= 1.0;
        const rawT = movingForward ? cycle : 2.0 - cycle;
        const tArc = 0.03 + rawT * 0.94;

        const pt = sampleRouteAt(w.route, tArc);
        w.lastSample = pt;

        const effDirX = movingForward ? pt.dirX : -pt.dirX;
        const facingSign = effDirX >= 0 ? 1 : -1;
        const sc = opts.walkerBaseHeightScale * pt.perspectiveScale;

        // Ground contact ellipse (automatically clipped by parapet occluder on bridge!)
        w.shadowGfx.position.set(pt.px[0], pt.px[1]);
        w.shadowGfx.scale.set(pt.perspectiveScale, pt.perspectiveScale);

        // Animated walk frame
        const frameIdx = Math.floor((tSec * fps * (0.9 + w.speed * 2.0) + i * 1.7) % numFrames);
        const safeIdx = ((frameIdx % numFrames) + numFrames) % numFrames;
        w.sprite.texture = walkerFrameTextures[w.variantRow][safeIdx];
        w.sprite.position.set(pt.px[0], pt.px[1]);
        w.sprite.scale.set(facingSign * sc, sc);
        w.sprite.zIndex = 1000 - pt.depth; // Painter's sort: nearer = higher zIndex
      }
      if (openWalkersLayer) openWalkersLayer.sortChildren();
      if (bridgeWalkersLayer) bridgeWalkersLayer.sortChildren();
    }

    function drawPathsOverlay() {
      if (!pathsOverlayGfx || !pathsData) return;
      pathsOverlayGfx.clear();
      pathsLabelsLayer.removeChildren();
      pathsOverlayGfx.visible = state.showPaths;
      pathsLabelsLayer.visible = state.showPaths;
      if (!state.showPaths) return;

      for (const route of pathsData.routes) {
        const hexCol = parseInt(route.color.replace('#', ''), 16);
        const pts = route.points;

        // Dark outer casing for readability over painterly texture
        pathsOverlayGfx.lineStyle(5, 0x0b0f16, 0.78);
        pathsOverlayGfx.moveTo(pts[0].px[0], pts[0].px[1]);
        for (let i = 1; i < pts.length; i++) {
          pathsOverlayGfx.lineTo(pts[i].px[0], pts[i].px[1]);
        }

        // Colored 3D projected spline
        pathsOverlayGfx.lineStyle(2.5, hexCol, 0.96);
        pathsOverlayGfx.moveTo(pts[0].px[0], pts[0].px[1]);
        for (let i = 1; i < pts.length; i++) {
          pathsOverlayGfx.lineTo(pts[i].px[0], pts[i].px[1]);
        }

        // Depth ticks & perspective-scaled height markers
        for (let i = 0; i < pts.length; i += 10) {
          const p = pts[i];
          const r = Math.max(3, 4.8 * p.perspectiveScale);
          const stickH = 26 * p.perspectiveScale;
          pathsOverlayGfx.lineStyle(2, hexCol, 0.85);
          pathsOverlayGfx.moveTo(p.px[0], p.px[1]);
          pathsOverlayGfx.lineTo(p.px[0], p.px[1] - stickH);
          pathsOverlayGfx.lineStyle(1.5, 0x0b0f16, 0.9);
          pathsOverlayGfx.beginFill(hexCol, 1.0);
          pathsOverlayGfx.drawCircle(p.px[0], p.px[1], r);
          pathsOverlayGfx.endFill();
        }

        // Route tag at midpoint showing depth & perspectiveScale range
        const mid = pts[Math.floor(pts.length * 0.5)];
        const occTag = route.occluderId > 0 ? ` | Occ ID ${route.occluderId}` : '';
        const lbl = new PIXI.Text(
          `${route.label}  (${route.depthRange[0]}–${route.depthRange[1]}m, ×${route.scaleRange[0]}–${route.scaleRange[1]}${occTag})`,
          {
            fontFamily: 'system-ui, -apple-system, sans-serif',
            fontSize: 12,
            fontWeight: '700',
            fill: route.color,
            stroke: '#0a0d12',
            strokeThickness: 4,
          }
        );
        lbl.anchor.set(0.5, 1.0);
        const xOff = route.id === 'bridge_crossing' ? 120 : route.id === 'harbor_quay' ? 150 : 0;
        const yOff = route.id === 'harbor_quay' ? -46 : route.id === 'bridge_crossing' ? -36 : -34;
        lbl.position.set(clamp(mid.px[0] + xOff, 190, STAGE_W - 210), clamp(mid.px[1] + yOff, 24, STAGE_H - 18));
        pathsLabelsLayer.addChild(lbl);
      }
    }

    function renderOnce() {
      if (state.destroyed || !state.ready) return;
      syncFilterUniforms();
      updateWalkersAtTime(state.simTime);
      app.renderer.render(app.stage);
      state.frameCount++;
      updateBadge();
    }

    function rafTick(nowMs) {
      if (state.destroyed || !state.autoPlay) {
        state.rafId = null;
        return;
      }
      if (state.lastRafMs !== null) {
        const dt = Math.min((nowMs - state.lastRafMs) / 1000.0, 0.1);
        state.simTime += dt;
      }
      state.lastRafMs = nowMs;
      renderOnce();
      state.rafId = global.requestAnimationFrame(rafTick);
    }

    function startLoopIfNeeded() {
      if (state.autoPlay && state.ready && !state.destroyed && state.rafId === null) {
        state.lastRafMs = null;
        state.rafId = global.requestAnimationFrame(rafTick);
      }
    }

    // Map DOM mouse event on responsive object-fit:contain canvas -> exact 1280x720 pixel
    function clientToStagePx(ev) {
      const rect = app.view.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return null;
      const boxAspect = rect.width / rect.height;
      const stageAspect = STAGE_W / STAGE_H;
      let drawW = rect.width;
      let drawH = rect.height;
      let offX = 0;
      let offY = 0;
      if (boxAspect > stageAspect) {
        drawW = rect.height * stageAspect;
        offX = (rect.width - drawW) * 0.5;
      } else {
        drawH = rect.width / stageAspect;
        offY = (rect.height - drawH) * 0.5;
      }
      const x = ((ev.clientX - rect.left - offX) / drawW) * STAGE_W;
      const y = ((ev.clientY - rect.top - offY) / drawH) * STAGE_H;
      if (x < 0 || x >= STAGE_W || y < 0 || y >= STAGE_H) return null;
      return [Math.floor(x), Math.floor(y)];
    }

    function lookupObjectIdAt(px, py) {
      if (!oidCpuPixels) return 0;
      const idx = (py * STAGE_W + px) * 4;
      return oidCpuPixels[idx] || 0;
    }

    function onPointerMove(ev) {
      if (!state.ready || state.destroyed) return;
      const pt = clientToStagePx(ev);
      const id = pt ? lookupObjectIdAt(pt[0], pt[1]) : 0;
      if (id !== state.hoverId) {
        state.hoverId = id;
        if (typeof opts.onHotzoneHover === 'function') {
          opts.onHotzoneHover(id, legendData ? legendData.classes[String(id)] : null);
        }
        if (!state.autoPlay) renderOnce();
        else updateBadge();
      }
    }

    function onPointerLeave() {
      if (state.hoverId !== 0) {
        state.hoverId = 0;
        if (!state.autoPlay) renderOnce();
        else updateBadge();
      }
    }

    function onPointerClick(ev) {
      if (!state.ready || state.destroyed) return;
      const pt = clientToStagePx(ev);
      if (!pt) return;
      const id = lookupObjectIdAt(pt[0], pt[1]);
      // Clicking the same hotzone toggles selection off; clicking sky clears selection
      state.selectedId = (id === 0 || id === state.selectedId) ? 0 : id;
      if (typeof opts.onHotzoneClick === 'function') {
        opts.onHotzoneClick(state.selectedId, legendData ? legendData.classes[String(state.selectedId)] : null);
      }
      renderOnce();
    }

    app.view.addEventListener('pointermove', onPointerMove);
    app.view.addEventListener('pointerleave', onPointerLeave);
    app.view.addEventListener('click', onPointerClick);

    // -----------------------------------------------------------------------
    // Async Asset Loader & Scene Assembly
    // -----------------------------------------------------------------------
    const readyPromise = (async function initAssets() {
      const [
        paintingImg,
        shadowsImg,
        oidImg,
        parapetImg,
        walkersImg,
        legendJson,
        pathsJson,
        walkersJson,
      ] = await Promise.all([
        loadImageElement(urls.painting),
        loadImageElement(urls.shadows),
        loadImageElement(urls.objectId),
        loadImageElement(urls.parapetMask),
        loadImageElement(urls.walkersImg),
        fetch(urls.legend).then((r) => r.json()),
        fetch(urls.paths).then((r) => r.json()),
        fetch(urls.walkersJson).then((r) => r.json()),
      ]);

      if (state.destroyed) return instance;

      legendData = legendJson;
      pathsData = pathsJson;
      walkersMeta = walkersJson;

      // 1. CPU lookup canvas for exact zero-AA Object-ID hover/click
      const oidCanvas = document.createElement('canvas');
      oidCanvas.width = STAGE_W;
      oidCanvas.height = STAGE_H;
      const oidCtx = oidCanvas.getContext('2d', { willReadFrequently: true });
      oidCtx.drawImage(oidImg, 0, 0, STAGE_W, STAGE_H);
      oidCpuPixels = oidCtx.getImageData(0, 0, STAGE_W, STAGE_H).data;

      // 2. Pre-composited foreground bridge parapet cutout (exact painting RGB × binary parapet alpha)
      //    Zero stencil quirks; drawn directly over bridge walkers inside worldLayer so dynamic
      //    sun long shadows shade the parapet seamlessly with the scene!
      const parapetCanvas = document.createElement('canvas');
      parapetCanvas.width = STAGE_W;
      parapetCanvas.height = STAGE_H;
      const pCtx = parapetCanvas.getContext('2d');
      pCtx.drawImage(paintingImg, 0, 0, STAGE_W, STAGE_H);
      pCtx.globalCompositeOperation = 'destination-in';
      pCtx.drawImage(parapetImg, 0, 0, STAGE_W, STAGE_H);

      // 3. GPU Textures (NEAREST for Object-ID & parapet cutout; LINEAR for shadows & painting)
      const paintingTex = PIXI.Texture.from(paintingImg);
      const shadowTex = PIXI.Texture.from(shadowsImg, { scaleMode: PIXI.SCALE_MODES.LINEAR });
      const oidTex = PIXI.Texture.from(oidImg, { scaleMode: PIXI.SCALE_MODES.NEAREST });
      const parapetCutoutTex = PIXI.Texture.from(parapetCanvas, { scaleMode: PIXI.SCALE_MODES.NEAREST });
      const walkersBaseTex = PIXI.BaseTexture.from(walkersImg, { scaleMode: PIXI.SCALE_MODES.LINEAR });
      ownedTextures.push(paintingTex, shadowTex, oidTex, parapetCutoutTex);

      // Slice 6x2 walker sprite sheet frames
      const fw = walkersMeta.frameWidth || 128;
      const fh = walkersMeta.frameHeight || 128;
      const anchorX = (walkersMeta.anchor ? walkersMeta.anchor[0] : 64) / fw;
      const anchorY = (walkersMeta.anchor ? walkersMeta.anchor[1] : 120) / fh;
      for (let row = 0; row < (walkersMeta.rows || 2); row++) {
        walkerFrameTextures[row] = [];
        for (let col = 0; col < (walkersMeta.cols || 6); col++) {
          const tex = new PIXI.Texture(walkersBaseTex, new PIXI.Rectangle(col * fw, row * fh, fw, fh));
          walkerFrameTextures[row].push(tex);
          ownedTextures.push(tex);
        }
      }

      // 4. Build Scene Graph
      worldLayer = new PIXI.Container();
      worldLayer.filterArea = new PIXI.Rectangle(0, 0, STAGE_W, STAGE_H);

      const bgSprite = new PIXI.Sprite(paintingTex);
      bgSprite.width = STAGE_W;
      bgSprite.height = STAGE_H;
      worldLayer.addChild(bgSprite);

      bridgeWalkersLayer = new PIXI.Container();
      bridgeWalkersLayer.sortableChildren = true;
      worldLayer.addChild(bridgeWalkersLayer);

      // Foreground Bridge Parapet Occluder sits right above bridgeWalkersLayer!
      const parapetSprite = new PIXI.Sprite(parapetCutoutTex);
      parapetSprite.width = STAGE_W;
      parapetSprite.height = STAGE_H;
      worldLayer.addChild(parapetSprite);

      openWalkersLayer = new PIXI.Container();
      openWalkersLayer.sortableChildren = true;
      worldLayer.addChild(openWalkersLayer);

      // Spawn the 6 walkers on their exact 3D-projected routes
      const routeById = {};
      for (const r of pathsData.routes) routeById[r.id] = r;

      for (const wdef of WALKER_DEFS) {
        const route = routeById[wdef.routeId];
        if (!route) continue;
        const targetLayer = route.occluderId === 4 ? bridgeWalkersLayer : openWalkersLayer;

        const shadowGfx = new PIXI.Graphics();
        shadowGfx.beginFill(0x141820, 0.34);
        shadowGfx.drawEllipse(0, 1, 9.5, 3.2);
        shadowGfx.endFill();
        shadowGfx.zIndex = -10;
        targetLayer.addChild(shadowGfx);

        const sprite = new PIXI.Sprite(walkerFrameTextures[wdef.variantRow][0]);
        sprite.anchor.set(anchorX, anchorY);
        targetLayer.addChild(sprite);

        walkerActors.push({
          id: wdef.id,
          route,
          variantRow: wdef.variantRow,
          phase: wdef.phase,
          speed: wdef.speed,
          initialDir: wdef.dir,
          sprite,
          shadowGfx,
          lastSample: null,
        });
      }

      // 5. Attach Single-Pass WebGL2 Dynamic Sun Long-Shadow + Object-ID Fragment Shader Filter
      const initLighting = computeHourLighting(state.hour);
      aovFilter = new PIXI.Filter(undefined, M1_AOV_FRAG, {
        uShadowMap: shadowTex,
        uObjectIdMap: oidTex,
        uStageSize: [STAGE_W, STAGE_H],
        uShadowWeights: initLighting.weights,
        uLongShadowsOn: state.longShadows ? 1.0 : 0.0,
        uShadowStrength: initLighting.shadowStrength,
        uSunTint: initLighting.sunTint,
        uShadowTint: initLighting.shadowTint,
        uFlatTint: initLighting.flatTint,
        uSkyTint: initLighting.skyTint,
        uSunSideX: initLighting.sunSideX,
        uWarmHaze: initLighting.warmHaze,
        uShowIds: state.showIds ? 1.0 : 0.0,
        uHoverId: state.hoverId,
        uSelectedId: state.selectedId,
      });
      aovFilter.autoFit = false;
      worldLayer.filters = [aovFilter];

      app.stage.addChild(worldLayer);

      // 6. Toggleable 3D Paths Vector Overlay Layer (crisp, unshaded, on top of worldLayer)
      pathsOverlayGfx = new PIXI.Graphics();
      pathsLabelsLayer = new PIXI.Container();
      app.stage.addChild(pathsOverlayGfx);
      app.stage.addChild(pathsLabelsLayer);

      state.ready = true;
      drawPathsOverlay();
      renderOnce();
      startLoopIfNeeded();
      return instance;
    })();

    // -----------------------------------------------------------------------
    // Public Deterministic Instance API
    // -----------------------------------------------------------------------
    const instance = {
      ready: readyPromise,

      setHour(h) {
        state.hour = clamp(Number(h), 5.5, 19.0);
        if (state.ready) renderOnce();
      },

      setLongShadows(b) {
        state.longShadows = !!b;
        if (state.ready) renderOnce();
      },

      setShowIds(b) {
        state.showIds = !!b;
        if (state.ready) renderOnce();
      },

      setShowPaths(b) {
        state.showPaths = !!b;
        if (state.ready) {
          drawPathsOverlay();
          renderOnce();
        }
      },

      setSelectedId(id) {
        state.selectedId = clamp(Math.round(Number(id) || 0), 0, 9);
        if (state.ready) renderOnce();
      },

      setTime(t) {
        state.simTime = Number(t) || 0.0;
        if (state.ready) renderOnce();
      },

      setAutoPlay(b) {
        state.autoPlay = !!b;
        if (state.autoPlay) {
          startLoopIfNeeded();
        } else if (state.rafId !== null) {
          global.cancelAnimationFrame(state.rafId);
          state.rafId = null;
        }
      },

      renderOnce,

      getStats() {
        const lighting = computeHourLighting(state.hour);
        const rendererType = app && app.renderer
          ? (app.renderer.context && app.renderer.context.webGLVersion === 2 ? 'WebGL2' :
             app.renderer.type === PIXI.RENDERER_TYPE.WEBGL ? 'WebGL1' : 'Canvas2D')
          : 'none';
        return {
          ready: state.ready,
          renderer: rendererType,
          resolution: [STAGE_W, STAGE_H],
          hour: state.hour,
          phaseLabel: lighting.phaseLabel,
          shadowWeights: lighting.weights.map((v) => Number(v.toFixed(3))),
          longShadows: state.longShadows,
          showIds: state.showIds,
          showPaths: state.showPaths,
          hoverId: state.hoverId,
          selectedId: state.selectedId,
          simTime: Number(state.simTime.toFixed(3)),
          frameCount: state.frameCount,
          numWalkers: walkerActors.length,
          walkers: walkerActors.map((w) => ({
            id: w.id,
            routeId: w.route.id,
            occluderId: w.route.occluderId,
            px: w.lastSample ? w.lastSample.px.map((v) => Number(v.toFixed(1))) : null,
            depth: w.lastSample ? Number(w.lastSample.depth.toFixed(2)) : null,
            perspectiveScale: w.lastSample ? Number(w.lastSample.perspectiveScale.toFixed(3)) : null,
          })),
        };
      },

      destroy() {
        if (state.destroyed) return;
        state.destroyed = true;
        if (state.rafId !== null) {
          global.cancelAnimationFrame(state.rafId);
          state.rafId = null;
        }
        app.view.removeEventListener('pointermove', onPointerMove);
        app.view.removeEventListener('pointerleave', onPointerLeave);
        app.view.removeEventListener('click', onPointerClick);
        for (const t of ownedTextures) {
          try { t.destroy(true); } catch (_) {}
        }
        ownedTextures = [];
        try { app.destroy(true, { children: true, texture: false, baseTexture: false }); } catch (_) {}
        if (rootEl.parentNode) rootEl.parentNode.removeChild(rootEl);
      },
    };

    return instance;
  }

  global.TechLabM1 = { create };
})(window);
