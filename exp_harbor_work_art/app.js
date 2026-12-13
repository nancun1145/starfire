(() => {
  "use strict";

  const W = 1344;
  const H = 756;

  const CHANNELS = [
    { id: "depth_vis", label: "深度可视化 (m)", src: "static_passes/depth_vis_static.png" },
    { id: "normal_cam", label: "相机法线 (0-AA)", src: "static_passes/normal_cam.png" },
    { id: "id_vis", label: "纯静态 ID (无船)", src: "static_passes/id_vis.png" },
    { id: "water", label: "水面掩码 (ID=2)", src: "static_passes/water.png" },
    { id: "deck", label: "板面接收区 (ID=3)", src: "static_passes/receiver_deck.png" },
    { id: "fg_occ", label: "近桩/侧板遮挡", src: "static_passes/occlusion/fg_static_occluder_mask.png" },
    { id: "shadow", label: "纯静态投影掩码", src: "static_passes/occlusion/static_shadow_mask.png" },
    { id: "whitebox", label: "纯静态白模参考", src: "static_passes/static_whitebox_clean.png" },
  ];

  const E1_MOMENTS = [
    { id: "empty", label: "空底图 (全关)", src: "plate.png" },
    { id: "f000", label: "0.00s (f=0)", src: "preflight/e1_7moments_final/e1_overlay_f000.png" },
    { id: "f091", label: "3.80s (f=91)", src: "preflight/e1_7moments_final/e1_overlay_f091.png" },
    { id: "f120", label: "5.00s (f=120)", src: "preflight/e1_7moments_final/e1_overlay_f120.png" },
    { id: "f126", label: "5.25s (f=126)", src: "preflight/e1_7moments_final/e1_overlay_f126.png" },
    { id: "f136", label: "5.67s (f=136)", src: "preflight/e1_7moments_final/e1_overlay_f136.png" },
    { id: "f156", label: "6.50s (f=156)", src: "preflight/e1_7moments_final/e1_overlay_f156.png" },
    { id: "f204", label: "8.50s (f=204)", src: "preflight/e1_7moments_final/e1_overlay_f204.png" },
  ];

  const state = {
    mode: "pure",
    channelId: "depth_vis",
    channelAlpha: 0.75,
    momentId: "f136",
    showWireframe: false,
    showLoupe: false,
    mouseX: 672,
    mouseY: 378,
    images: {},
    landmarksDoc: null,
    alignDoc: null,
    lightDoc: null,
    ready: false,
    frameTimesMs: [],
    lastRafTs: null,
    webglProbe: null,
  };

  const canvas = document.getElementById("mainCanvas");
  const ctx = canvas.getContext("2d");
  const loupeCanvas = document.getElementById("loupeCanvas");
  const loupeCtx = loupeCanvas.getContext("2d");
  const videoWrap = document.getElementById("videoWrap");
  const previewVideo = document.getElementById("previewVideo");
  const dynamicControls = document.getElementById("dynamicControls");
  const metricsBox = document.getElementById("metricsBox");
  const lightBox = document.getElementById("lightBox");
  const statusLeft = document.getElementById("statusLeft");
  const statusRight = document.getElementById("statusRight");
  const chkWire = document.getElementById("chkWire");
  const chkLoupe = document.getElementById("chkLoupe");

  function probeWebGLRenderer() {
    try {
      const c = document.createElement("canvas");
      const gl = c.getContext("webgl") || c.getContext("experimental-webgl");
      if (!gl) return { available: false, renderer: "none", vendor: "none" };
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      return {
        available: true,
        renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
        vendor: ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR),
      };
    } catch (e) {
      return { available: false, renderer: String(e), vendor: "error" };
    }
  }
  state.webglProbe = probeWebGLRenderer();

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      if (state.images[src]) return resolve(state.images[src]);
      const im = new Image();
      im.onload = () => {
        state.images[src] = im;
        resolve(im);
      };
      im.onerror = (err) => reject(new Error("Failed to load image: " + src));
      im.src = src;
    });
  }

  function drawWireframeOverlay() {
    if (!state.landmarksDoc || !state.alignDoc) return;
    const pts = {};
    for (const p of state.landmarksDoc.points) pts[p.id] = p.proxy_px;
    const corr = state.landmarksDoc.operational_corridors;

    ctx.save();
    // Ship approach corridor (cyan dashed)
    const [sx0, sy0, sx1, sy1] = corr.ship_approach_corridor_water_bbox_px;
    ctx.strokeStyle = "#37dcf5";
    ctx.lineWidth = 2;
    ctx.setLineDash([8, 5]);
    ctx.strokeRect(sx0, sy0, sx1 - sx0, sy1 - sy0);
    ctx.setLineDash([]);

    // Shoreline (blue)
    const sh = corr.shoreline_water_edge_px;
    ctx.strokeStyle = "#4fb4ff";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(sh[0][0], sh[0][1]);
    ctx.lineTo(sh[sh.length - 1][0], sh[sh.length - 1][1]);
    ctx.stroke();

    // Walk path (green) & crate sightline (magenta)
    ctx.strokeStyle = "#48f090";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(corr.walk_start_px[0], corr.walk_start_px[1]);
    ctx.lineTo(corr.walk_stop_px[0], corr.walk_stop_px[1]);
    ctx.stroke();

    ctx.strokeStyle = "#ff5fe0";
    ctx.beginPath();
    ctx.moveTo(corr.walk_stop_px[0], corr.walk_stop_px[1]);
    ctx.lineTo(corr.t7_crate_landing_target_px[0], corr.t7_crate_landing_target_px[1]);
    ctx.stroke();

    // Jetty deck polygon (gold) + berth edge (red)
    const deckIds = ["DK_NW_berth_near", "DK_NE_berth_far", "DK_SE_shore_far", "DK_SW_shore_near"];
    ctx.strokeStyle = "#ffd54f";
    ctx.lineWidth = 2;
    ctx.beginPath();
    deckIds.forEach((id, i) => {
      const [x, y] = pts[id];
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
    ctx.stroke();

    ctx.strokeStyle = "#ff5544";
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(pts.DK_NW_berth_near[0], pts.DK_NW_berth_near[1]);
    ctx.lineTo(pts.DK_NE_berth_far[0], pts.DK_NE_berth_far[1]);
    ctx.stroke();

    // Piles
    ctx.strokeStyle = "#ffc247";
    ctx.lineWidth = 2;
    for (const p of ["P0_near", "P1_near", "P2_near"]) {
      ctx.beginPath();
      ctx.moveTo(pts[p + "_top"][0], pts[p + "_top"][1]);
      ctx.lineTo(pts[p + "_water"][0], pts[p + "_water"][1]);
      ctx.stroke();
    }
    for (const p of ["P3_far", "P4_far", "P5_far"]) {
      ctx.beginPath();
      ctx.moveTo(pts[p + "_top"][0], pts[p + "_top"][1]);
      ctx.lineTo(pts[p + "_deck"][0], pts[p + "_deck"][1]);
      ctx.stroke();
    }

    // 22 landmarks: cyan ring = 3D proxy, green dot = blind pick
    for (const r of state.alignDoc.current_plate_evaluation.landmarks) {
      const [px, py] = r.proxy_px;
      const [bx, by] = r.blind_pick_px;
      ctx.strokeStyle = "#3cebff";
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.arc(px, py, 4.5, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = "#50ff82";
      ctx.beginPath();
      ctx.arc(bx, by, 2.5, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  function renderFrame() {
    if (state.mode === "video") return;
    ctx.clearRect(0, 0, W, H);
    const plateIm = state.images["plate.png"];
    if (!plateIm) return;

    if (state.mode === "pure") {
      ctx.drawImage(plateIm, 0, 0, W, H);
      if (state.showWireframe) drawWireframeOverlay();
    } else if (state.mode === "wireframe") {
      ctx.drawImage(plateIm, 0, 0, W, H);
      drawWireframeOverlay();
    } else if (state.mode === "channels") {
      ctx.drawImage(plateIm, 0, 0, W, H);
      const ch = CHANNELS.find((c) => c.id === state.channelId) || CHANNELS[0];
      const chIm = state.images[ch.src];
      if (chIm) {
        ctx.save();
        ctx.globalAlpha = state.channelAlpha;
        ctx.drawImage(chIm, 0, 0, W, H);
        ctx.restore();
      }
      if (state.showWireframe) drawWireframeOverlay();
    } else if (state.mode === "e1_7moments") {
      const m = E1_MOMENTS.find((x) => x.id === state.momentId) || E1_MOMENTS[0];
      const mIm = state.images[m.src] || plateIm;
      ctx.drawImage(mIm, 0, 0, W, H);
      if (state.showWireframe) drawWireframeOverlay();
    } else if (state.mode === "faults") {
      const fIm = state.images["shots/fault_injection_3cases_proof.png"];
      if (fIm) {
        // Fit board cleanly inside 1344x756
        const scale = Math.min(W / fIm.width, H / fIm.height);
        const dw = fIm.width * scale;
        const dh = fIm.height * scale;
        ctx.fillStyle = "#0e1210";
        ctx.fillRect(0, 0, W, H);
        ctx.drawImage(fIm, (W - dw) * 0.5, (H - dh) * 0.5, dw, dh);
      }
    }

    // 3x pixel loupe if enabled
    if (state.showLoupe && state.mode !== "video") {
      loupeCanvas.style.display = "block";
      loupeCtx.imageSmoothingEnabled = false;
      loupeCtx.clearRect(0, 0, 192, 192);
      const sz = 64; // 64px -> 192px (3x)
      const sx = Math.max(0, Math.min(W - sz, Math.round(state.mouseX - sz / 2)));
      const sy = Math.max(0, Math.min(H - sz, Math.round(state.mouseY - sz / 2)));
      loupeCtx.drawImage(canvas, sx, sy, sz, sz, 0, 0, 192, 192);
      loupeCtx.strokeStyle = "rgba(232,195,122,0.85)";
      loupeCtx.lineWidth = 1;
      loupeCtx.beginPath();
      loupeCtx.moveTo(96, 0); loupeCtx.lineTo(96, 192);
      loupeCtx.moveTo(0, 96); loupeCtx.lineTo(192, 96);
      loupeCtx.stroke();
    } else {
      loupeCanvas.style.display = "none";
    }
  }

  function buildControlsUI() {
    dynamicControls.innerHTML = "";
    if (state.mode === "pure") {
      dynamicControls.innerHTML = `<div class="muted" style="line-height:1.6;">当前展示原生 <b>1344×756</b> 纯空油画底图 <code>plate.png</code>（无工人、无船、无货箱、无旧影、无辅助线）。<br/>按 <b>F</b> 键进入无 UI 全屏阅览。</div>`;
    } else if (state.mode === "wireframe") {
      dynamicControls.innerHTML = `<div class="muted" style="line-height:1.6;">青圈 = 事前锁定 3D 白模投影点<br/>绿点 = 无参考线成图独立盲点<br/>黄线 = 栈桥板面 / 红线 = 泊位外沿<br/>绿线 = 工人走线 / 粉线 = 落箱视线</div>`;
    } else if (state.mode === "channels") {
      const grid = document.createElement("div");
      grid.className = "btn-grid";
      for (const ch of CHANNELS) {
        const b = document.createElement("button");
        b.className = "ctl-btn" + (state.channelId === ch.id ? " active" : "");
        b.textContent = ch.label;
        b.onclick = () => { state.channelId = ch.id; buildControlsUI(); };
        grid.appendChild(b);
      }
      dynamicControls.appendChild(grid);
      const wrap = document.createElement("div");
      wrap.style.marginTop = "10px";
      wrap.innerHTML = `<div class="row"><span>叠加不透明度</span><b id="alphaVal">${Math.round(state.channelAlpha * 100)}%</b></div>`;
      const sl = document.createElement("input");
      sl.type = "range"; sl.min = "0"; sl.max = "100"; sl.value = String(Math.round(state.channelAlpha * 100));
      sl.oninput = () => {
        state.channelAlpha = Number(sl.value) / 100;
        document.getElementById("alphaVal").textContent = sl.value + "%";
      };
      wrap.appendChild(sl);
      dynamicControls.appendChild(wrap);
    } else if (state.mode === "e1_7moments") {
      const grid = document.createElement("div");
      grid.className = "btn-grid";
      for (const m of E1_MOMENTS) {
        const b = document.createElement("button");
        b.className = "ctl-btn" + (state.momentId === m.id ? " active" : "");
        b.textContent = m.label;
        b.onclick = () => { state.momentId = m.id; buildControlsUI(); };
        grid.appendChild(b);
      }
      dynamicControls.appendChild(grid);
    } else if (state.mode === "faults") {
      dynamicControls.innerHTML = `<div class="muted" style="line-height:1.6;">左图展示同一检测器直接读取当前产物后的 <b>PASS</b> 基准与三类强制反例：<br/>1) 横移 +48 px → 精确检出 [48,0]<br/>2) 换入远景地点图 → 拒收<br/>3) 保留旧船 ID 8/9 → 检出 33,476 px</div>`;
    } else if (state.mode === "video") {
      dynamicControls.innerHTML = `<div class="muted" style="line-height:1.6;">10 秒 / 24 fps H.264 关键帧合图预演：纯空底图 → 7 个 E1 关键时刻 → 纯空底图。请以 1.0× 原速检验。</div>`;
    }
  }

  function setMode(m) {
    state.mode = m;
    document.querySelectorAll("#modeTabs .tab-btn[data-mode]").forEach((b) => {
      b.classList.toggle("active", b.dataset.mode === m);
    });
    if (m === "video") {
      canvas.style.display = "none";
      loupeCanvas.style.display = "none";
      videoWrap.style.display = "flex";
      if (previewVideo.readyState === 0) {
        previewVideo.preload = "auto";
        previewVideo.load();
      }
    } else {
      previewVideo.pause();
      videoWrap.style.display = "none";
      canvas.style.display = "block";
    }
    statusLeft.textContent = `模式: ${m} · Cam_E0_Work 35mm (1344×756)`;
    buildControlsUI();
    renderFrame();
  }

  function renderMetricsSidebar() {
    if (state.alignDoc) {
      const cp = state.alignDoc.current_plate_evaluation;
      const cc = state.alignDoc.current_static_channels_evaluation;
      const fi = state.alignDoc.fault_injections;
      metricsBox.innerHTML = `
        <div class="row"><span>技术对齐总判</span><span class="${state.alignDoc.overall_technical_alignment_verdict === "PASS" ? "ok" : "bad"}">${state.alignDoc.overall_technical_alignment_verdict}</span></div>
        <div class="row"><span>全局栈桥位移</span><b>(${cp.global_jetty_ncc_shift_px[0]}, ${cp.global_jetty_ncc_shift_px[1]}) px</b></div>
        <div class="row"><span>20关键点盲点中位/最大</span><b>${cp.critical_20_blind_median_px} / ${cp.critical_20_blind_max_px} px</b></div>
        <div class="row"><span>标注不确定性</span><span>±${cp.blind_pick_annotation_uncertainty_px} px</span></div>
        <div class="row"><span>水域语义 IoU</span><b>${cp.water_mask_iou}</b></div>
        <div class="row"><span>静态通道船/凳 ID8/9</span><span class="ok">${cc.id8_ship_pixels} / ${cc.id9_bench_pixels} px</span></div>
        <div class="row"><span>反例1 (+48px)</span><span class="ok">${fi.fault_1_shift_48px.verdict} (${fi.fault_1_shift_48px.global_jetty_ncc_shift_px[0]}px)</span></div>
        <div class="row"><span>反例2 (远景图)</span><span class="ok">${fi.fault_2_swap_location_l3.verdict}</span></div>
        <div class="row"><span>反例3 (旧船ID)</span><span class="ok">${fi.fault_3_keep_static_ship_id.verdict}</span></div>
      `;
    }
    if (state.lightDoc) {
      const s = state.lightDoc.sun_to_light_world_unit;
      const rf = state.lightDoc.shadow_refit_verification;
      lightBox.innerHTML = `
        <div class="row"><span>指向太阳向量</span><b>[${s.map((v) => v.toFixed(3)).join(", ")}]</b></div>
        <div class="row"><span>方位/仰角</span><b>${state.lightDoc.sun_azimuth_world_deg}° / ${state.lightDoc.sun_elevation_deg}°</b></div>
        <div class="row"><span>Pile0/Pile2 复核误差</span><b>${rf.pile0_angular_error_deg}° / ${rf.pile2_angular_error_deg}°</b></div>
        <div class="row"><span>纯静态投影像素</span><b>${state.lightDoc.fixed_static_shadow_coverage.static_cast_shadow_pixels.toLocaleString()} px</b></div>
      `;
    }
  }

  function rafLoop(ts) {
    if (state.lastRafTs !== null) {
      const dt = ts - state.lastRafTs;
      if (dt > 0 && dt < 1000) {
        state.frameTimesMs.push(dt);
        if (state.frameTimesMs.length > 600) state.frameTimesMs.shift();
      }
    }
    state.lastRafTs = ts;
    renderFrame();
    requestAnimationFrame(rafLoop);
  }

  // Event bindings
  document.querySelectorAll("#modeTabs .tab-btn[data-mode]").forEach((b) => {
    b.addEventListener("click", () => setMode(b.dataset.mode));
  });
  document.getElementById("btnFullscreen").addEventListener("click", () => {
    document.body.classList.toggle("fullscreen-clean");
  });
  chkWire.addEventListener("change", () => { state.showWireframe = chkWire.checked; });
  chkLoupe.addEventListener("change", () => { state.showLoupe = chkLoupe.checked; });
  canvas.addEventListener("mousemove", (e) => {
    const r = canvas.getBoundingClientRect();
    state.mouseX = ((e.clientX - r.left) / r.width) * W;
    state.mouseY = ((e.clientY - r.top) / r.height) * H;
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "f" || e.key === "F") document.body.classList.toggle("fullscreen-clean");
    const map = { "1": "pure", "2": "wireframe", "3": "channels", "4": "e1_7moments", "5": "faults", "6": "video" };
    if (map[e.key]) setMode(map[e.key]);
  });

  // Expose deterministic QA interface for Playwright
  window.__HARBOR_QA__ = {
    isReady: () => state.ready,
    setMode,
    setChannel: (id, alpha = 0.8) => { state.channelId = id; state.channelAlpha = alpha; buildControlsUI(); renderFrame(); },
    setMoment: (id) => { state.momentId = id; buildControlsUI(); renderFrame(); },
    setFullscreenClean: (flag) => { document.body.classList.toggle("fullscreen-clean", !!flag); },
    setWireframe: (flag) => { state.showWireframe = !!flag; chkWire.checked = !!flag; renderFrame(); },
    resetFrameSamples: () => { state.frameTimesMs = []; state.lastRafTs = null; },
    getTelemetry: () => {
      const sorted = [...state.frameTimesMs].sort((a, b) => a - b);
      const pct = (p) => sorted.length ? sorted[Math.min(sorted.length - 1, Math.floor((sorted.length - 1) * p))] : null;
      const rect = canvas.getBoundingClientRect();
      return {
        ready: state.ready,
        mode: state.mode,
        canvasBackingSize: [canvas.width, canvas.height],
        canvasCssSize: [Math.round(rect.width), Math.round(rect.height)],
        viewportSize: [window.innerWidth, window.innerHeight],
        dpr: window.devicePixelRatio,
        renderingBackend: "HTMLCanvasElement 2D",
        webglProbe: state.webglProbe,
        sampleCount: sorted.length,
        p50_ms: pct(0.50) ? Number(pct(0.50).toFixed(3)) : null,
        p95_ms: pct(0.95) ? Number(pct(0.95).toFixed(3)) : null,
        p99_ms: pct(0.99) ? Number(pct(0.99).toFixed(3)) : null,
        max_ms: sorted.length ? Number(sorted[sorted.length - 1].toFixed(3)) : null,
      };
    },
  };

  async function init() {
    const allSrcs = [
      "plate.png",
      "shots/fault_injection_3cases_proof.png",
      ...CHANNELS.map((c) => c.src),
      ...E1_MOMENTS.map((m) => m.src),
    ];
    const uniqSrcs = [...new Set(allSrcs)];
    const [lmDoc, alDoc, ltDoc] = await Promise.all([
      fetch("data/landmarks.json").then((r) => r.json()),
      fetch("data/alignment_and_faults_report.json").then((r) => r.json()),
      fetch("data/light.json").then((r) => r.json()),
      ...uniqSrcs.map((s) => loadImage(s)),
    ]);
    state.landmarksDoc = lmDoc;
    state.alignDoc = alDoc;
    state.lightDoc = ltDoc;
    state.ready = true;
    statusRight.textContent = `Canvas 1344×756 · 2D · WebGL Probe: ${state.webglProbe.renderer}`;
    renderMetricsSidebar();
    buildControlsUI();
    renderFrame();
    requestAnimationFrame(rafLoop);
  }

  init().catch((err) => {
    console.error(err);
    statusLeft.textContent = "加载错误: " + err.message;
  });
})();
