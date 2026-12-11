/**
 * Lightweight Spec-Compliant KTX2 (UASTC + Zstd / ETC1S + BasisLZ) Browser Transcoder
 * Uses official Khronos KTX-Software v4.4.2 msc_basis_transcoder (WASM) + fzstd.
 * Exposes window.KTX2LoaderM5 (browser) or module.exports (Node verification).
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.KTX2LoaderM5 = factory();
  }
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const KTX2_MAGIC = [0xAB, 0x4B, 0x54, 0x58, 0x20, 0x32, 0x30, 0xBB, 0x0D, 0x0A, 0x1A, 0x0A];
  const SUPERCOMPRESSION_NONE = 0;
  const SUPERCOMPRESSION_BASIS_LZ = 1;
  const SUPERCOMPRESSION_ZSTD = 2;

  const KHR_DF_MODEL_ETC1S = 163;
  const KHR_DF_MODEL_UASTC = 166;
  const KHR_DF_TRANSFER_SRGB = 2;

  function readUint64AsNumber(dv, byteOffset) {
    const lo = dv.getUint32(byteOffset, true);
    const hi = dv.getUint32(byteOffset + 4, true);
    return hi * 4294967296 + lo;
  }

  /**
   * Parse a KTX2 ArrayBuffer into structured header, DFD, level index, and BasisLZ SGD.
   */
  function parseKTX2(arrayBuffer) {
    const u8 = new Uint8Array(arrayBuffer);
    if (u8.byteLength < 80) {
      throw new Error('Invalid KTX2: buffer too small');
    }
    for (let i = 0; i < 12; i++) {
      if (u8[i] !== KTX2_MAGIC[i]) {
        throw new Error('Invalid KTX2 magic identifier');
      }
    }

    const dv = new DataView(arrayBuffer);
    const vkFormat = dv.getUint32(12, true);
    const typeSize = dv.getUint32(16, true);
    const pixelWidth = dv.getUint32(20, true);
    const pixelHeight = dv.getUint32(24, true);
    const pixelDepth = dv.getUint32(28, true);
    const layerCount = dv.getUint32(32, true);
    const faceCount = dv.getUint32(36, true);
    const levelCount = Math.max(1, dv.getUint32(40, true));
    const supercompressionScheme = dv.getUint32(44, true);

    const dfdByteOffset = dv.getUint32(48, true);
    const dfdByteLength = dv.getUint32(52, true);
    const kvdByteOffset = dv.getUint32(56, true);
    const kvdByteLength = dv.getUint32(60, true);
    const sgdByteOffset = readUint64AsNumber(dv, 64);
    const sgdByteLength = readUint64AsNumber(dv, 72);

    const levels = [];
    for (let i = 0; i < levelCount; i++) {
      const off = 80 + i * 24;
      levels.push({
        byteOffset: readUint64AsNumber(dv, off),
        byteLength: readUint64AsNumber(dv, off + 8),
        uncompressedByteLength: readUint64AsNumber(dv, off + 16),
      });
    }

    // Parse Basic Data Format Descriptor (DFD)
    const dfdBlockOffset = dfdByteOffset + 4;
    const descriptorBlockSize = dv.getUint16(dfdBlockOffset + 6, true);
    const colorModel = u8[dfdBlockOffset + 8];
    const colorPrimaries = u8[dfdBlockOffset + 9];
    const transferFunction = u8[dfdBlockOffset + 10];
    const dfdFlags = u8[dfdBlockOffset + 11];
    const sampleCount = Math.max(0, Math.floor((descriptorBlockSize - 24) / 16));

    let hasAlpha = false;
    if (colorModel === KHR_DF_MODEL_UASTC && sampleCount >= 1) {
      const channelType = u8[dfdBlockOffset + 24 + 3] & 0x0F;
      // KHR_DF_CHANNEL_UASTC_RGBA == 3, KHR_DF_CHANNEL_UASTC_RGB == 0
      hasAlpha = (channelType === 3);
    } else if (colorModel === KHR_DF_MODEL_ETC1S) {
      hasAlpha = (sampleCount >= 2);
    }

    let basisLzSgd = null;
    if (supercompressionScheme === SUPERCOMPRESSION_BASIS_LZ && sgdByteLength > 0) {
      const base = sgdByteOffset;
      const endpointCount = dv.getUint16(base + 0, true);
      const selectorCount = dv.getUint16(base + 2, true);
      const endpointsByteLength = dv.getUint32(base + 4, true);
      const selectorsByteLength = dv.getUint32(base + 8, true);
      const tablesByteLength = dv.getUint32(base + 12, true);
      const extendedByteLength = dv.getUint32(base + 16, true);

      const imageCount = levelCount * Math.max(1, layerCount) * Math.max(1, faceCount) * Math.max(1, pixelDepth);
      const imageDescs = [];
      let cursor = base + 20;
      for (let i = 0; i < imageCount; i++) {
        imageDescs.push({
          imageFlags: dv.getUint32(cursor + 0, true),
          rgbSliceByteOffset: dv.getUint32(cursor + 4, true),
          rgbSliceByteLength: dv.getUint32(cursor + 8, true),
          alphaSliceByteOffset: dv.getUint32(cursor + 12, true),
          alphaSliceByteLength: dv.getUint32(cursor + 16, true),
        });
        cursor += 20;
      }

      const endpointsData = u8.subarray(cursor, cursor + endpointsByteLength);
      cursor += endpointsByteLength;
      const selectorsData = u8.subarray(cursor, cursor + selectorsByteLength);
      cursor += selectorsByteLength;
      const tablesData = u8.subarray(cursor, cursor + tablesByteLength);

      basisLzSgd = {
        endpointCount,
        selectorCount,
        imageDescs,
        endpointsData,
        selectorsData,
        tablesData,
        extendedByteLength,
      };
    }

    return {
      vkFormat,
      typeSize,
      pixelWidth,
      pixelHeight,
      pixelDepth,
      layerCount,
      faceCount,
      levelCount,
      supercompressionScheme,
      colorModel,
      colorPrimaries,
      transferFunction,
      isSrgb: transferFunction === KHR_DF_TRANSFER_SRGB,
      dfdFlags,
      hasAlpha,
      levels,
      basisLzSgd,
      buffer: arrayBuffer,
      bytes: u8,
    };
  }

  /**
   * Detect WebGL2 compressed texture extensions & pick optimal native GPU transcode targets.
   */
  function detectWebGL2CompressedSupport(gl) {
    const extAstc = gl.getExtension('WEBGL_compressed_texture_astc');
    const extBptc = gl.getExtension('EXT_texture_compression_bptc');
    const extEtc = gl.getExtension('WEBGL_compressed_texture_etc');
    const extEtc1 = gl.getExtension('WEBGL_compressed_texture_etc1');
    const extS3tc = gl.getExtension('WEBGL_compressed_texture_s3tc');
    const extS3tcSrgb = gl.getExtension('WEBGL_compressed_texture_s3tc_srgb');
    const extRgtc = gl.getExtension('EXT_texture_compression_rgtc');
    const extPvrtc = gl.getExtension('WEBGL_compressed_texture_pvrtc') || gl.getExtension('WEBKIT_WEBGL_compressed_texture_pvrtc');
    const dbg = gl.getExtension('WEBGL_debug_renderer_info');

    const renderer = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    const vendor = dbg ? gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR);

    return {
      renderer,
      vendor,
      extensions: {
        astc: Boolean(extAstc),
        bptc: Boolean(extBptc),
        etc2: Boolean(extEtc),
        etc1: Boolean(extEtc1),
        s3tc: Boolean(extS3tc),
        s3tc_srgb: Boolean(extS3tcSrgb),
        rgtc: Boolean(extRgtc),
        pvrtc: Boolean(extPvrtc),
      },
      handles: { extAstc, extBptc, extEtc, extEtc1, extS3tc, extS3tcSrgb },
      rawExtensions: (gl.getSupportedExtensions() || []).filter(e =>
        /compressed|s3tc|etc|astc|bptc|rgtc|pvrtc/i.test(e)
      ),
    };
  }

  /**
   * Resolve a named or 'auto' transcode target for a given KTX2 colorModel & WebGL2 capability set.
   * Note: We use UNORM compressed internal formats so shader sampling matches gl.RGBA8 (WebP)
   * without unintended double-sRGB gamma conversion in 2D/UI presentation shaders.
   */
  function selectTranscodeTarget(msc, support, colorModel, hasAlpha, preferredTarget) {
    const T = msc.TranscodeTarget;
    const h = support.handles;

    const specs = {
      astc: h.extAstc ? {
        id: 'astc',
        label: 'ASTC 4x4 (1.0 B/px)',
        mscTarget: T.ASTC_4x4_RGBA,
        glFormat: h.extAstc.COMPRESSED_RGBA_ASTC_4x4_KHR,
        bytesPerPixel: 1.0,
        compressed: true,
      } : null,
      bc7: h.extBptc ? {
        id: 'bc7',
        label: 'BC7 / BPTC (1.0 B/px)',
        mscTarget: T.BC7_RGBA,
        glFormat: h.extBptc.COMPRESSED_RGBA_BPTC_UNORM_EXT,
        bytesPerPixel: 1.0,
        compressed: true,
      } : null,
      etc2: h.extEtc ? {
        id: 'etc2',
        label: hasAlpha ? 'ETC2 RGBA8 (1.0 B/px)' : 'ETC2 RGB8 (0.5 B/px)',
        mscTarget: hasAlpha ? T.ETC2_RGBA : T.ETC1_RGB,
        glFormat: hasAlpha ? h.extEtc.COMPRESSED_RGBA8_ETC2_EAC : h.extEtc.COMPRESSED_RGB8_ETC2,
        bytesPerPixel: hasAlpha ? 1.0 : 0.5,
        compressed: true,
      } : null,
      bc1: h.extS3tc ? {
        id: 'bc1',
        label: hasAlpha ? 'BC3 / DXT5 (1.0 B/px)' : 'BC1 / DXT1 (0.5 B/px)',
        mscTarget: hasAlpha ? T.BC3_RGBA : T.BC1_RGB,
        glFormat: hasAlpha ? h.extS3tc.COMPRESSED_RGBA_S3TC_DXT5_EXT : h.extS3tc.COMPRESSED_RGB_S3TC_DXT1_EXT,
        bytesPerPixel: hasAlpha ? 1.0 : 0.5,
        compressed: true,
      } : null,
      rgba32: {
        id: 'rgba32',
        label: 'RGBA8 Fallback (4.0 B/px)',
        mscTarget: T.RGBA32,
        glFormat: 0x1908, // gl.RGBA
        bytesPerPixel: 4.0,
        compressed: false,
      },
    };

    if (preferredTarget && preferredTarget !== 'auto' && specs[preferredTarget]) {
      return specs[preferredTarget];
    }

    // Optimal production priority:
    // UASTC -> ASTC 4x4 (lossless 1:1) or BC7 (desktop native high-fidelity) -> ETC2 -> BC1 -> RGBA32
    // ETC1S -> ETC2 RGB8 (native 0.5 B/px) or BC1 (desktop 0.5 B/px) -> BC7 -> ASTC -> RGBA32
    const order = (colorModel === KHR_DF_MODEL_UASTC)
      ? ['bc7', 'astc', 'etc2', 'bc1', 'rgba32']
      : ['etc2', 'bc1', 'bc7', 'astc', 'rgba32'];

    for (const key of order) {
      if (specs[key]) return specs[key];
    }
    return specs.rgba32;
  }

  /**
   * Transcode level 0 of a parsed KTX2 file using official Khronos MSC_TRANSCODER WASM.
   * Returns { data: Uint8Array, width, height, target, timings: { parseMs, zstdMs, transcodeMs } }
   */
  function transcodeKTX2Buffer(msc, fzstdLib, arrayBuffer, targetSpec, existingParsed) {
    const t0 = performance.now();
    const ktx = existingParsed || parseKTX2(arrayBuffer);
    const tParse = performance.now();

    const level0 = ktx.levels[0];
    let levelBytes = ktx.bytes.subarray(level0.byteOffset, level0.byteOffset + level0.byteLength);

    let zstdMs = 0;
    if (ktx.supercompressionScheme === SUPERCOMPRESSION_ZSTD) {
      const tz0 = performance.now();
      levelBytes = fzstdLib.decompress(levelBytes);
      zstdMs = performance.now() - tz0;
    }

    const tt0 = performance.now();
    const w = ktx.pixelWidth;
    const h = ktx.pixelHeight;
    let outBytes = null;

    if (ktx.colorModel === KHR_DF_MODEL_UASTC) {
      const transcoder = new msc.UastcImageTranscoder();
      const imgInfo = new msc.ImageInfo(msc.TextureFormat.UASTC4x4, w, h, 0);
      imgInfo.flags = 0;
      imgInfo.rgbByteOffset = 0;
      imgInfo.rgbByteLength = levelBytes.byteLength;
      imgInfo.alphaByteOffset = 0;
      imgInfo.alphaByteLength = 0;

      const res = transcoder.transcodeImage(
        targetSpec.mscTarget,
        levelBytes,
        imgInfo,
        0,
        ktx.hasAlpha,
        false
      );
      imgInfo.delete();
      transcoder.delete();

      if (!res || !res.transcodedImage) {
        throw new Error('UASTC transcodeImage failed for target ' + targetSpec.id);
      }
      const view = res.transcodedImage.get_typed_memory_view();
      outBytes = new Uint8Array(view.byteLength);
      outBytes.set(view);
      res.transcodedImage.delete();
    } else if (ktx.colorModel === KHR_DF_MODEL_ETC1S) {
      const sgd = ktx.basisLzSgd;
      if (!sgd) {
        throw new Error('ETC1S KTX2 missing BasisLZ supercompression global data');
      }
      const desc0 = sgd.imageDescs[0];
      const transcoder = new msc.BasisLzEtc1sImageTranscoder();
      const okPal = transcoder.decodePalettes(
        sgd.endpointCount,
        sgd.endpointsData,
        sgd.selectorCount,
        sgd.selectorsData
      );
      const okTab = transcoder.decodeTables(sgd.tablesData);
      if (!okPal || !okTab) {
        transcoder.delete();
        throw new Error('ETC1S decodePalettes/decodeTables failed');
      }

      const imgInfo = new msc.ImageInfo(msc.TextureFormat.ETC1S, w, h, 0);
      imgInfo.flags = desc0.imageFlags;
      imgInfo.rgbByteOffset = desc0.rgbSliceByteOffset;
      imgInfo.rgbByteLength = desc0.rgbSliceByteLength;
      imgInfo.alphaByteOffset = desc0.alphaSliceByteOffset;
      imgInfo.alphaByteLength = desc0.alphaSliceByteLength;

      const res = transcoder.transcodeImage(
        targetSpec.mscTarget,
        levelBytes,
        imgInfo,
        0,
        false
      );
      imgInfo.delete();
      transcoder.delete();

      if (!res || !res.transcodedImage) {
        throw new Error('ETC1S transcodeImage failed for target ' + targetSpec.id);
      }
      const view = res.transcodedImage.get_typed_memory_view();
      outBytes = new Uint8Array(view.byteLength);
      outBytes.set(view);
      res.transcodedImage.delete();
    } else {
      throw new Error('Unsupported KTX2 colorModel: ' + ktx.colorModel);
    }

    const transcodeMs = performance.now() - tt0;
    return {
      data: outBytes,
      width: w,
      height: h,
      colorModel: ktx.colorModel === KHR_DF_MODEL_UASTC ? 'UASTC' : 'ETC1S',
      isSrgb: ktx.isSrgb,
      hasAlpha: ktx.hasAlpha,
      target: targetSpec,
      timings: {
        parseMs: tParse - t0,
        zstdMs,
        transcodeMs,
        totalCpuMs: (tParse - t0) + zstdMs + transcodeMs,
      },
    };
  }

  /**
   * Upload a transcoded KTX2 texture into a WebGL2Texture via compressedTexImage2D (or texImage2D fallback).
   */
  function uploadToWebGL2(gl, transcoded) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

    const t0 = performance.now();
    if (transcoded.target.compressed) {
      gl.compressedTexImage2D(
        gl.TEXTURE_2D,
        0,
        transcoded.target.glFormat,
        transcoded.width,
        transcoded.height,
        0,
        transcoded.data
      );
    } else {
      gl.texImage2D(
        gl.TEXTURE_2D,
        0,
        gl.RGBA,
        transcoded.width,
        transcoded.height,
        0,
        gl.RGBA,
        gl.UNSIGNED_BYTE,
        transcoded.data
      );
    }
    const err = gl.getError();
    if (err !== gl.NO_ERROR) {
      gl.deleteTexture(tex);
      throw new Error('WebGL2 texture upload error: 0x' + err.toString(16));
    }
    const submitMs = performance.now() - t0;
    gl.finish();
    const uploadFinishMs = performance.now() - t0;
    return { texture: tex, submitMs, uploadFinishMs };
  }

  let _mscPromise = null;
  function initTranscoder(vendorBaseUrl) {
    if (_mscPromise) return _mscPromise;
    const base = (vendorBaseUrl || './vendor/').replace(/\/?$/, '/');
    if (typeof window === 'undefined' || typeof window.MSC_TRANSCODER !== 'function') {
      throw new Error('MSC_TRANSCODER global not loaded — include vendor/msc_basis_transcoder.js first');
    }
    _mscPromise = window.MSC_TRANSCODER({
      locateFile: function (path) {
        return base + path;
      },
    }).then(function (msc) {
      msc.initTranscoders();
      return msc;
    });
    return _mscPromise;
  }

  return {
    KHR_DF_MODEL_ETC1S,
    KHR_DF_MODEL_UASTC,
    parseKTX2,
    detectWebGL2CompressedSupport,
    selectTranscodeTarget,
    transcodeKTX2Buffer,
    uploadToWebGL2,
    initTranscoder,
  };
}));
