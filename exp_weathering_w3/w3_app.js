/* Starfire W3 Dual-Camera Review Workbench (Zero external deps; clean-dir standalone) */
(() => {
  "use strict";

  const IMG_W = 1344;
  const IMG_H = 756;

  // Exact sRGB <-> Linear Rec.709 LUTs (identical to Python verify_w2b_s3.py / M3 compositor)
  const SRGB_TO_LIN = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    const x = i / 255.0;
    SRGB_TO_LIN[i] = x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
  }
  const LIN_TO_SRGB_U8 = (v) => {
    const x = v < 0 ? 0 : (v > 1 ? 1 : v);
    const s = x <= 0.0031308 ? 12.92 * x : 1.055 * Math.pow(x, 1.0 / 2.4) - 0.055;
    const r = Math.round(s * 255.0);
    return r < 0 ? 0 : (r > 255 ? 255 : r);
  };
  const smoothstep = (e0, e1, x) => {
    const t = Math.max(0, Math.min(1, (x - e0) / Math.max(e1 - e0, 1e-6)));
    return t * t * (3 - 2 * t);
  };

  // Load image into ImageData
  const loadImageData = (url) =>
    new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const c = document.createElement("canvas");
        c.width = img.naturalWidth;
        c.height = img.naturalHeight;
        const ctx = c.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(img, 0, 0);
        resolve(ctx.getImageData(0, 0, c.width, c.height));
      };
      img.onerror = () => reject(new Error("Failed to load image: " + url));
      img.src = url;
    });

  const loadJson = async (url) => {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${url}`);
    return res.json();
  };

  // Shared state
  const state = {
    tab: "live_dual",
    camView: "both",      // both | work | lookback
    frame: 111,           // 111 | 130 | 136 | 161
    scale: "fit",         // fit | native
    enabled: true,
    rainWetness: 1.0,
    dryTimeMin: 28.0,
    presetId: "S3_partial_damp",
    m1Tier: "rec",        // rec | Cstone_Awood | full_CC | B_uniform | A_dry | fault_clock | fault_seam
    blindIdx: 0,
    blindScale: "fit",
    sweeping: false,
    sweepRaf: 0,
  };

  const assets = {
    worldState: null,
    s3Metrics: null,
    m3Audit: null,
    presets: null,
    blindKey: null,
    // Static masks
    e0StoneD: null,
    e0WoodD: null,
    m1StoneCNoG: null,
    m1StoneCFull: null,
    m1StoneFault: null,
    m1WoodC: null,
    m1WoodBL8: null,
    // Keyframe caches
    workDry: {},
    lookbackDry: {},
    workWoodActor: {},
    lookbackWoodActor: {},
  };

  // Exact Linear Rec.709 ROI wetness compositor matching verify_w2b_s3.py
  function compositeSurfaceOnCanvas(outData, baseData, roi, maskData, mat, opts) {
    const [x0, y0, rw, rh] = roi;
    const { enabled, rainWetness, dryTimeMin, uniformRGB, uniformScalarRGB, actorProtectData } = opts;
    const basePx = baseData.data;
    const outPx = outData.data;
    const mPx = maskData.data;
    const aProt = actorProtectData ? actorProtectData.data : null;

    const tNorm = Math.max(0, Math.min(1, dryTimeMin / 90.0));
    const active = enabled && rainWetness > 1e-6 && tNorm < 1.0;

    let sumBaseL = 0, sumOutL = 0, sumW = 0, sumA = 0;
    const endFade = 1.0 - smoothstep(0.92, 1.0, tNorm);
    const evapBudget = tNorm * mat.evap_rate;
    const cBase = mat.capacity_base;
    const cScale = mat.capacity_retain_scale;
    const fWidth = mat.front_width;
    const dkMax = mat.wet_darken_max;
    const pudDk = mat.puddle_extra_darken;
    const rimDk = mat.capillary_rim_darken;
    const satB = mat.sat_boost;
    const shGuard = mat.shadow_floor_guard;
    const coolR = mat.cool_sky_tint[0], coolG = mat.cool_sky_tint[1], coolB = mat.cool_sky_tint[2];

    for (let ly = 0; ly < rh; ly++) {
      const fy = y0 + ly;
      const rowOffFull = fy * IMG_W;
      const rowOffRoi = ly * rw;
      for (let lx = 0; lx < rw; lx++) {
        const rIdx = (rowOffRoi + lx) * 4;
        const alphaU8 = mPx[rIdx + 3];
        if (alphaU8 === 0) continue;
        // Strictly protect dynamic actor pixels (ship/worker/crate)
        if (aProt && aProt[rIdx] > 127) continue;

        const fIdx = (rowOffFull + x0 + lx) * 4;
        const br = basePx[fIdx], bg = basePx[fIdx + 1], bb = basePx[fIdx + 2];
        const aF = alphaU8 / 255.0;
        const bl255 = 0.2126 * br + 0.7152 * bg + 0.0722 * bb;
        sumBaseL += bl255 * aF;
        sumA += aF;

        if (!active) {
          sumOutL += bl255 * aF;
          continue;
        }

        const rLin = SRGB_TO_LIN[br], gLin = SRGB_TO_LIN[bg], bLin = SRGB_TO_LIN[bb];
        let oR, oG, oB, W = 0;

        if (uniformRGB) {
          // Mode B: direct linear RGB multiplier scaled by current rain & drying progress
          const timeScale = rainWetness * (1.0 - smoothstep(0.0, 1.0, tNorm));
          const mulR = 1.0 - (1.0 - uniformRGB[0]) * timeScale;
          const mulG = 1.0 - (1.0 - uniformRGB[1]) * timeScale;
          const mulB = 1.0 - (1.0 - uniformRGB[2]) * timeScale;
          oR = rLin * (1 - aF) + Math.min(1, rLin * mulR) * aF;
          oG = gLin * (1 - aF) + Math.min(1, gLin * mulG) * aF;
          oB = bLin * (1 - aF) + Math.min(1, bLin * mulB) * aF;
          W = (1.0 - mulG) * 1.4;
        } else {
          const ponding = uniformScalarRGB ? uniformScalarRGB[0] / 255.0 : mPx[rIdx] / 255.0;
          const edgeDrain = uniformScalarRGB ? uniformScalarRGB[1] / 255.0 : mPx[rIdx + 1] / 255.0;
          const sunExp = uniformScalarRGB ? uniformScalarRGB[2] / 255.0 : mPx[rIdx + 2] / 255.0;

          const retain = Math.max(0, Math.min(1, 0.56 * ponding + 0.34 * (1 - sunExp) + 0.14 * edgeDrain * ponding));
          const cap = cBase + cScale * retain;
          const dryFront = smoothstep(0.0, fWidth, cap - evapBudget);
          const wetInit = Math.max(0, Math.min(1, 0.46 + 0.54 * (0.72 * ponding + 0.28 * (1 - sunExp)) * (0.50 + 0.50 * edgeDrain)));
          W = Math.max(0, Math.min(1, rainWetness * wetInit * dryFront * endFade));

          const lumB = 0.2126 * rLin + 0.7152 * gLin + 0.0722 * bLin;
          const sGuard = shGuard + (1 - shGuard) * Math.min(1, lumB / 0.14);
          const rim = Math.exp(-0.5 * Math.pow((W - 0.38) / 0.16, 2)) * smoothstep(0.05, 0.22, W) * (1 - smoothstep(0.68, 0.90, W));
          const pFilm = smoothstep(0.48, 0.88, W) * smoothstep(0.42, 0.85, ponding);
          const atten = Math.max(0.14, Math.min(1.0, 1.0 - (dkMax * W + pudDk * pFilm + rimDk * rim) * sGuard));
          const sat = 1.0 + satB * W * (1 - 0.35 * pFilm);
          const tW = 0.35 * W + 0.45 * pFilm;

          const cR = Math.max(0, Math.min(1, (lumB + (rLin - lumB) * sat) * atten * (1 - tW + coolR * tW)));
          const cG = Math.max(0, Math.min(1, (lumB + (gLin - lumB) * sat) * atten * (1 - tW + coolG * tW)));
          const cB = Math.max(0, Math.min(1, (lumB + (bLin - lumB) * sat) * atten * (1 - tW + coolB * tW)));

          oR = rLin * (1 - aF) + cR * aF;
          oG = gLin * (1 - aF) + cG * aF;
          oB = bLin * (1 - aF) + cB * aF;
        }

        const nr = LIN_TO_SRGB_U8(oR), ng = LIN_TO_SRGB_U8(oG), nb = LIN_TO_SRGB_U8(oB);
        outPx[fIdx] = nr;
        outPx[fIdx + 1] = ng;
        outPx[fIdx + 2] = nb;
        sumOutL += (0.2126 * nr + 0.7152 * ng + 0.0722 * nb) * aF;
        sumW += W * aF;
      }
    }
    const denom = Math.max(sumA, 1e-6);
    return {
      meanDeltaL: (sumOutL - sumBaseL) / denom,
      meanW: sumW / denom,
    };
  }

  async function ensureFrameLoaded(f) {
    const key = String(f);
    const jobs = [];
    if (!assets.workDry[key]) jobs.push(loadImageData(`shots/m3_work_f${f}_dry.png`).then((d) => (assets.workDry[key] = d)));
    if (!assets.lookbackDry[key]) jobs.push(loadImageData(`shots/m3_lookback_f${f}_dry.png`).then((d) => (assets.lookbackDry[key] = d)));
    if (!assets.workWoodActor[key]) jobs.push(loadImageData(`layers/workbench_actor_protect/work_wood_actor_f${f}.png`).then((d) => (assets.workWoodActor[key] = d)));
    if (!assets.lookbackWoodActor[key]) jobs.push(loadImageData(`layers/workbench_actor_protect/lookback_wood_actor_f${f}.png`).then((d) => (assets.lookbackWoodActor[key] = d)));
    if (jobs.length) await Promise.all(jobs);
  }

  async function renderLive() {
    if (!assets.worldState) return;
    await ensureFrameLoaded(state.frame);
    const fKey = String(state.frame);
    const mats = assets.worldState.shared_material_params;
    const m1Specs = assets.s3Metrics.m1_surface_specs;
    const woodScalar = assets.worldState.m1_lookback_recommended_config.wood_jetty.uniform_const_rgb_u8;

    // 1. Render Cam_E0_Work (W2b D+D)
    const cWork = document.getElementById("canvasWork");
    const ctxW = cWork.getContext("2d");
    const baseW = assets.workDry[fKey];
    const outW = new ImageData(new Uint8ClampedArray(baseW.data), IMG_W, IMG_H);

    const wStoneTel = compositeSurfaceOnCanvas(outW, baseW, [760, 404, 584, 352], assets.e0StoneD, mats.stone_quay, {
      enabled: state.enabled,
      rainWetness: state.rainWetness,
      dryTimeMin: state.dryTimeMin,
    });
    const wWoodTel = compositeSurfaceOnCanvas(outW, baseW, [596, 350, 472, 128], assets.e0WoodD, mats.wood_jetty, {
      enabled: state.enabled,
      rainWetness: state.rainWetness,
      dryTimeMin: state.dryTimeMin,
      actorProtectData: assets.workWoodActor[fKey],
    });
    ctxW.putImageData(outW, 0, 0);

    // 2. Render Cam_M1_Lookback (selected tier or fault!)
    const cLb = document.getElementById("canvasLookback");
    const ctxL = cLb.getContext("2d");
    const baseL = assets.lookbackDry[fKey];
    const outL = new ImageData(new Uint8ClampedArray(baseL.data), IMG_W, IMG_H);

    const m1DryMin = state.m1Tier === "fault_clock" ? 0.0 : state.dryTimeMin;
    const m1Enabled = state.enabled && state.m1Tier !== "A_dry";
    const m1Rain = state.m1Tier === "fault_clock" ? 1.0 : state.rainWetness;

    let lbStoneTel = { meanDeltaL: 0, meanW: 0 };
    let lbWoodTel = { meanDeltaL: 0, meanW: 0 };

    if (m1Enabled) {
      if (state.m1Tier === "B_uniform") {
        // Uniform equal-mean-luma B on both stone & wood (driven by shared clock; S3 stone ΔL=-11.40, wood ΔL=-15.08)
        lbStoneTel = compositeSurfaceOnCanvas(outL, baseL, m1Specs.stone_quay.roi_xywh, assets.m1StoneCNoG, mats.stone_quay, {
          enabled: true, rainWetness: m1Rain, dryTimeMin: m1DryMin,
          uniformScalarRGB: [76.25, 255, 210],
        });
        lbWoodTel = compositeSurfaceOnCanvas(outL, baseL, m1Specs.wood_jetty.roi_xywh, assets.m1WoodBL8Alpha, mats.wood_jetty, {
          enabled: true, rainWetness: m1Rain, dryTimeMin: m1DryMin,
          uniformScalarRGB: woodScalar,
          actorProtectData: assets.lookbackWoodActor[fKey],
        });
      } else {
        const stoneMask =
          state.m1Tier === "fault_seam" ? assets.m1StoneFault :
          state.m1Tier === "full_CC" ? assets.m1StoneCFull :
          assets.m1StoneCNoG;
        lbStoneTel = compositeSurfaceOnCanvas(outL, baseL, m1Specs.stone_quay.roi_xywh, stoneMask, mats.stone_quay, {
          enabled: true, rainWetness: m1Rain, dryTimeMin: m1DryMin,
        });

        if (state.m1Tier === "full_CC") {
          lbWoodTel = compositeSurfaceOnCanvas(outL, baseL, m1Specs.wood_jetty.roi_xywh, assets.m1WoodC, mats.wood_jetty, {
            enabled: true, rainWetness: m1Rain, dryTimeMin: m1DryMin,
            actorProtectData: assets.lookbackWoodActor[fKey],
          });
        } else if (state.m1Tier !== "Cstone_Awood") {
          lbWoodTel = compositeSurfaceOnCanvas(outL, baseL, m1Specs.wood_jetty.roi_xywh, assets.m1WoodBL8Alpha, mats.wood_jetty, {
            enabled: true, rainWetness: m1Rain, dryTimeMin: m1DryMin,
            uniformScalarRGB: woodScalar,
            actorProtectData: assets.lookbackWoodActor[fKey],
          });
        }
      }
    }
    ctxL.putImageData(outL, 0, 0);

    // Update layout visibility & scale
    const cardW = document.getElementById("cardWork");
    const cardL = document.getElementById("cardLookback");
    cardW.style.display = state.camView === "lookback" ? "none" : "block";
    cardL.style.display = state.camView === "work" ? "none" : "block";
    const isNative = state.scale === "native";
    cWork.classList.toggle("native-1to1", isNative);
    cLb.classList.toggle("native-1to1", isNative);
    cardW.classList.toggle("single-native", isNative && state.camView !== "both");
    cardL.classList.toggle("single-native", isNative && state.camView !== "both");

    // Update card headers & telemetry
    const tierTitles = {
      rec: "Cam_M1_Lookback · W3 推荐（石岸 C_noG 53.4KB + 木板 B 534B）",
      Cstone_Awood: "Cam_M1_Lookback · 石岸 C_noG + 木板 A 关闭（53.4KB）",
      full_CC: "Cam_M1_Lookback · 全 C 档 RGBA（72.4KB）",
      B_uniform: "Cam_M1_Lookback · B 档分材质均匀处理（1.6KB L8）",
      A_dry: "Cam_M1_Lookback · A 档晴天干画基准（0B）",
      fault_clock: "Cam_M1_Lookback · ⚠ 反例 A：错步时钟（强制 0 min）",
      fault_seam: "Cam_M1_Lookback · ⚠ 反例 B：世界石缝错位投影",
    };
    document.getElementById("lookbackCardTitle").textContent = tierTitles[state.m1Tier];
    document.getElementById("workCardStat").textContent =
      `f${state.frame} | t=${state.dryTimeMin.toFixed(0)}m | 石 ΔL=${wStoneTel.meanDeltaL.toFixed(1)} / 木 ΔL=${wWoodTel.meanDeltaL.toFixed(1)}`;
    document.getElementById("lookbackCardStat").textContent =
      `f${state.frame} | t=${m1DryMin.toFixed(0)}m | 石 ΔL=${lbStoneTel.meanDeltaL.toFixed(1)} / 木 ΔL=${lbWoodTel.meanDeltaL.toFixed(1)}`;

    const faultBanner =
      state.m1Tier === "fault_clock"
        ? `<span class="badge-warn">⚠ 门禁告警: CLOCK_DESYNC (E0=${state.dryTimeMin.toFixed(0)}m vs M1=0m) + WETNESS_JUMP</span>`
        : state.m1Tier === "fault_seam"
        ? `<span class="badge-warn">⚠ 门禁告警: MISALIGNED_WORLD_PROJECTION (3D 重合 r=0.129 &lt; 0.70)</span>`
        : state.m1Tier === "A_dry"
        ? `<span class="badge-ok">✓ 回望已切至 A 干画回退（0 LSB 还原 M3 晴天回望）</span>`
        : state.m1Tier === "B_uniform"
        ? `<span class="badge-ok">✓ 双镜时钟同步（回望处于 B 分材质均匀等均值对照态 · 6 桶保护=0px）</span>`
        : `<span class="badge-ok">✓ 双镜时钟同步 (Δclock=0.0m · 3D 重合 r=0.903 · 6 桶保护=0px)</span>`;

    document.getElementById("liveTelemetry").innerHTML = `
      <span>动作帧: <strong>f${state.frame}</strong> (独立于天气)</span>
      <span>共用天气时钟: <strong>${state.enabled ? state.dryTimeMin.toFixed(0) + " min" : "S0 关闭"}</strong></span>
      <span>E0 石岸 mean_W: <strong>${wStoneTel.meanW.toFixed(3)}</strong></span>
      <span>M1 石岸 mean_W: <strong>${lbStoneTel.meanW.toFixed(3)}</strong></span>
      <span>E0 木板 mean_W: <strong>${wWoodTel.meanW.toFixed(3)}</strong></span>
      <span>M1 木板 mean_W: <strong>${lbWoodTel.meanW.toFixed(3)}</strong></span>
      ${faultBanner}
    `;
  }

  function buildByteBillTable() {
    const co = assets.s3Metrics.channel_omission_audit;
    const reg = assets.s3Metrics.cross_camera_3d_overlap_continuity;
    const prot6 = assets.m3Audit.six_bucket_protection_audit;
    document.getElementById("byteBillMount").innerHTML = `
      <table class="metrics-tbl">
        <thead>
          <tr><th>项目 / 机位</th><th>选用档位与通道</th><th>新增运行字节</th><th>可省略通道与说明</th></tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>共用参数 (两镜共享)</strong></td>
            <td><code>presets_w3.json</code> (2,455 B) + <code>w3_shared_world_state.json</code> (21,379 B)</td>
            <td><strong>23,834 B</strong> (运行时核心标量 ~2.5 KB)</td>
            <td>同一套停雨时钟、石/木蒸发参数与 3D 世界坐标低洼/斜影描述</td>
          </tr>
          <tr>
            <td><strong>Cam_E0_Work</strong> (作业近景)</td>
            <td>直接复用 W2b <code>D+D</code>（石 103,849 B + 木 41,296 B）</td>
            <td><strong>0 B</strong> (W3 零新增)</td>
            <td>直接沿用 W2b 交接资产（145,145 B 掩码）</td>
          </tr>
          <tr>
            <td><strong>Cam_M1_Lookback · 石岸</strong> (6.82%)</td>
            <td><strong>推荐 <code>C_noG</code></strong> (<code>m1_stone_quay_C_noG_mask_rgba.png</code>)</td>
            <td><strong>${co.m1_stone_noG_rgba_bytes.toLocaleString()} B</strong> (52.2 KiB)</td>
            <td>省略 <strong>G 通道</strong>（固定 255，岸缘排水已在生成 R 时乘入；S3 差 <code>0.004/255</code>，省 <code>${co.m1_stone_noG_bytes_saved.toLocaleString()} B</code>）；R 积水与 B 阴影不可省</td>
          </tr>
          <tr>
            <td><strong>Cam_M1_Lookback · 木板</strong> (0.59%)</td>
            <td><strong>推荐 <code>B</code> 均匀</strong> (<code>m1_wood_jetty_B_writable_l8.png</code>)</td>
            <td><strong>${co.m1_wood_B_l8_bytes.toLocaleString()} B</strong> (或 <strong>0 B</strong> 复用 <code>receiver_deck.png</code>)</td>
            <td>省略全部 <strong>R/G/B 通道</strong>（3 常量标量读同一时钟；较 C 档省 <code>${co.m1_wood_B_bytes_saved_vs_C.toLocaleString()} B / -96.3%</code>）；亦允许 <code>A</code> 关闭省 100%</td>
          </tr>
          <tr>
            <td><strong>M1 推荐总新增掩码</strong></td>
            <td>石岸 <code>C_noG</code> + 木板 <code>B</code></td>
            <td><strong>${co.m1_total_recommended_bytes.toLocaleString()} B</strong> (52.7 KiB)</td>
            <td>较全 C+C RGBA (<code>${co.m1_total_full_CC_rgba_bytes.toLocaleString()} B</code>) 省 <code>${co.m1_total_bytes_saved_vs_full_CC.toLocaleString()} B (-25.5%)</code>；重合 3D 湿润相关 <code>r=${reg.stone_quay.pearson_r_W_E0_vs_M1_C}</code></td>
          </tr>
        </tbody>
      </table>
      <p style="margin-top:8px;font-size:12px;color:var(--accent);">
        6 桶保护实测（f111/130/136/161 双镜）：桥石=0 px · 水域=0 px · 非目标地表与远岸棚架=0 px · 全不透明动层=0 px · 静止地面跨帧漂移=0 LSB (E0 ${prot6["6_static_ground_temporal_drift_across_key4"].Cam_E0_Work_static_ground_px.toLocaleString()} px / M1 ${prot6["6_static_ground_temporal_drift_across_key4"].Cam_M1_Lookback_static_ground_px.toLocaleString()} px) · S0/S1/S4 复原=0 LSB。
      </p>
    `;
  }

  function updateBlindView() {
    if (!assets.blindKey) return;
    const item = assets.blindKey.items[state.blindIdx];
    const img = document.getElementById("blindImg");
    img.src = item.file;
    img.classList.toggle("native-1to1", state.blindScale === "native");
    document.querySelectorAll("[data-blind]").forEach((b) =>
      b.classList.toggle("active", Number(b.dataset.blind) === state.blindIdx)
    );
    document.querySelectorAll("[data-bscale]").forEach((b) =>
      b.classList.toggle("active", b.dataset.bscale === state.blindScale)
    );
  }

  function stopSweep() {
    state.sweeping = false;
    if (state.sweepRaf) cancelAnimationFrame(state.sweepRaf);
    document.getElementById("btnSweepClock").textContent = "暂停动作快进 S2→S4";
    document.getElementById("btnSweepClock").classList.remove("active");
  }

  function bindEvents() {
    // Tabs
    document.querySelectorAll("#mainTabs .tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        stopSweep();
        state.tab = btn.dataset.tab;
        document.querySelectorAll("#mainTabs .tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll(".view-section").forEach((s) => s.classList.toggle("active", s.id === "tab-" + state.tab));
      });
    });

    // Camera view
    document.querySelectorAll("[data-cam]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.camView = btn.dataset.cam;
        document.querySelectorAll("[data-cam]").forEach((b) => b.classList.toggle("active", b === btn));
        renderLive();
      });
    });

    // Action frames
    document.querySelectorAll("[data-frame]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.frame = Number(btn.dataset.frame);
        document.querySelectorAll("[data-frame]").forEach((b) => b.classList.toggle("active", b === btn));
        renderLive();
      });
    });

    // Scale
    document.querySelectorAll("[data-scale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.scale = btn.dataset.scale;
        document.querySelectorAll("[data-scale]").forEach((b) => b.classList.toggle("active", b === btn));
        renderLive();
      });
    });

    // Weather presets
    document.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        stopSweep();
        const pid = btn.dataset.preset;
        const p = assets.presets.presets.find((x) => x.id === pid);
        if (!p) return;
        state.presetId = pid;
        state.enabled = p.enabled;
        state.rainWetness = p.rain_wetness;
        state.dryTimeMin = p.dry_time_min;
        document.getElementById("drySlider").value = String(p.dry_time_min);
        document.getElementById("dryValLabel").textContent = `${p.dry_time_min} min`;
        document.querySelectorAll("[data-preset]").forEach((b) => b.classList.toggle("active", b === btn));
        renderLive();
      });
    });

    // Slider
    document.getElementById("drySlider").addEventListener("input", (e) => {
      stopSweep();
      state.enabled = true;
      state.rainWetness = 1.0;
      state.dryTimeMin = Number(e.target.value);
      document.getElementById("dryValLabel").textContent = `${state.dryTimeMin} min`;
      document.querySelectorAll("[data-preset]").forEach((b) => b.classList.remove("active"));
      renderLive();
    });

    // M1 tier select
    document.getElementById("m1TierSelect").addEventListener("change", (e) => {
      state.m1Tier = e.target.value;
      renderLive();
    });

    // Sweep S2 -> S4 on paused current action frame
    document.getElementById("btnSweepClock").addEventListener("click", () => {
      if (state.sweeping) {
        stopSweep();
        return;
      }
      state.sweeping = true;
      state.enabled = true;
      state.rainWetness = 1.0;
      state.dryTimeMin = 0;
      const btn = document.getElementById("btnSweepClock");
      btn.textContent = "停止快进";
      btn.classList.add("active");
      let lastTs = performance.now();
      const step = (now) => {
        if (!state.sweeping) return;
        const dt = (now - lastTs) / 1000.0;
        if (dt >= 0.08) {
          lastTs = now;
          state.dryTimeMin = Math.min(90, state.dryTimeMin + 2.0);
          document.getElementById("drySlider").value = String(Math.round(state.dryTimeMin));
          document.getElementById("dryValLabel").textContent = `${Math.round(state.dryTimeMin)} min`;
          renderLive();
          if (state.dryTimeMin >= 90) {
            stopSweep();
            return;
          }
        }
        state.sweepRaf = requestAnimationFrame(step);
      };
      state.sweepRaf = requestAnimationFrame(step);
    });

    // Blind switch
    document.querySelectorAll("[data-blind]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.blindIdx = Number(btn.dataset.blind);
        updateBlindView();
      });
    });
    document.querySelectorAll("[data-bscale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.blindScale = btn.dataset.bscale;
        updateBlindView();
      });
    });
    document.getElementById("btnRevealBlind").addEventListener("click", () => {
      document.getElementById("blindAnswerBox").classList.toggle("hidden");
    });

    // Keyboard shortcuts 1/2/3 in blind tab
    window.addEventListener("keydown", (e) => {
      if (state.tab === "blind_m1" && ["1", "2", "3"].includes(e.key)) {
        state.blindIdx = Number(e.key) - 1;
        updateBlindView();
      }
    });
  }

  async function init() {
    try {
      const [worldState, s3Metrics, m3Audit, presets, blindKey, e0St, e0Wd, m1StNoG, m1StFull, m1StFault, m1WdC, m1WdL8] =
        await Promise.all([
          loadJson("data/w3_shared_world_state.json"),
          loadJson("data/w3_s3_eval_metrics.json"),
          loadJson("data/w3_m3_integration_audit.json"),
          loadJson("data/presets_w3.json"),
          loadJson("data/blind_m1_answer_key.json"),
          loadImageData("layers/e0_ref/e0_stone_quay_D_mask_rgba.png"),
          loadImageData("layers/e0_ref/e0_wood_jetty_D_mask_rgba.png"),
          loadImageData("layers/m1_stone_quay_C_noG_mask_rgba.png"),
          loadImageData("layers/m1_stone_quay_C_mask_rgba.png"),
          loadImageData("layers/fault_m1_misaligned_seam_stone_rgba.png"),
          loadImageData("layers/m1_wood_jetty_C_mask_rgba.png"),
          loadImageData("layers/m1_wood_jetty_B_writable_l8.png"),
        ]);

      assets.worldState = worldState;
      assets.s3Metrics = s3Metrics;
      assets.m3Audit = m3Audit;
      assets.presets = presets;
      assets.blindKey = blindKey;
      assets.e0StoneD = e0St;
      assets.e0WoodD = e0Wd;
      assets.m1StoneCNoG = m1StNoG;
      assets.m1StoneCFull = m1StFull;
      assets.m1StoneFault = m1StFault;
      assets.m1WoodC = m1WdC;

      // Convert L8 wood writable grayscale (R channel) into alpha channel ImageData
      const wL8Alpha = new ImageData(m1WdL8.width, m1WdL8.height);
      for (let i = 0; i < m1WdL8.data.length; i += 4) {
        wL8Alpha.data[i + 3] = m1WdL8.data[i];
      }
      assets.m1WoodBL8Alpha = wL8Alpha;

      // Populate blind answer box
      const rows = blindKey.items
        .map((it, idx) => `<li><strong>样本 0${idx + 1}</strong> (<code>${it.file}</code>) → <strong>${it.version} 档</strong>：${it.description}</li>`)
        .join("");
      document.getElementById("blindAnswerBox").innerHTML =
        `<strong>回望远景 S3 (28 min) 盲切答案键：</strong><ul style="margin:6px 0 0;padding-left:20px;">${rows}</ul>`;

      buildByteBillTable();
      bindEvents();
      updateBlindView();
      await renderLive();
      window.__W3_READY__ = true;
    } catch (err) {
      document.getElementById("liveTelemetry").innerHTML =
        `<span class="badge-warn">初始化失败: ${String(err)}（请通过本地 HTTP 服务打开本目录，例如 python3 -m http.server）</span>`;
      console.error(err);
    }
  }

  init();
})();
