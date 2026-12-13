/**
 * Experiment D2/D3 · Faithful Multi-Channel Style E L2/L3 Compositor
 *
 * Composites ALL 5 channels at native 1344x756 with fixed camera, fixed lighting (dynamic lights/weather OFF):
 *   1. Color (Plane 0 sky + Plane 1 far mountains + Plane 2 base_wild + active zone S1/S2 albedo in zOrder, masked by exact skyline cutout midA)
 *   2. Depth (16-bit RG depth buffer: base_wild_depth + active zone S1/S2 *_depth.png using DEPTH_COMP_FRAG rule alpha > 0.34)
 *   3. Emissive (base_wild_emissive + active zone S1/S2 *_emissive.webp using CHANNEL_COMP_FRAG mix rule)
 *   4. Cutout Alpha (exact painterly_cinema_proxy_exp.js:816-842 formula with mid_cutout_masks + mid_cutout_stage1_masks + mid_cutout_wonder + replacesCenterCutoutRect)
 *   5. Picking / Object-ID Hit Map (l2_object_id.png gated by plan renderedStage & interaction eligibility; zero-spoiler!)
 *
 * Also supports:
 *   - Legacy WorldManager & Proxy-Bug rendering modes (for visual comparison)
 *   - Deliberate L3 Full-S2 Leakage mode (hard cut to l3_coherent_nb3.png with leaked pixel highlight)
 *   - Safe L3 Fallback mode (verified L2 stay or L2 macro zoom without ever leaking baked L3 S2)
 *   - Post-static T2 Construction Reveal hook (NULL until static QA passes!)
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory(require('./resolver'));
  } else {
    root.STARFIRE_D_RENDERER = factory(root.STARFIRE_D_RESOLVER);
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (RESOLVER) {
  'use strict';

  const W = 1344;
  const H = 756;
  const ZONE_DRAW_ORDER = ['quarry', 'farm', 'center', 'industry', 'river', 'wonder_bronze'];

  const L2_OBJ_LABELS = {
    0: { zoneId: null, label: '天空背景' },
    1: { zoneId: null, label: '山谷地形' },
    2: { zoneId: null, label: '青铜运河水域' },
    3: { zoneId: 'quarry', label: '矿崖地层' },
    4: { zoneId: 'farm', label: '河谷耕区' },
    5: { zoneId: 'center', label: '中心聚落' },
    6: { zoneId: 'industry', label: '工坊窑区' },
    7: { zoneId: 'river', label: '河港走廊' },
    8: { zoneId: 'wonder_bronze', label: '青铜奇观' },
    9: { zoneId: 'river', label: '河港石桥与火盆' }
  };

  const L3_NEW_OBJ_LABELS = {
    0: { zoneId: null, label: '天空背景' },
    1: { zoneId: null, label: '远景崖壁与地面' },
    2: { zoneId: null, label: '河港水域' },
    3: { zoneId: 'quarry', label: '采石场与吊机 (ID 3)' },
    4: { zoneId: 'farm', label: '梯田与水渠 (ID 4)' },
    5: { zoneId: 'center', label: '山顶卫城墙与屋群 (ID 5)' },
    6: { zoneId: 'industry', label: '左岸青铜铸炉群 (ID 6)' },
    7: { zoneId: 'river', label: '河港桥体/栈桥/摊棚/右塔复合区 (ID 7 · 多类物体)' },
    8: { zoneId: 'wonder_bronze', label: '山顶金殿奇观 (ID 8 · 穹顶细芒超边界)' },
    9: { zoneId: 'river', label: '桥栏与四火盆 (ID 9)' }
  };

  function makeCanvas(w, h) {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c;
  }

  function loadImg(url) {
    return new Promise((resolve, reject) => {
      const im = new Image();
      im.crossOrigin = 'anonymous';
      im.onload = () => resolve(im);
      im.onerror = () => reject(new Error('Failed to load image: ' + url));
      im.src = url;
    });
  }

  function getImgData(img, w, h) {
    const cw = w || img.naturalWidth || img.width;
    const ch = h || img.naturalHeight || img.height;
    const c = makeCanvas(cw, ch);
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(img, 0, 0, cw, ch);
    return ctx.getImageData(0, 0, cw, ch);
  }

  class StyleEStateCompositor {
    constructor(baseUrlPrefix) {
      this.prefix = baseUrlPrefix || './';
      this.images = new Map();
      this.imgDataCache = new Map();
      this.surfaces = null;
      this.t2Module = null; // Intentionally null until static QA passes (D3.3)!

      // 5 full-resolution 1344x756 buffers
      this.canvases = {
        color: makeCanvas(W, H),
        depth: makeCanvas(W, H),
        emissive: makeCanvas(W, H),
        cutout: makeCanvas(W, H),
        picking: makeCanvas(W, H),
        l3: makeCanvas(W, H),
        display: makeCanvas(W, H)
      };
      this.ctx = {};
      for (const [k, c] of Object.entries(this.canvases)) {
        this.ctx[k] = c.getContext('2d', { willReadFrequently: true });
      }
      this.lastMetrics = null;
      this.lastPickGrid = new Uint8Array(W * H);
      this.lastViewLayer = 'L2';
      this.lastPlan = null;
    }

    setT2RevealModule(mod) {
      this.t2Module = mod;
    }

    async preloadAll() {
      const A = RESOLVER.LAYER_ASSETS;
      const urls = new Set([
        A.baseWild, A.baseWildDepth, A.baseWildEmissive,
        A.farMountains, A.cutoutMasksS2, A.cutoutWonderS2, A.cutoutMasksS1,
        A.l2ObjectId, A.l3New35mm, A.l3NewObjectId, A.l3NewDepth, A.l3Old29mmClean
      ]);
      for (const zid of ZONE_DRAW_ORDER) {
        const z = A.zones[zid];
        for (const st of ['s1', 's2']) {
          if (!z[st]) continue;
          urls.add(z[st].albedo);
          if (z[st].albedoRawBakedPeople) urls.add(z[st].albedoRawBakedPeople);
          if (z[st].depth) urls.add(z[st].depth);
          if (z[st].emissive) urls.add(z[st].emissive);
        }
      }
      const list = Array.from(urls);
      await Promise.all(list.map(async (rel) => {
        const img = await loadImg(this.prefix + rel);
        this.images.set(rel, img);
      }));
      // Load Exp C surfaces.json (18 baked annotations for 35mm L3)
      try {
        const r = await fetch(this.prefix + 'assets_ro/exp_harbor_review/data/surfaces.json');
        if (r.ok) this.surfaces = await r.json();
      } catch (_) {}
      return { loadedImages: list.length };
    }

    _getData(rel) {
      if (!this.imgDataCache.has(rel)) {
        const img = this.images.get(rel);
        if (!img) throw new Error('Image not loaded: ' + rel);
        this.imgDataCache.set(rel, getImgData(img));
      }
      return this.imgDataCache.get(rel);
    }

    /**
     * Build a stage map for legacy comparison rendering (world_manager or proxy bug).
     */
    _planFromStageMap(stageMap, label, allowRawCenterConflict, useRawBakedPeople) {
      const A = RESOLVER.LAYER_ASSETS;
      const zones = {};
      const cutouts = {
        quarryS1: 0, quarryS2: 0,
        centerS1: 0, centerS2: 0,
        wonderS1: 0, wonderS2: 0,
        replacesCenterCutoutRect: A.zones.wonder_bronze.replacesCenterCutoutRect
      };
      for (const zid of ZONE_DRAW_ORDER) {
        const rStage = Math.max(0, Math.min(2, Number(stageMap[zid]) || 0));
        const meta = A.zones[zid];
        const spec = rStage === 2 ? meta.s2 : (rStage === 1 ? meta.s1 : null);
        const albedo = spec
          ? ((rStage === 2 && useRawBakedPeople && spec.albedoRawBakedPeople) ? spec.albedoRawBakedPeople : spec.albedo)
          : null;
        zones[zid] = {
          id: zid,
          renderedStage: rStage,
          simStage: rStage,
          assetKey: albedo,
          depthKey: spec ? spec.depth : null,
          emissiveKey: spec ? spec.emissive : null,
          rect: spec ? spec.rect : null,
          zOrder: meta.zOrder,
          interactionEligible: true,
          playerLabel: spec ? spec.label : null
        };
        if (zid === 'quarry' && rStage === 1) cutouts.quarryS1 = 1;
        if (zid === 'quarry' && rStage === 2) cutouts.quarryS2 = 1;
        if (zid === 'center' && rStage === 1) cutouts.centerS1 = 1;
        if (zid === 'center' && rStage === 2) cutouts.centerS2 = 1;
        if (zid === 'wonder_bronze' && rStage === 1) cutouts.wonderS1 = 1;
        if (zid === 'wonder_bronze' && rStage === 2) cutouts.wonderS2 = 1;
      }
      return {
        sceneGuard: { status: label, canRenderStyleEBronzeLand: true, reason: label },
        backdrop: { drawStyleEBaseWild: true, baseAsset: A.baseWild, fallbackBanner: null },
        zones,
        cutouts,
        hotspots: []
      };
    }

    /**
     * Composites ALL 5 L2 channels (Color+Cutout, Depth, Emissive, Cutout Alpha, Picking ID).
     * Optional t2Override: { zoneId, fromStage, toStage, t01, mode: 'classical' } (ONLY active after static QA passes!).
     */
    renderL2(plan, opts) {
      const o = opts || {};
      const A = RESOLVER.LAYER_ASSETS;
      this.lastPlan = plan;
      this.lastViewLayer = 'L2';

      // Safe fallback when guard rejects (malformed, aquatic, unsupported era/habitat)
      if (!plan.sceneGuard.canRenderStyleEBronzeLand) {
        for (const k of ['color', 'depth', 'emissive', 'cutout', 'picking']) {
          const ctx = this.ctx[k];
          ctx.fillStyle = '#0d1211';
          ctx.fillRect(0, 0, W, H);
        }
        const c = this.ctx.color;
        c.strokeStyle = '#6f5c39';
        c.lineWidth = 2;
        c.strokeRect(48, 48, W - 96, H - 96);
        c.fillStyle = '#eaca89';
        c.font = '600 30px "Noto Sans CJK SC", sans-serif';
        c.textAlign = 'center';
        c.fillText(plan.backdrop.fallbackBanner || '安全回退 · 拒绝加载满建画层', W / 2, H / 2 - 22);
        c.fillStyle = '#b9c2bc';
        c.font = '18px "Noto Sans CJK SC", sans-serif';
        c.fillText(plan.sceneGuard.reason || '', W / 2, H / 2 + 24);
        c.fillStyle = '#7e8b84';
        c.font = '14px monospace';
        c.fillText(`GUARD: ${plan.sceneGuard.status} | L3: BLOCKED | FULL S2 ART: NOT LOADED`, W / 2, H / 2 + 62);
        c.textAlign = 'left';
        this.lastPickGrid.fill(0);
        this.lastMetrics = {
          layer: 'L2',
          guardStatus: plan.sceneGuard.status,
          renderedStages: Object.fromEntries(ZONE_DRAW_ORDER.map(z => [z, 0])),
          emissivePixelsTotal: 0,
          emissivePixelsByZone: {},
          skyCutoutTransparentPx: 0,
          pickableZonePixels: {}
        };
        return this.lastMetrics;
      }

      // 1. Prepare Plane 2 Albedo buffer starting from base_wild.webp
      const midCanvas = makeCanvas(W, H);
      const midCtx = midCanvas.getContext('2d', { willReadFrequently: true });
      midCtx.drawImage(this.images.get(A.baseWild), 0, 0, W, H);

      // 2. Prepare Depth & Emissive pixel arrays from base_wild
      const baseDepth = this._getData(A.baseWildDepth);
      const depthOut = new Uint8ClampedArray(baseDepth.data);

      const baseEmi = this._getData(A.baseWildEmissive);
      const emiOut = new Uint8ClampedArray(baseEmi.data);
      const emissiveContributedByZone = {};
      for (const z of ZONE_DRAW_ORDER) emissiveContributedByZone[z] = 0;

      // Helper to stamp a single zone stage into midCtx (albedo), depthOut, and emiOut
      const stampZoneStage = (zid, stNum, t2Params, globalAlphaScale) => {
        const meta = A.zones[zid];
        const spec = stNum === 2 ? meta.s2 : (stNum === 1 ? meta.s1 : null);
        if (!spec) return;
        const gScale = globalAlphaScale !== undefined ? globalAlphaScale : 1.0;
        if (gScale <= 0.001) return;

        const albedoKey = (stNum === 2 && o.useRawBakedPeople && spec.albedoRawBakedPeople)
          ? spec.albedoRawBakedPeople
          : spec.albedo;
        const rect = spec.rect;
        const albData = this._getData(albedoKey);
        const depData = this._getData(spec.depth);
        const emiData = this._getData(spec.emissive);

        const midImg = midCtx.getImageData(rect.x, rect.y, rect.w, rect.h);
        const mBuf = midImg.data;

        const useT2 = !!(t2Params && this.t2Module && typeof this.t2Module.evalClassicalSample === 'function');
        const tVal = t2Params ? t2Params.t01 : 1.0;
        const tSec = t2Params ? (t2Params.uTime !== undefined ? t2Params.uTime : tVal * 1.5) : 0.0;

        for (let ly = 0; ly < rect.h; ly++) {
          const gy = rect.y + ly;
          const vNorm = ly / Math.max(1, rect.h - 1);
          for (let lx = 0; lx < rect.w; lx++) {
            const gx = rect.x + lx;
            const li = (ly * rect.w + lx) * 4;
            const gi = (gy * W + gx) * 4;
            const zAlpha = (albData.data[li + 3] / 255) * gScale;
            if (zAlpha <= 0.001) continue;

            let rMask = 1.0;
            let t2fx = null;
            if (useT2) {
              const uNorm = lx / Math.max(1, rect.w - 1);
              const zDepthNorm = this.t2Module.unpackRG16(depData.data[li], depData.data[li + 1]);
              t2fx = this.t2Module.evalClassicalSample(uNorm, vNorm, zDepthNorm, zAlpha, tVal, t2Params.seed || 11.4, tSec);
              rMask = t2fx.rMask;
            }
            const effA = Math.max(0, Math.min(1, zAlpha * rMask));

            // Albedo alpha mix + T2 classical limestone dust / forge sparks / completion rim sweep
            const invA = 1 - effA;
            let r = mBuf[li] * invA + albData.data[li] * effA;
            let g = mBuf[li + 1] * invA + albData.data[li + 1] * effA;
            let b = mBuf[li + 2] * invA + albData.data[li + 2] * effA;
            if (t2fx) {
              if (t2fx.edgeBand > 0.001) {
                r += 245 * t2fx.edgeBand * zAlpha * 0.22;
                g += 199 * t2fx.edgeBand * zAlpha * 0.22;
                b += 117 * t2fx.edgeBand * zAlpha * 0.22;
              }
              if (t2fx.dustAlpha > 0.001) {
                const da = t2fx.dustAlpha;
                r = r * (1 - da) + t2fx.dustRgb[0] * da;
                g = g * (1 - da) + t2fx.dustRgb[1] * da;
                b = b * (1 - da) + t2fx.dustRgb[2] * da;
              }
              r += t2fx.sparkRgb[0] + t2fx.sweepRgb[0];
              g += t2fx.sparkRgb[1] + t2fx.sweepRgb[1];
              b += t2fx.sparkRgb[2] + t2fx.sweepRgb[2];
            }
            if (effA > 0.001 || (t2fx && (t2fx.dustAlpha > 0.001 || t2fx.sparkRgb[0] > 0.5 || t2fx.sweepRgb[0] > 0.5))) {
              mBuf[li] = Math.max(0, Math.min(255, Math.round(r)));
              mBuf[li + 1] = Math.max(0, Math.min(255, Math.round(g)));
              mBuf[li + 2] = Math.max(0, Math.min(255, Math.round(b)));
              mBuf[li + 3] = 255;
            }

            // Emissive mix + T2 classical sparks / golden sweep (bit-clean 0 at t>=0.999)
            const eA = Math.max(0, Math.min(1, (emiData.data[li + 3] / 255) * gScale * rMask));
            const invE = 1 - eA;
            let er = emiOut[gi] * invE + emiData.data[li] * eA;
            let eg = emiOut[gi + 1] * invE + emiData.data[li + 1] * eA;
            let eb = emiOut[gi + 2] * invE + emiData.data[li + 2] * eA;
            if (t2fx) {
              er += t2fx.emiSparkRgb[0] + t2fx.emiSweepRgb[0];
              eg += t2fx.emiSparkRgb[1] + t2fx.emiSweepRgb[1];
              eb += t2fx.emiSparkRgb[2] + t2fx.emiSweepRgb[2];
            }
            const erC = Math.max(0, Math.min(255, Math.round(er)));
            const egC = Math.max(0, Math.min(255, Math.round(eg)));
            const ebC = Math.max(0, Math.min(255, Math.round(eb)));
            if ((emiData.data[li] * eA > 12 || emiData.data[li + 1] * eA > 12 || emiData.data[li + 2] * eA > 12)
                || (t2fx && (t2fx.emiSparkRgb[0] > 12 || t2fx.emiSweepRgb[0] > 12))) {
              emissiveContributedByZone[zid]++;
            }
            emiOut[gi] = erC;
            emiOut[gi + 1] = egC;
            emiOut[gi + 2] = ebC;
            emiOut[gi + 3] = 255;

            // Depth hard alpha threshold (matches DEPTH_COMP_FRAG_T2: effA > 0.34 ? dZone : dPrev)
            const dA = (depData.data[li + 3] / 255) * gScale * rMask;
            if (dA > 0.34) {
              depthOut[gi] = depData.data[li];
              depthOut[gi + 1] = depData.data[li + 1];
              depthOut[gi + 2] = depData.data[li + 2];
              depthOut[gi + 3] = 255;
            }
          }
        }
        midCtx.putImageData(midImg, rect.x, rect.y);
      };

      const t2Ov = o.t2Transition || null;
      const renderedStages = {};
      for (const zid of ZONE_DRAW_ORDER) {
        const zp = plan.zones[zid];
        const st = zp ? zp.renderedStage : 0;
        renderedStages[zid] = st;

        if (t2Ov && t2Ov.zoneId === zid && this.t2Module) {
          // Classical S1 -> S2 transition: S1 smoothly retires while S2 rises bottom-to-top!
          const t01 = Math.max(0, Math.min(1, t2Ov.t01));
          const s1Alpha = this.t2Module.evalOldLayerRetireAlpha(t01);
          if (t2Ov.fromStage === 1 && s1Alpha > 0.001) {
            stampZoneStage(zid, 1, null, s1Alpha);
          }
          if (t2Ov.toStage === 2 && t01 > 0.001) {
            stampZoneStage(zid, 2, { t01, seed: t2Ov.seed || 11.4, uTime: t2Ov.uTime }, 1.0);
          }
        } else if (st > 0) {
          stampZoneStage(zid, st, null, 1.0);
        }
      }

      // 3. Exact Skyline Cutout Alpha (painterly_cinema_proxy_exp.js:816-842)
      const cmData = this._getData(A.cutoutMasksS2).data;
      const cm1Data = this._getData(A.cutoutMasksS1).data;
      const w2Data = this._getData(A.cutoutWonderS2).data;
      const cu = plan.cutouts;
      const rep = cu.replacesCenterCutoutRect || [0.405, 0.05, 0.597, 0.2];
      const rx0 = rep[0] * W, ry0 = rep[1] * H, rx1 = rep[2] * W, ry1 = rep[3] * H;

      const cutoutImg = new ImageData(W, H);
      const cuBuf = cutoutImg.data;
      const midFull = midCtx.getImageData(0, 0, W, H);
      const midBuf = midFull.data;

      // Prepare Plane 0 (static sky from base_wild) + Plane 1 (far_mountains_plane1 at x=-96, y=0)
      const bgCanvas = makeCanvas(W, H);
      const bgCtx = bgCanvas.getContext('2d', { willReadFrequently: true });
      bgCtx.drawImage(this.images.get(A.baseWild), 0, 0, W, H);
      const mtnImg = this.images.get(A.farMountains);
      if (mtnImg) {
        bgCtx.drawImage(mtnImg, -96, 0, 1536, 420);
      }
      const bgBuf = bgCtx.getImageData(0, 0, W, H).data;

      const finalColor = new ImageData(W, H);
      const fBuf = finalColor.data;

      let skyTransparentPx = 0;
      for (let y = 0; y < H; y++) {
        for (let x = 0; x < W; x++) {
          const i = (y * W + x) * 4;
          const cmR = cmData[i] / 255;     // base terrain
          const cmG = cmData[i + 1] / 255; // quarry S2
          let cenMask = cmData[i + 2] / 255; // center S2
          const cm1R = cm1Data[i] / 255;     // quarry S1
          const cm1G = cm1Data[i + 1] / 255; // center S1
          const cm1B = cm1Data[i + 2] / 255; // wonder S1
          const wSil = w2Data[i] / 255;      // wonder S2

          if (cu.wonderS1 > 0.001) {
            if (x >= rx0 && x <= rx1 && y >= ry0 && y <= ry1) {
              cenMask *= (1.0 - cu.wonderS1);
            }
          }
          let a = cmR;
          if (cm1R * cu.quarryS1 > a) a = cm1R * cu.quarryS1;
          if (cmG * cu.quarryS2 > a) a = cmG * cu.quarryS2;
          if (cm1G * cu.centerS1 > a) a = cm1G * cu.centerS1;
          if (cenMask * cu.centerS2 > a) a = cenMask * cu.centerS2;
          if (cm1B * cu.wonderS1 > a) a = cm1B * cu.wonderS1;
          if (wSil * cu.wonderS2 > a) a = wSil * cu.wonderS2;

          a = Math.max(0, Math.min(1, a));
          const aByte = Math.round(a * 255);
          cuBuf[i] = aByte;
          cuBuf[i + 1] = aByte;
          cuBuf[i + 2] = aByte;
          cuBuf[i + 3] = 255;

          if (a < 0.015) {
            skyTransparentPx++;
            fBuf[i] = bgBuf[i];
            fBuf[i + 1] = bgBuf[i + 1];
            fBuf[i + 2] = bgBuf[i + 2];
            fBuf[i + 3] = 255;
          } else {
            const inv = 1 - a;
            fBuf[i] = bgBuf[i] * inv + midBuf[i] * a;
            fBuf[i + 1] = bgBuf[i + 1] * inv + midBuf[i + 1] * a;
            fBuf[i + 2] = bgBuf[i + 2] * inv + midBuf[i + 2] * a;
            fBuf[i + 3] = 255;
          }
        }
      }

      // Write Color, Depth, Emissive, Cutout canvases
      this.ctx.color.putImageData(finalColor, 0, 0);
      this.ctx.depth.putImageData(new ImageData(depthOut, W, H), 0, 0);
      this.ctx.emissive.putImageData(new ImageData(emiOut, W, H), 0, 0);
      this.ctx.cutout.putImageData(cutoutImg, 0, 0);

      // 4. Build State-Gated Picking Buffer (NEVER leaks unbuilt/locked S2 silhouettes!)
      const rawId = this._getData(A.l2ObjectId).data;
      const pickVis = new ImageData(W, H);
      const pv = pickVis.data;
      const idPalette = {
        0: [24, 38, 60], 1: [76, 86, 70], 2: [38, 128, 145],
        3: [196, 134, 62], 4: [176, 198, 66], 5: [215, 168, 92],
        6: [220, 86, 48], 7: [72, 188, 210], 8: [255, 224, 88], 9: [96, 220, 240]
      };
      const idToZone = { 3: 'quarry', 4: 'farm', 5: 'center', 6: 'industry', 7: 'river', 8: 'wonder_bronze', 9: 'river' };
      const pickableZonePixels = {};

      // Pre-fetch S1 alpha buffers for zones currently rendered at S1 so S1 picking matches S1 footprint (not S2 bridge!)
      const s1Alphas = {};
      for (const zid of ZONE_DRAW_ORDER) {
        if (renderedStages[zid] === 1) {
          const spec = A.zones[zid].s1;
          s1Alphas[zid] = { rect: spec.rect, data: this._getData(spec.albedo).data };
        }
      }

      for (let y = 0; y < H; y++) {
        for (let x = 0; x < W; x++) {
          const idx = y * W + x;
          const i = idx * 4;
          const rawVal = rawId[i];
          let outId = rawVal;
          const mappedZone = idToZone[rawVal];
          if (mappedZone) {
            const rSt = renderedStages[mappedZone] || 0;
            if (rSt === 0) {
              // Suppress unbuilt/locked zone ID! Fall back to terrain/water (1)
              outId = 1;
            } else if (rSt === 1) {
              // For S1, only keep pick ID if inside S1's actual painted alpha footprint!
              const sa = s1Alphas[mappedZone];
              const rx = x - sa.rect.x;
              const ry = y - sa.rect.y;
              let insideS1 = false;
              if (rx >= 0 && rx < sa.rect.w && ry >= 0 && ry < sa.rect.h) {
                if (sa.data[(ry * sa.rect.w + rx) * 4 + 3] > 24) insideS1 = true;
              }
              if (!insideS1) outId = 1;
              else if (mappedZone === 'river') outId = 7; // S1 has no stone bridge (ID 9)!
            }
          }
          // Also pick S1 footprints where S2 rawId was terrain/water (since S1 rect can differ from S2 ID!)
          if (outId <= 2) {
            for (const [zid, sa] of Object.entries(s1Alphas)) {
              const rx = x - sa.rect.x;
              const ry = y - sa.rect.y;
              if (rx >= 0 && rx < sa.rect.w && ry >= 0 && ry < sa.rect.h) {
                if (sa.data[(ry * sa.rect.w + rx) * 4 + 3] > 24) {
                  outId = zid === 'quarry' ? 3 : zid === 'farm' ? 4 : zid === 'center' ? 5 : zid === 'industry' ? 6 : zid === 'river' ? 7 : 8;
                  break;
                }
              }
            }
          }
          this.lastPickGrid[idx] = outId;
          const col = idPalette[outId] || [255, 0, 255];
          pv[i] = col[0];
          pv[i + 1] = col[1];
          pv[i + 2] = col[2];
          pv[i + 3] = 255;
          if (outId >= 3) {
            const zKey = idToZone[outId];
            pickableZonePixels[zKey] = (pickableZonePixels[zKey] || 0) + 1;
          }
        }
      }
      this.ctx.picking.putImageData(pickVis, 0, 0);

      // 5. Measure Emissive Pixels (total + exact per-zone contribution without rect overlap bleed!)
      let emissiveTotal = 0;
      for (let i = 0; i < emiOut.length; i += 4) {
        if (emiOut[i] > 12 || emiOut[i + 1] > 12 || emiOut[i + 2] > 12) emissiveTotal++;
      }

      this.lastMetrics = {
        layer: 'L2',
        guardStatus: plan.sceneGuard.status,
        renderedStages,
        emissivePixelsTotal: emissiveTotal,
        emissivePixelsByZone: emissiveContributedByZone,
        skyCutoutTransparentPx: skyTransparentPx,
        pickableZonePixels
      };
      return this.lastMetrics;
    }

    /**
     * Render L3 view (either genuine positive match OR deliberate leakage counterexample OR safe L2 fallback zoom).
     * mode: 'auto_controlled' | 'forced_leak_35mm' | 'old_29mm_ref_only' | 'l2_safe_zoom'
     */
    renderL3(plan, mode, showDebugOverlay) {
      const A = RESOLVER.LAYER_ASSETS;
      this.lastPlan = plan;
      const c = this.ctx.l3;

      if (mode === 'old_29mm_ref_only') {
        this.lastViewLayer = 'L3_OLD_29MM_REF';
        c.drawImage(this.images.get(A.l3Old29mmClean), 0, 0, W, H);
        if (showDebugOverlay) {
          this._drawBanner(c, '旧 29mm 清底图 · 仅作装卸对照（非同机位 · 已画入横桥/摊棚/塔 · 不可作未建河港回退图）', '#c9933b');
        }
        return { layer: 'L3_OLD_29MM_REF', leakedIds: [], leakedPixelsTotal: 0 };
      }

      if (mode === 'auto_controlled' && !plan.l3Harbor.allowed) {
        // SAFE FALLBACK: Keep true layered L2! (Optionally zoom smoothly to verified L2 river if allowed)
        this.renderL2(plan, {});
        this.lastViewLayer = 'L2_SAFE_FALLBACK';
        c.drawImage(this.canvases.color, 0, 0);
        if (showDebugOverlay) {
          this._drawBanner(c, `安全回退 · 留在已验证 L2（阻止 35mm 满建图泄露 ${plan.l3Harbor.blockedLeaks.length} 项未建内容；L3 美术覆盖仍空缺）`, '#2e7d5b');
        }
        return {
          layer: 'L2_SAFE_FALLBACK',
          allowed: false,
          blockedLeaks: plan.l3Harbor.blockedLeaks,
          leakedPixelsTotal: 0
        };
      }

      if (mode === 'l2_safe_zoom' && !plan.l3Harbor.allowed) {
        // Safe macro zoom on verified L2 river region (0 leaked unbuilt geometry!)
        this.renderL2(plan, {});
        this.lastViewLayer = 'L2_SAFE_ZOOM';
        // Crop verified L2 around river [x=220, y=240, w=896, h=504] -> 1.5x zoom keeping 16:9
        c.drawImage(this.canvases.color, 220, 240, 896, 504, 0, 0, W, H);
        if (showDebugOverlay) {
          this._drawBanner(c, '安全回退 · 已验证 L2 河岸 1.5× 局部放大（零未建结构泄露 · 非独立 L3 美术）', '#2e7d5b');
        }
        return {
          layer: 'L2_SAFE_ZOOM',
          allowed: false,
          blockedLeaks: plan.l3Harbor.blockedLeaks,
          leakedPixelsTotal: 0
        };
      }

      // Either positive match (auto_controlled && allowed) OR deliberate leakage (forced_leak_35mm)
      const isForcedLeak = (mode === 'forced_leak_35mm' && !plan.l3Harbor.allowed);
      this.lastViewLayer = isForcedLeak ? 'L3_FORCED_LEAK' : 'L3_POSITIVE_35MM';
      c.drawImage(this.images.get(A.l3New35mm), 0, 0, W, H);

      // Compute exact leaked pixels using l3_object_id.png!
      const idData = this._getData(A.l3NewObjectId).data;
      const idToZone = { 3: 'quarry', 4: 'farm', 5: 'center', 6: 'industry', 7: 'river', 8: 'wonder_bronze', 9: 'river' };
      const leakedByZone = {};
      let leakedTotal = 0;

      // Determine which zones baked into 35mm L3 are NOT actually built to S2 in this snapshot!
      const missingInSim = new Set();
      for (const zid of ZONE_DRAW_ORDER) {
        const zp = plan.zones[zid];
        if (!zp || zp.renderedStage < 2) missingInSim.add(zid);
      }

      // Update picking buffer for L3
      for (let idx = 0; idx < W * H; idx++) {
        const val = idData[idx * 4];
        this.lastPickGrid[idx] = val;
        const z = idToZone[val];
        if (z && missingInSim.has(z)) {
          leakedByZone[z] = (leakedByZone[z] || 0) + 1;
          leakedTotal++;
        }
      }

      if (showDebugOverlay) {
        if (isForcedLeak && leakedTotal > 0) {
          // Tint leaked pixels with crisp semi-transparent magenta/red outline so reviewer immediately sees every leaked zone!
          const ov = c.getImageData(0, 0, W, H);
          const ob = ov.data;
          const leakColor = {
            wonder_bronze: [255, 45, 95],
            industry: [255, 115, 20],
            center: [240, 70, 210],
            farm: [255, 220, 40],
            quarry: [180, 110, 255],
            river: [50, 220, 255]
          };
          for (let idx = 0; idx < W * H; idx++) {
            const val = idData[idx * 4];
            const z = idToZone[val];
            if (z && missingInSim.has(z)) {
              const col = leakColor[z] || [255, 50, 50];
              const i = idx * 4;
              ob[i] = Math.round(ob[i] * 0.55 + col[0] * 0.45);
              ob[i + 1] = Math.round(ob[i + 1] * 0.55 + col[1] * 0.45);
              ob[i + 2] = Math.round(ob[i + 2] * 0.55 + col[2] * 0.45);
            }
          }
          c.putImageData(ov, 0, 0);

          // Draw explicit callout boxes for wonder dome (including sun rays extending outside ID 8!) & baked items
          if (missingInSim.has('wonder_bronze')) {
            c.strokeStyle = '#ff2d5f';
            c.lineWidth = 3;
            c.strokeRect(465, 98, 175, 118);
            c.fillStyle = 'rgba(20,10,14,0.88)';
            c.fillRect(465, 72, 275, 24);
            c.fillStyle = '#ff6b8b';
            c.font = 'bold 13px "Noto Sans CJK SC", sans-serif';
            c.fillText('泄露：成品金顶 + 柱廊 + 日芒 (ID 8 超界)', 471, 89);
          }
          if (missingInSim.has('industry')) {
            c.strokeStyle = '#ff7314';
            c.lineWidth = 3;
            c.strokeRect(20, 270, 250, 175);
            c.fillStyle = 'rgba(20,12,8,0.88)';
            c.fillRect(20, 244, 245, 24);
            c.fillStyle = '#ff9c4a';
            c.font = 'bold 13px "Noto Sans CJK SC", sans-serif';
            c.fillText('泄露：左岸青铜铸炉群与炉火 (ID 6)', 26, 261);
          }
          this._drawBanner(c, `故意泄露反例 · 强切 C 满建 35mm L3：泄露 ${leakedTotal.toLocaleString()} px（含未建 ${Array.from(missingInSim).join(', ')} + 18 处画死人物/货堆/火光）`, '#b4233b');
        } else if (!isForcedLeak) {
          // Positive case: optionally outline C's 18 baked items when debug is ON
          if (this.surfaces && this.surfaces.new && Array.isArray(this.surfaces.new.static)) {
            c.strokeStyle = 'rgba(234,202,137,0.8)';
            c.lineWidth = 1.5;
            c.font = '11px monospace';
            for (const [x1, y1, x2, y2, tag] of this.surfaces.new.static) {
              c.strokeRect(x1, y1, x2 - x1, y2 - y1);
              c.fillStyle = 'rgba(15,18,17,0.82)';
              c.fillRect(x1, y1 - 14, 20, 14);
              c.fillStyle = '#eaca89';
              c.fillText(tag, x1 + 3, y1 - 3);
            }
          }
          this._drawBanner(c, 'L3 正例（六区全 S2 + 货港 + 铸炉）· 35mm 地点远景（保留 18 处静物与灯塔/太阳塔命名差异注记；装船仅作演示）', '#2e7d5b');
        }
      }

      return {
        layer: this.lastViewLayer,
        allowed: plan.l3Harbor.allowed,
        isForcedLeak,
        missingZonesInSim: Array.from(missingInSim),
        leakedByZone,
        leakedPixelsTotal: leakedTotal
      };
    }

    _drawBanner(ctx, text, bgColor) {
      ctx.save();
      ctx.fillStyle = bgColor || 'rgba(16,20,18,0.88)';
      ctx.globalAlpha = 0.90;
      ctx.fillRect(0, 0, W, 34);
      ctx.globalAlpha = 1.0;
      ctx.fillStyle = '#fff9eb';
      ctx.font = '600 14px "Noto Sans CJK SC", sans-serif';
      ctx.fillText(text, 16, 22);
      ctx.restore();
    }

    /**
     * Render into display canvas with chosen channel view ('color' | 'depth' | 'emissive' | 'cutout' | 'picking' | 'l3').
     */
    presentTo(targetCanvas, channel) {
      const ch = channel || 'color';
      const src = this.canvases[ch] || this.canvases.color;
      const ctx = targetCanvas.getContext('2d');
      ctx.clearRect(0, 0, targetCanvas.width, targetCanvas.height);
      if (ch === 'depth') {
        // Render readable grayscale visualization from RG16 depth on display canvas (raw RG16 stays untouched in canvases.depth!)
        const raw = this.ctx.depth.getImageData(0, 0, W, H);
        const vis = new ImageData(W, H);
        for (let i = 0; i < raw.data.length; i += 4) {
          const d = raw.data[i]; // High byte of RG16 depth
          vis.data[i] = d;
          vis.data[i + 1] = Math.min(255, Math.round(d * 1.05));
          vis.data[i + 2] = Math.min(255, Math.round(255 - d * 0.4));
          vis.data[i + 3] = 255;
        }
        const tmp = makeCanvas(W, H);
        tmp.getContext('2d').putImageData(vis, 0, 0);
        ctx.drawImage(tmp, 0, 0, targetCanvas.width, targetCanvas.height);
      } else {
        ctx.drawImage(src, 0, 0, targetCanvas.width, targetCanvas.height);
      }
    }

    /**
     * Zero-spoiler hover/click object picking on current view (NEVER mutates sim or view stages!).
     */
    pickAtUV(u, v) {
      const x = Math.max(0, Math.min(W - 1, Math.floor(u * W)));
      const y = Math.max(0, Math.min(H - 1, Math.floor(v * H)));
      const id = this.lastPickGrid[y * W + x] || 0;
      const isL3 = this.lastViewLayer === 'L3_POSITIVE_35MM' || this.lastViewLayer === 'L3_FORCED_LEAK';
      const tbl = isL3 ? L3_NEW_OBJ_LABELS : L2_OBJ_LABELS;
      const info = tbl[id] || { zoneId: null, label: '未知' };

      // Zero-spoiler gate for player-facing label
      let playerText = info.label;
      if (info.zoneId && this.lastPlan && this.lastPlan.zones[info.zoneId]) {
        const zp = this.lastPlan.zones[info.zoneId];
        if (!isL3) {
          playerText = zp.playerLabel || '山谷地形';
        } else if (this.lastViewLayer === 'L3_FORCED_LEAK' && zp.renderedStage < 2) {
          playerText = `[泄露拾取] ${info.label}（快照实际为 S${zp.simStage}）`;
        }
      }
      return {
        x, y, id,
        zoneId: info.zoneId,
        debugLabel: info.label,
        playerLabel: playerText,
        viewLayer: this.lastViewLayer
      };
    }

    /**
     * Compute exact pixel diff between two ImageData buffers with explicit threshold tolerance.
     */
    static diffImageData(imgA, imgB, maxChanTol) {
      const tol = maxChanTol !== undefined ? maxChanTol : 0;
      const a = imgA.data;
      const b = imgB.data;
      let diffPx = 0;
      let maxAbsDiff = 0;
      let sumAbsDiff = 0;
      const totalPx = a.length / 4;
      for (let i = 0; i < a.length; i += 4) {
        const dr = Math.abs(a[i] - b[i]);
        const dg = Math.abs(a[i + 1] - b[i + 1]);
        const db = Math.abs(a[i + 2] - b[i + 2]);
        const m = Math.max(dr, dg, db);
        if (m > maxAbsDiff) maxAbsDiff = m;
        sumAbsDiff += dr + dg + db;
        if (m > tol) diffPx++;
      }
      return {
        totalPixels: totalPx,
        toleranceMaxChan: tol,
        diffPixels: diffPx,
        diffPct: Math.round((diffPx / totalPx) * 100000) / 1000,
        maxAbsChannelDiff: maxAbsDiff,
        meanAbsRgbDiff: Math.round((sumAbsDiff / (totalPx * 3)) * 10000) / 10000
      };
    }
  }

  return { W, H, ZONE_DRAW_ORDER, StyleEStateCompositor };
});
