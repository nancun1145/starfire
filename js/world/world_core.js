// Starfire · 4-Layer PixiJS World Architecture — Core WebGL2 / Legacy Canvas Engine
// Exposes:
//   window.STARFIRE_WORLD_CORE   (shared core engine, camera, asset loader, TerrainBaker, FogMask, FX, transitions)
//   window.STARFIRE_WORLD_LAYERS (global layer registry populated by layer0..layer4 modules)
(function () {
  'use strict';

  const VIEW_W = 640;
  const VIEW_H = 360;
  const DRAG_THRESHOLD_PX = 5;

  window.STARFIRE_WORLD_LAYERS = window.STARFIRE_WORLD_LAYERS || {};

  function clamp(v, min, max) {
    return v < min ? min : (v > max ? max : v);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function easeOutCubic(t) {
    const u = 1 - clamp(t, 0, 1);
    return 1 - u * u * u;
  }

  function easeInOutCubic(t) {
    const x = clamp(t, 0, 1);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  }

  function smoothstep(edge0, edge1, x) {
    if (edge1 === edge0) return x < edge0 ? 0 : 1;
    const t = clamp((x - edge0) / (edge1 - edge0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  function configurePixiCrispDefaults() {
    const PIXI = window.PIXI;
    if (!PIXI) return;
    if (PIXI.BaseTexture && PIXI.BaseTexture.defaultOptions) {
      PIXI.BaseTexture.defaultOptions.scaleMode = PIXI.SCALE_MODES.LINEAR;
      if (PIXI.MIPMAP_MODES) {
        PIXI.BaseTexture.defaultOptions.mipmap = PIXI.MIPMAP_MODES.POW2;
      }
    }
    if (PIXI.settings) {
      if (PIXI.SCALE_MODES && 'SCALE_MODE' in PIXI.settings) {
        PIXI.settings.SCALE_MODE = PIXI.SCALE_MODES.LINEAR;
      }
      PIXI.settings.ROUND_PIXELS = false;
    }
  }

  function computeHdResolution(hostEl, logicalW) {
    const lw = (typeof logicalW === 'number' && isFinite(logicalW) && logicalW > 0) ? logicalW : VIEW_W;
    let cssW = 0;
    if (hostEl && typeof hostEl.getBoundingClientRect === 'function') {
      try {
        cssW = hostEl.getBoundingClientRect().width || 0;
      } catch (_) {
        cssW = 0;
      }
    }
    if (!(cssW > 64)) {
      cssW = (hostEl && hostEl.clientWidth > 64) ? hostEl.clientWidth : 1076;
    }
    const dpr = Math.min(2, Math.max(1, (typeof window !== 'undefined' && window.devicePixelRatio) || 1));
    const raw = clamp((cssW / lw) * dpr, 1.5, 3.5);
    return Math.min(3.5, Math.ceil(raw * 100) / 100);
  }

  // Apply smooth HD antialiased WebGL2 defaults as soon as this script loads.
  configurePixiCrispDefaults();

  function parseColorHex(color, fallback) {
    if (typeof color === 'number' && isFinite(color)) return color;
    if (typeof color === 'string') {
      const s = color.trim();
      if (s.startsWith('#')) {
        const hex = s.slice(1);
        if (hex.length === 3) {
          const r = parseInt(hex[0] + hex[0], 16);
          const g = parseInt(hex[1] + hex[1], 16);
          const b = parseInt(hex[2] + hex[2], 16);
          if (!isNaN(r) && !isNaN(g) && !isNaN(b)) return (r << 16) | (g << 8) | b;
        } else if (hex.length === 6) {
          const n = parseInt(hex, 16);
          if (!isNaN(n)) return n;
        }
      }
    }
    return fallback !== undefined ? fallback : 0xffdf7a;
  }

  function resolveDirPrefix(url) {
    const idx = url.lastIndexOf('/');
    return idx >= 0 ? url.slice(0, idx + 1) : './';
  }

  // =========================================================================
  // Core Factory: createCore(hostEl, opts)
  // =========================================================================
  function createCore(hostEl, opts) {
    const PIXI = window.PIXI;
    if (!PIXI) {
      throw new Error('[STARFIRE_WORLD_CORE] PIXI is not loaded. Include js/vendor/pixi-legacy.min.js first.');
    }

    configurePixiCrispDefaults();

    const o = opts || {};
    const viewW = typeof o.width === 'number' && o.width > 0 ? o.width : VIEW_W;
    const viewH = typeof o.height === 'number' && o.height > 0 ? o.height : VIEW_H;
    const bgColor = o.backgroundColor !== undefined ? o.backgroundColor : 0x172636;
    const canvasId = o.canvasId || 'pixelStageCanvas';

    let host = typeof hostEl === 'string' ? document.querySelector(hostEl) : hostEl;
    if (!host) {
      host = document.getElementById('bioStage') || document.body;
    }
    // If caller passed a <canvas> directly, mount cleanly into its parent container.
    let existingCanvas = null;
    if (host && host.tagName && host.tagName.toUpperCase() === 'CANVAS') {
      existingCanvas = host;
      host = host.parentElement || document.body;
    } else if (host) {
      existingCanvas = host.querySelector('#' + canvasId) || host.querySelector('canvas');
    }

    const initialRes = (typeof o.resolution === 'number' && isFinite(o.resolution) && o.resolution > 0)
      ? o.resolution
      : computeHdResolution(host, viewW);
    const appConfig = {
      width: viewW,
      height: viewH,
      backgroundColor: bgColor,
      antialias: o.antialias !== undefined ? !!o.antialias : true,
      resolution: initialRes,
      autoDensity: false,
      preserveDrawingBuffer: true,
      powerPreference: 'high-performance',
      autoStart: o.autoStart !== false
    };
    if (o.forceCanvas) {
      appConfig.forceCanvas = true;
    }

    let app = null;
    try {
      app = new PIXI.Application(appConfig);
    } catch (webglErr) {
      if (typeof console !== 'undefined' && console.warn) {
        console.warn('[STARFIRE_WORLD_CORE] WebGL init failed, falling back to Canvas renderer:', webglErr);
      }
      app = new PIXI.Application(Object.assign({}, appConfig, { forceCanvas: true }));
    }

    const view = app.view;
    view.id = canvasId;
    view.className = 'w-full h-full block civ-hd-canvas';
    view.style.width = '100%';
    view.style.height = '100%';
    view.style.display = 'block';
    view.style.imageRendering = 'auto';
    view.style.touchAction = 'none';
    view.style.userSelect = 'none';

    let replacedOldCanvas = null;
    if (existingCanvas && existingCanvas.parentNode) {
      if (o.keepOldCanvas) {
        existingCanvas.dataset.replacedByPixi = '1';
        existingCanvas.removeAttribute('id');
        existingCanvas.style.display = 'none';
        existingCanvas.parentNode.insertBefore(view, existingCanvas.nextSibling);
        replacedOldCanvas = existingCanvas;
      } else {
        existingCanvas.parentNode.replaceChild(view, existingCanvas);
        replacedOldCanvas = existingCanvas;
      }
    } else if (host) {
      host.insertBefore(view, host.firstChild || null);
    }

    // Locate or create independent HiDPI DOM label overlay mounted inside host above app.view
    let overlayRoot = host ? host.querySelector('#worldLabelOverlay') : null;
    let createdOverlayRoot = false;
    if (host) {
      try {
        const cs = window.getComputedStyle ? window.getComputedStyle(host) : null;
        if (cs && cs.position === 'static') {
          host.style.position = 'relative';
        }
      } catch (_) { /* ignore */ }

      if (!overlayRoot) {
        overlayRoot = document.createElement('div');
        overlayRoot.id = 'worldLabelOverlay';
        overlayRoot.className = 'sf-world-overlay';
        host.appendChild(overlayRoot);
        createdOverlayRoot = true;
      } else {
        if (!overlayRoot.classList.contains('sf-world-overlay')) {
          overlayRoot.classList.add('sf-world-overlay');
        }
        overlayRoot.textContent = '';
      }
    }

    const rendererType = app.renderer ? app.renderer.type : -1;
    const isWebGL = !!(PIXI.RENDERER_TYPE && rendererType === PIXI.RENDERER_TYPE.WEBGL);
    const isWebGL2 = !!(isWebGL && app.renderer && app.renderer.context && app.renderer.context.webGLVersion === 2);

    if (window.STARFIRE_WORLD_SHADERS) {
      if (typeof window.STARFIRE_WORLD_SHADERS.setRenderer === 'function') {
        window.STARFIRE_WORLD_SHADERS.setRenderer(app.renderer);
      }
      if (typeof window.STARFIRE_WORLD_SHADERS.syncFilterResolution === 'function' && app.renderer) {
        window.STARFIRE_WORLD_SHADERS.syncFilterResolution(app.renderer.resolution);
      }
    }

    // -----------------------------------------------------------------------
    // Scene Graph Hierarchy
    //   rootContainer
    //     ├── worldLayerContainer  (camera-transformed: x, y, scale)
    //     ├── fxContainer          (click bursts & particle sparks)
    //     └── screenHudContainer   (screen-space overlays & cloud transitions)
    //   DOM #worldLabelOverlay     (independent crisp HiDPI labels, zoom pill & hints)
    // -----------------------------------------------------------------------
    const rootContainer = new PIXI.Container();
    rootContainer.name = 'rootContainer';

    const worldLayerContainer = new PIXI.Container();
    worldLayerContainer.name = 'worldLayerContainer';

    const fxContainer = new PIXI.Container();
    fxContainer.name = 'fxContainer';

    const screenHudContainer = new PIXI.Container();
    screenHudContainer.name = 'screenHudContainer';
    screenHudContainer.sortableChildren = true;

    const transitionContainer = new PIXI.Container();
    transitionContainer.name = 'transitionOverlay';
    transitionContainer.zIndex = 9999;
    transitionContainer.visible = false;
    screenHudContainer.addChild(transitionContainer);

    rootContainer.addChild(worldLayerContainer);
    rootContainer.addChild(fxContainer);
    rootContainer.addChild(screenHudContainer);
    app.stage.addChild(rootContainer);

    // Forward zoom badge notifications to the crisp HiDPI DOM overlay (defined below)
    let overlay = null;
    function showZoomBadge(zoomVal) {
      if (overlay) overlay.showZoom(zoomVal);
    }
    function hideZoomBadge() {
      if (overlay) overlay.hideZoom();
    }

    // -----------------------------------------------------------------------
    // Smooth Inertial Pan & Zoom Camera (core.camera)
    // -----------------------------------------------------------------------
    const camera = {
      x: viewW * 0.5,
      y: viewH * 0.5,
      zoom: 1.0,
      targetX: viewW * 0.5,
      targetY: viewH * 0.5,
      targetZoom: 1.0,
      worldW: viewW,
      worldH: viewH,
      pannable: false,
      minZoom: 1.0,
      maxZoom: 1.0,
      defaultX: viewW * 0.5,
      defaultY: viewH * 0.5,
      defaultZoom: 1.0,
      vx: 0,
      vy: 0,
      isDragging: false
    };

    const pointerState = {
      sx: viewW * 0.5,
      sy: viewH * 0.5,
      wx: viewW * 0.5,
      wy: viewH * 0.5,
      inside: false,
      down: false,
      isDragging: false,
      fromLabel: false,
      pointerId: null,
      downSx: 0,
      downSy: 0,
      lastSx: 0,
      lastSy: 0,
      lastMoveTs: 0
    };

    function getHardBoundsForZoom(z) {
      const halfVisW = viewW / (2 * z);
      const halfVisH = viewH / (2 * z);
      let minX, maxX, minY, maxY;
      if (camera.worldW * z <= viewW + 0.5) {
        minX = maxX = camera.worldW * 0.5;
      } else {
        minX = halfVisW;
        maxX = camera.worldW - halfVisW;
      }
      if (camera.worldH * z <= viewH + 0.5) {
        minY = maxY = camera.worldH * 0.5;
      } else {
        minY = halfVisH;
        maxY = camera.worldH - halfVisH;
      }
      return { minX: minX, maxX: maxX, minY: minY, maxY: maxY };
    }

    function clampCameraTarget(allowElastic) {
      camera.targetZoom = clamp(camera.targetZoom, camera.minZoom, camera.maxZoom);
      const b = getHardBoundsForZoom(camera.targetZoom);
      if (allowElastic && camera.pannable) {
        const margin = 32 / Math.max(0.25, camera.targetZoom);
        camera.targetX = clamp(camera.targetX, b.minX - margin, b.maxX + margin);
        camera.targetY = clamp(camera.targetY, b.minY - margin, b.maxY + margin);
      } else {
        camera.targetX = clamp(camera.targetX, b.minX, b.maxX);
        camera.targetY = clamp(camera.targetY, b.minY, b.maxY);
      }
    }

    function clampCameraCurrentHard() {
      camera.zoom = clamp(camera.zoom, camera.minZoom, camera.maxZoom);
      const b = getHardBoundsForZoom(camera.zoom);
      camera.x = clamp(camera.x, b.minX, b.maxX);
      camera.y = clamp(camera.y, b.minY, b.maxY);
    }

    let transitionZoomMul = 1.0;

    function applyCameraTransform() {
      const effZoom = camera.zoom * transitionZoomMul;
      worldLayerContainer.scale.set(effZoom, effZoom);
      worldLayerContainer.x = viewW * 0.5 - camera.x * effZoom;
      worldLayerContainer.y = viewH * 0.5 - camera.y * effZoom;
    }

    camera.screenToWorld = function screenToWorld(sx, sy) {
      const z = camera.zoom || 1;
      return {
        x: (sx - viewW * 0.5) / z + camera.x,
        y: (sy - viewH * 0.5) / z + camera.y
      };
    };

    camera.worldToScreen = function worldToScreen(wx, wy) {
      const z = camera.zoom || 1;
      return {
        x: (wx - camera.x) * z + viewW * 0.5,
        y: (wy - camera.y) * z + viewH * 0.5
      };
    };

    camera.getVisibleBounds = function getVisibleBounds() {
      const tl = camera.screenToWorld(0, 0);
      const br = camera.screenToWorld(viewW, viewH);
      return {
        left: tl.x,
        top: tl.y,
        right: br.x,
        bottom: br.y,
        width: br.x - tl.x,
        height: br.y - tl.y
      };
    };

    camera.configure = function configure(cfg) {
      const c = cfg || {};
      camera.worldW = typeof c.worldW === 'number' && c.worldW > 0 ? c.worldW : viewW;
      camera.worldH = typeof c.worldH === 'number' && c.worldH > 0 ? c.worldH : viewH;
      camera.pannable = !!c.pannable;

      const fitZoom = Math.max(viewW / camera.worldW, viewH / camera.worldH);
      const defMin = camera.pannable ? Math.min(fitZoom, 0.5) : 1.0;
      const defMax = camera.pannable ? 1.85 : 1.0;
      camera.minZoom = typeof c.minZoom === 'number' ? c.minZoom : defMin;
      camera.maxZoom = typeof c.maxZoom === 'number' ? c.maxZoom : defMax;
      if (camera.maxZoom < camera.minZoom) camera.maxZoom = camera.minZoom;

      const startZoom = typeof c.startZoom === 'number'
        ? clamp(c.startZoom, camera.minZoom, camera.maxZoom)
        : clamp(camera.pannable ? fitZoom : 1.0, camera.minZoom, camera.maxZoom);
      const startX = typeof c.startX === 'number' ? c.startX : camera.worldW * 0.5;
      const startY = typeof c.startY === 'number' ? c.startY : camera.worldH * 0.5;

      camera.defaultX = startX;
      camera.defaultY = startY;
      camera.defaultZoom = startZoom;

      camera.vx = 0;
      camera.vy = 0;
      camera.isDragging = false;
      pointerState.isDragging = false;
      pointerState.down = false;
      pointerState.fromLabel = false;
      if (overlayRoot) overlayRoot.classList.remove('is-dragging');

      camera.targetZoom = startZoom;
      camera.targetX = startX;
      camera.targetY = startY;
      clampCameraTarget(false);

      camera.zoom = camera.targetZoom;
      camera.x = camera.targetX;
      camera.y = camera.targetY;
      hideZoomBadge();
      applyCameraTransform();

      view.style.cursor = camera.pannable ? 'grab' : 'default';
      return camera;
    };

    camera.focusOn = function focusOn(wx, wy, zoom, instant) {
      if (typeof zoom === 'number' && isFinite(zoom)) {
        camera.targetZoom = clamp(zoom, camera.minZoom, camera.maxZoom);
      }
      if (typeof wx === 'number' && isFinite(wx)) camera.targetX = wx;
      if (typeof wy === 'number' && isFinite(wy)) camera.targetY = wy;
      camera.vx = 0;
      camera.vy = 0;
      clampCameraTarget(false);
      if (instant) {
        camera.zoom = camera.targetZoom;
        camera.x = camera.targetX;
        camera.y = camera.targetY;
        applyCameraTransform();
      }
      return camera;
    };

    camera.zoomBy = function zoomBy(delta, anchorSx, anchorSy) {
      if (!camera.pannable && camera.minZoom === camera.maxZoom) return camera;
      const ax = typeof anchorSx === 'number' && isFinite(anchorSx) ? anchorSx : viewW * 0.5;
      const ay = typeof anchorSy === 'number' && isFinite(anchorSy) ? anchorSy : viewH * 0.5;
      const oldZoom = camera.targetZoom || 1;
      const newZoom = clamp(oldZoom + delta, camera.minZoom, camera.maxZoom);
      if (Math.abs(newZoom - oldZoom) < 1e-5) {
        if (camera.pannable) showZoomBadge(newZoom);
        return camera;
      }
      const anchorWx = (ax - viewW * 0.5) / oldZoom + camera.targetX;
      const anchorWy = (ay - viewH * 0.5) / oldZoom + camera.targetY;
      camera.targetZoom = newZoom;
      camera.targetX = anchorWx - (ax - viewW * 0.5) / newZoom;
      camera.targetY = anchorWy - (ay - viewH * 0.5) / newZoom;
      camera.vx *= 0.4;
      camera.vy *= 0.4;
      clampCameraTarget(false);
      if (camera.pannable) showZoomBadge(newZoom);
      if (typeof callbacks.onCameraChange === 'function') {
        callbacks.onCameraChange(camera);
      }
      return camera;
    };

    camera.resetCamera = function resetCamera(instant) {
      camera.focusOn(camera.defaultX, camera.defaultY, camera.defaultZoom, !!instant);
      if (camera.pannable) showZoomBadge(camera.targetZoom);
      if (typeof callbacks.onCameraChange === 'function') {
        callbacks.onCameraChange(camera);
      }
      return camera;
    };

    camera.update = function updateCamera(dt) {
      const step = clamp(dt || 0, 0, 0.1);
      if (step <= 0) {
        applyCameraTransform();
        return;
      }

      if (!camera.isDragging) {
        // Inertial velocity decay
        const speed = Math.hypot(camera.vx, camera.vy);
        if (speed > 2.0 && camera.pannable) {
          camera.targetX += camera.vx * step;
          camera.targetY += camera.vy * step;
          const decay = Math.exp(-7.5 * step);
          camera.vx *= decay;
          camera.vy *= decay;

          const b = getHardBoundsForZoom(camera.targetZoom);
          if (camera.targetX < b.minX || camera.targetX > b.maxX) {
            camera.vx *= 0.35;
          }
          if (camera.targetY < b.minY || camera.targetY > b.maxY) {
            camera.vy *= 0.35;
          }
        } else {
          camera.vx = 0;
          camera.vy = 0;
        }

        // Smooth spring back into hard bounds if overscrolled
        const b = getHardBoundsForZoom(camera.targetZoom);
        const clampedX = clamp(camera.targetX, b.minX, b.maxX);
        const clampedY = clamp(camera.targetY, b.minY, b.maxY);
        const springK = 1 - Math.exp(-16 * step);
        camera.targetX = lerp(camera.targetX, clampedX, springK);
        camera.targetY = lerp(camera.targetY, clampedY, springK);
        if (Math.abs(camera.targetX - clampedX) < 0.05) camera.targetX = clampedX;
        if (Math.abs(camera.targetY - clampedY) < 0.05) camera.targetY = clampedY;
      }

      const smoothK = 1 - Math.exp(-13 * step);
      camera.zoom += (camera.targetZoom - camera.zoom) * smoothK;
      camera.x += (camera.targetX - camera.x) * smoothK;
      camera.y += (camera.targetY - camera.y) * smoothK;

      if (Math.abs(camera.targetZoom - camera.zoom) < 0.0004) camera.zoom = camera.targetZoom;
      if (Math.abs(camera.targetX - camera.x) < 0.05) camera.x = camera.targetX;
      if (Math.abs(camera.targetY - camera.y) < 0.05) camera.y = camera.targetY;

      if (!camera.isDragging && camera.vx === 0 && camera.vy === 0) {
        clampCameraCurrentHard();
      }

      applyCameraTransform();
    };

    camera.applyTransform = applyCameraTransform;

    // -----------------------------------------------------------------------
    // Pointer & Wheel Event Wiring (drag > 5px vs click separation)
    // -----------------------------------------------------------------------
    const callbacks = {
      onPointerMove: typeof o.onPointerMove === 'function' ? o.onPointerMove : null,
      onPointerClick: typeof o.onPointerClick === 'function' ? o.onPointerClick : null,
      onPointerLeave: typeof o.onPointerLeave === 'function' ? o.onPointerLeave : null,
      onCameraChange: typeof o.onCameraChange === 'function' ? o.onCameraChange : null
    };

    function clientToScreen(clientX, clientY) {
      const rect = view.getBoundingClientRect();
      const rw = rect.width > 0 ? rect.width : viewW;
      const rh = rect.height > 0 ? rect.height : viewH;
      return {
        sx: clamp(((clientX - rect.left) / rw) * viewW, 0, viewW),
        sy: clamp(((clientY - rect.top) / rh) * viewH, 0, viewH)
      };
    }

    function handlePointerDown(e) {
      if (e.button !== undefined && e.button !== 0 && e.pointerType !== 'touch') return;
      const pos = clientToScreen(e.clientX, e.clientY);
      const w = camera.screenToWorld(pos.sx, pos.sy);
      pointerState.sx = pos.sx;
      pointerState.sy = pos.sy;
      pointerState.wx = w.x;
      pointerState.wy = w.y;
      pointerState.inside = true;
      pointerState.down = true;
      pointerState.isDragging = false;
      pointerState.pointerId = e.pointerId;
      pointerState.downSx = pos.sx;
      pointerState.downSy = pos.sy;
      pointerState.lastSx = pos.sx;
      pointerState.lastSy = pos.sy;
      pointerState.lastMoveTs = performance.now();

      camera.vx = 0;
      camera.vy = 0;
      camera.isDragging = false;
    }

    let activeLabelDragEntry = null;
    function handleLabelWindowPointerMove(e) {
      handlePointerMove(e);
      if (pointerState.isDragging && activeLabelDragEntry) {
        activeLabelDragEntry.suppressNextClick = true;
      }
    }
    function stopLabelWindowDrag() {
      window.removeEventListener('pointermove', handleLabelWindowPointerMove);
      activeLabelDragEntry = null;
    }

    function handlePointerMove(e) {
      const pos = clientToScreen(e.clientX, e.clientY);
      const now = performance.now();
      pointerState.inside = true;

      if (pointerState.down && camera.pannable && (pointerState.pointerId === null || e.pointerId === pointerState.pointerId)) {
        const distFromDown = Math.hypot(pos.sx - pointerState.downSx, pos.sy - pointerState.downSy);
        if (!pointerState.isDragging && distFromDown > DRAG_THRESHOLD_PX) {
          pointerState.isDragging = true;
          camera.isDragging = true;
          view.style.cursor = 'grabbing';
          if (overlayRoot) overlayRoot.classList.add('is-dragging');
          if (activeLabelDragEntry) {
            activeLabelDragEntry.suppressNextClick = true;
          }
          try {
            if (!pointerState.fromLabel && typeof view.setPointerCapture === 'function' && e.pointerId !== undefined) {
              view.setPointerCapture(e.pointerId);
            }
          } catch (_) { /* ignore synthetic events */ }
        }

        if (pointerState.isDragging) {
          const dx = pos.sx - pointerState.lastSx;
          const dy = pos.sy - pointerState.lastSy;
          const z = camera.zoom || 1;
          const b = getHardBoundsForZoom(camera.targetZoom);
          let stepWx = -dx / z;
          let stepWy = -dy / z;
          // Rubberband resistance past soft edges
          if ((camera.targetX < b.minX && stepWx < 0) || (camera.targetX > b.maxX && stepWx > 0)) {
            stepWx *= 0.35;
          }
          if ((camera.targetY < b.minY && stepWy < 0) || (camera.targetY > b.maxY && stepWy > 0)) {
            stepWy *= 0.35;
          }
          camera.targetX += stepWx;
          camera.targetY += stepWy;
          clampCameraTarget(true);
          camera.x = lerp(camera.x, camera.targetX, 0.78);
          camera.y = lerp(camera.y, camera.targetY, 0.78);
          applyCameraTransform();

          const dtSec = Math.max(0.006, (now - pointerState.lastMoveTs) / 1000);
          const instVx = clamp(stepWx / dtSec, -1800, 1800);
          const instVy = clamp(stepWy / dtSec, -1800, 1800);
          camera.vx = lerp(camera.vx, instVx, 0.45);
          camera.vy = lerp(camera.vy, instVy, 0.45);

          if (typeof callbacks.onCameraChange === 'function') {
            callbacks.onCameraChange(camera);
          }
        }
      }

      pointerState.lastSx = pos.sx;
      pointerState.lastSy = pos.sy;
      pointerState.lastMoveTs = now;
      pointerState.sx = pos.sx;
      pointerState.sy = pos.sy;
      const w = camera.screenToWorld(pos.sx, pos.sy);
      pointerState.wx = w.x;
      pointerState.wy = w.y;

      if (!pointerState.isDragging && typeof callbacks.onPointerMove === 'function') {
        callbacks.onPointerMove(w.x, w.y, pos.sx, pos.sy, e);
      }
    }

    function finishPointer(e, allowClick) {
      stopLabelWindowDrag();
      if (!pointerState.down) {
        pointerState.fromLabel = false;
        if (overlayRoot) overlayRoot.classList.remove('is-dragging');
        return;
      }
      const wasDragging = pointerState.isDragging;
      const startedFromLabel = pointerState.fromLabel;
      const pos = e && typeof e.clientX === 'number'
        ? clientToScreen(e.clientX, e.clientY)
        : { sx: pointerState.sx, sy: pointerState.sy };

      pointerState.down = false;
      pointerState.isDragging = false;
      pointerState.fromLabel = false;
      camera.isDragging = false;
      if (overlayRoot) overlayRoot.classList.remove('is-dragging');
      try {
        if (typeof view.releasePointerCapture === 'function' && pointerState.pointerId !== null) {
          view.releasePointerCapture(pointerState.pointerId);
        }
      } catch (_) { /* ignore */ }
      pointerState.pointerId = null;

      view.style.cursor = camera.pannable ? 'grab' : 'default';

      if (wasDragging) {
        // Decay stale velocity if pointer paused before releasing
        const idleMs = performance.now() - pointerState.lastMoveTs;
        if (idleMs > 90) {
          camera.vx = 0;
          camera.vy = 0;
        }
        return;
      }

      if (allowClick && !startedFromLabel) {
        const dist = Math.hypot(pos.sx - pointerState.downSx, pos.sy - pointerState.downSy);
        if (dist <= DRAG_THRESHOLD_PX) {
          const w = camera.screenToWorld(pos.sx, pos.sy);
          pointerState.sx = pos.sx;
          pointerState.sy = pos.sy;
          pointerState.wx = w.x;
          pointerState.wy = w.y;
          if (typeof callbacks.onPointerClick === 'function') {
            callbacks.onPointerClick(w.x, w.y, pos.sx, pos.sy, e);
          }
        }
      }
    }

    function handlePointerUp(e) {
      finishPointer(e, true);
    }

    function handlePointerCancel(e) {
      finishPointer(e, false);
    }

    function handlePointerLeave(e) {
      pointerState.inside = false;
      if (!pointerState.isDragging && typeof callbacks.onPointerLeave === 'function') {
        callbacks.onPointerLeave(e);
      }
    }

    function handleWheel(e) {
      if (!camera.pannable || camera.minZoom === camera.maxZoom) return;
      e.preventDefault();
      const pos = clientToScreen(e.clientX, e.clientY);
      const dir = e.deltaY < 0 ? 1 : -1;
      const step = Math.max(0.08, Math.min(0.22, Math.abs(e.deltaY) * 0.0014));
      camera.zoomBy(dir * step, pos.sx, pos.sy);
    }

    view.addEventListener('pointerdown', handlePointerDown);
    view.addEventListener('pointermove', handlePointerMove);
    window.addEventListener('pointerup', handlePointerUp);
    window.addEventListener('pointercancel', handlePointerCancel);
    view.addEventListener('pointerleave', handlePointerLeave);
    view.addEventListener('wheel', handleWheel, { passive: false });

    // -----------------------------------------------------------------------
    // Unified Atlas + Individual Texture Asset Loader (core.assets)
    // -----------------------------------------------------------------------
    const textures = new Map();       // key -> PIXI.Texture (only valid/loaded textures)
    const frameMeta = new Map();      // key -> { x, y, w, h, origW, origH, trimX, trimY, anchorX, anchorY }
    const pendingLoads = new Map();   // key -> Promise<PIXI.Texture|null>
    const failedKeys = new Set();
    const jsonCache = new Map();      // url -> Promise<object|null>
    const atlasBaseTextures = [];
    const atlasState = {
      loadedManifests: 0,
      atlasFramesLoaded: 0,
      bootDone: false,
      manifests: {}
    };

    function createCrispBaseTextureFromImage(img, res) {
      const resolution = (typeof res === 'number' && isFinite(res) && res > 0) ? res : 1;
      const mipMode = PIXI.MIPMAP_MODES
        ? (isWebGL2 ? PIXI.MIPMAP_MODES.ON : (isWebGL ? PIXI.MIPMAP_MODES.POW2 : PIXI.MIPMAP_MODES.OFF))
        : 0;
      const bt = PIXI.BaseTexture.from(img, {
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        mipmap: mipMode,
        resolution: resolution
      });
      bt.scaleMode = PIXI.SCALE_MODES.LINEAR;
      if (PIXI.MIPMAP_MODES) bt.mipmap = mipMode;
      if (bt.resolution !== resolution && typeof bt.setResolution === 'function') {
        bt.setResolution(resolution);
      }
      return bt;
    }

    function loadHtmlImage(url) {
      return new Promise(function (resolve, reject) {
        const img = new Image();
        img.decoding = 'async';
        img.crossOrigin = 'anonymous';
        img.onload = function () { resolve(img); };
        img.onerror = function (err) { reject(err || new Error('Image load failed: ' + url)); };
        img.src = url;
      });
    }

    function loadJson(url) {
      if (!url) return Promise.resolve(null);
      if (jsonCache.has(url)) return jsonCache.get(url);
      const p = fetch(url)
        .then(function (res) {
          if (!res.ok) return null;
          return res.json();
        })
        .catch(function () {
          return null;
        });
      jsonCache.set(url, p);
      return p;
    }

    function parseManifestResolution(manifest) {
      if (!manifest) return 1;
      const raw = (manifest.meta && (manifest.meta.resolution || manifest.meta.scale)) || manifest.resolution || 1;
      const parsed = parseFloat(raw);
      return (isFinite(parsed) && parsed > 0) ? parsed : 1;
    }

    function registerAtlasFramesFromManifest(manifestUrl, manifest, sheetBaseTextures) {
      if (!manifest || !manifest.frames) return 0;
      const framesObj = manifest.frames;
      const keys = Object.keys(framesObj);
      const manifestRes = parseManifestResolution(manifest);
      let count = 0;

      for (let i = 0; i < keys.length; i++) {
        const rawKey = keys[i];
        const entry = framesObj[rawKey];
        if (!entry) continue;

        // Strip .webp/.png extension if TexturePacker-style key
        const cleanKey = rawKey.replace(/\.(webp|png|jpg|jpeg)$/i, '');

        // Resolve sheet BaseTexture (supports both Starfire atlas_manifest & TexturePacker JSON)
        let bt = null;
        if (entry.sheet && sheetBaseTextures[entry.sheet]) {
          bt = sheetBaseTextures[entry.sheet];
        } else if (sheetBaseTextures.__default) {
          bt = sheetBaseTextures.__default;
        }
        if (!bt) continue;

        let x, y, w, h, trimX, trimY, origW, origH;
        if (entry.frame && typeof entry.frame.x === 'number') {
          // Pixi / TexturePacker schema
          x = entry.frame.x;
          y = entry.frame.y;
          w = entry.frame.w;
          h = entry.frame.h;
          trimX = entry.spriteSourceSize ? (entry.spriteSourceSize.x || 0) : 0;
          trimY = entry.spriteSourceSize ? (entry.spriteSourceSize.y || 0) : 0;
          origW = entry.sourceSize ? (entry.sourceSize.w || w) : w;
          origH = entry.sourceSize ? (entry.sourceSize.h || h) : h;
        } else {
          // Starfire pack_atlases.py schema
          x = entry.x;
          y = entry.y;
          w = entry.w;
          h = entry.h;
          trimX = entry.trimX || 0;
          trimY = entry.trimY || 0;
          origW = entry.origW || w;
          origH = entry.origH || h;
        }

        if (!(w > 0 && h > 0)) continue;
        // Convert physical @Nx sheet coords to logical 1x coords matching PIXI v7 BaseTexture.resolution
        const res = (bt && bt.resolution > 0) ? bt.resolution : manifestRes;
        const lx = x / res;
        const ly = y / res;
        const lw = w / res;
        const lh = h / res;
        const lTrimX = trimX / res;
        const lTrimY = trimY / res;
        const lOrigW = origW / res;
        const lOrigH = origH / res;

        const frameRect = new PIXI.Rectangle(lx, ly, lw, lh);
        const origRect = new PIXI.Rectangle(0, 0, lOrigW, lOrigH);
        const hasTrim = (lOrigW !== lw || lOrigH !== lh || lTrimX !== 0 || lTrimY !== 0);
        const trimRect = hasTrim ? new PIXI.Rectangle(lTrimX, lTrimY, lw, lh) : undefined;

        let defaultAnchor = undefined;
        let anchorX = null;
        let anchorY = null;
        if (typeof entry.anchorX === 'number' && typeof entry.anchorY === 'number') {
          anchorX = entry.anchorX;
          anchorY = entry.anchorY;
          defaultAnchor = new PIXI.Point(anchorX, anchorY);
        } else if (entry.anchor && typeof entry.anchor.x === 'number' && typeof entry.anchor.y === 'number') {
          anchorX = entry.anchor.x;
          anchorY = entry.anchor.y;
          defaultAnchor = new PIXI.Point(anchorX, anchorY);
        }

        const tex = new PIXI.Texture(bt, frameRect, origRect, trimRect, 0, defaultAnchor);
        const meta = {
          x: lx, y: ly, w: lw, h: lh,
          origW: lOrigW, origH: lOrigH,
          trimX: lTrimX, trimY: lTrimY,
          resolution: res,
          anchorX: anchorX, anchorY: anchorY
        };
        frameMeta.set(cleanKey, meta);
        textures.set(cleanKey, tex);
        if (rawKey !== cleanKey) {
          frameMeta.set(rawKey, meta);
          textures.set(rawKey, tex);
        }
        count++;
      }

      atlasState.atlasFramesLoaded += count;
      atlasState.manifests[manifestUrl] = { status: count > 0 ? 'loaded' : 'missing', frames: count, resolution: manifestRes };
      return count;
    }

    const ASSET_VER = 'v=57';
    function withAssetVer(url) {
      if (!url || url.startsWith('data:')) return url;
      if (/[?&]v=/.test(url)) return url;
      return url + (url.indexOf('?') >= 0 ? '&' : '?') + ASSET_VER;
    }

    // Exact 24-frame contract for assets/atlases/hd_actors_atlas.json (@2x HD outline-free miniature actors)
    const HD_ACTOR_FRAMES = new Set([
      // Land 12
      'hd_cit_human', 'hd_cit_beast', 'hd_cit_avian', 'hd_cit_reptile', 'hd_cit_insect', 'hd_cit_flora',
      'hd_prop_sheep', 'hd_prop_deer', 'hd_prop_caravan', 'hd_prop_galley', 'hd_prop_carrack', 'hd_prop_raider_land',
      // Ocean 12
      'hd_cit_octigoran', 'hd_cit_teuthid', 'hd_cit_carcinid', 'hd_cit_cetacean', 'hd_cit_laminarian',
      'hd_prop_sub_bronze', 'hd_prop_sub_iron', 'hd_prop_ocean_convoy', 'hd_prop_jelly', 'hd_prop_reef_fish', 'hd_prop_sea_ray', 'hd_prop_raider_ocean'
    ]);

    const HD_ACTOR_MAP = {
      // Aquatic species (all 5 from shared_species.js + heroSprite aliases)
      octigoran: 'hd_cit_octigoran',
      hero_cephalopod: 'hd_cit_octigoran',
      teuthid: 'hd_cit_teuthid',
      carcinid: 'hd_cit_carcinid',
      trilobite: 'hd_cit_carcinid',
      cetacean: 'hd_cit_cetacean',
      tangfish: 'hd_cit_cetacean',
      laminarian: 'hd_cit_laminarian',
      hero_alga: 'hd_cit_laminarian',

      // Land / non-aquatic species (all 18 from shared_species.js + genus/legacy aliases)
      // 1. Human / hominid
      homo_sapiens: 'hd_cit_human',
      homo_borealis: 'hd_cit_human',
      neanderthal: 'hd_cit_human',
      hero_primate: 'hd_cit_human',
      // 2. Mammalian / beast
      lupine: 'hd_cit_beast',
      felid: 'hd_cit_beast',
      canid: 'hd_cit_beast',
      ursid: 'hd_cit_beast',
      hero_mammal_early: 'hd_cit_beast',
      hero_synapsid: 'hd_cit_beast',
      // 3. Avian / flying
      corvid: 'hd_cit_avian',
      pterosaur: 'hd_cit_avian',
      hero_pterosaur_early: 'hd_cit_avian',
      // 4. Reptile / amphibian
      gecko: 'hd_cit_reptile',
      gekkonid: 'hd_cit_reptile',
      tortoisan: 'hd_cit_reptile',
      chlorosalamander: 'hd_cit_reptile',
      saurian: 'hd_cit_reptile',
      iguanid: 'hd_cit_reptile',
      hero_reptile_early: 'hd_cit_reptile',
      hero_dinosaur: 'hd_cit_reptile',
      hero_amphibian: 'hd_cit_reptile',
      tiktaalik: 'hd_cit_reptile',
      // 5. Arthropod / insect
      antid: 'hd_cit_insect',
      mantis: 'hd_cit_insect',
      arachnid: 'hd_cit_insect',
      formicid: 'hd_cit_insect',
      mantid: 'hd_cit_insect',
      hero_insect_early: 'hd_cit_insect',
      hero_arachnid_early: 'hd_cit_insect',
      // 6. Plant / fungi
      arborean: 'hd_cit_flora',
      cactoid: 'hd_cit_flora',
      dionaean: 'hd_cit_flora',
      lichenoid: 'hd_cit_flora',
      mycelial: 'hd_cit_flora',
      agaric: 'hd_cit_flora',
      bryophyte: 'hd_cit_flora',
      lianas: 'hd_cit_flora',
      hero_tree_early: 'hd_cit_flora',
      hero_fern: 'hd_cit_flora',
      hero_lichen: 'hd_cit_flora',
      hero_mycelium: 'hd_cit_flora',
      hero_mushroom: 'hd_cit_flora',
      hero_moss: 'hd_cit_flora',

      // Living props (13 legacy props -> 13 HD actor frames)
      spr_livestock_sheep: 'hd_prop_sheep',
      spr_deer_prey: 'hd_prop_deer',
      spr_caravan_cart: 'hd_prop_caravan',
      spr_bronze_galley: 'hd_prop_galley',
      spr_iron_carrack: 'hd_prop_carrack',
      spr_raider_land: 'hd_prop_raider_land',
      spr_bronze_sub_pod: 'hd_prop_sub_bronze',
      spr_iron_sub_freighter: 'hd_prop_sub_iron',
      spr_ocean_convoy: 'hd_prop_ocean_convoy',
      spr_jelly_glow: 'hd_prop_jelly',
      spr_reef_fish: 'hd_prop_reef_fish',
      spr_sea_prey: 'hd_prop_sea_ray',
      spr_raider_ocean: 'hd_prop_raider_ocean'
    };

    const GENUS_TO_HD_CIT = {
      humanoid: 'hd_cit_human',
      carnivora: 'hd_cit_beast',
      avian: 'hd_cit_avian',
      reptilian: 'hd_cit_reptile',
      amphibian: 'hd_cit_reptile',
      insectoid: 'hd_cit_insect',
      plant: 'hd_cit_flora',
      fungi: 'hd_cit_flora',
      aquatic_symbiotic: 'hd_cit_octigoran'
    };

    function isAtlasOnlyHdActorKey(key) {
      return typeof key === 'string' && (key.startsWith('hd_cit_') || key.startsWith('hd_prop_'));
    }

    function getHdActorsAtlasStatus() {
      const keys = Object.keys(atlasState.manifests);
      for (let i = 0; i < keys.length; i++) {
        if (keys[i].indexOf('hd_actors_atlas') >= 0) {
          return atlasState.manifests[keys[i]].status || 'loading';
        }
      }
      return atlasState.bootDone ? 'missing' : 'loading';
    }

    function resolveHdActorKey(rawKey, isOcean) {
      if (!rawKey || typeof rawKey !== 'string') return rawKey;
      let hdKey = null;
      if (HD_ACTOR_FRAMES.has(rawKey)) {
        hdKey = rawKey;
      } else if (HD_ACTOR_MAP[rawKey]) {
        hdKey = HD_ACTOR_MAP[rawKey];
      } else if (window.STARFIRE_SHARED && typeof window.STARFIRE_SHARED.getSpeciesById === 'function') {
        const sp = window.STARFIRE_SHARED.getSpeciesById(rawKey);
        if (sp && sp.genusId && GENUS_TO_HD_CIT[sp.genusId]) {
          hdKey = (isOcean && sp.genusId === 'plant') ? 'hd_cit_laminarian' : GENUS_TO_HD_CIT[sp.genusId];
        }
      }

      if (!hdKey) return rawKey;

      // Enforce dual-track safety if an unknown non-aquatic citizen slipped into Ocean mode
      if (isOcean && hdKey.startsWith('hd_cit_') &&
          hdKey !== 'hd_cit_octigoran' && hdKey !== 'hd_cit_teuthid' &&
          hdKey !== 'hd_cit_carcinid' && hdKey !== 'hd_cit_cetacean' &&
          hdKey !== 'hd_cit_laminarian') {
        hdKey = 'hd_cit_octigoran';
      }

      const existing = textures.get(hdKey);
      if (existing && existing.baseTexture && existing.baseTexture.valid) {
        return hdKey;
      }
      if (getHdActorsAtlasStatus() === 'loading') {
        return hdKey;
      }
      return rawKey;
    }

    function loadAtlas(manifestUrl) {
      if (!manifestUrl) return Promise.resolve(0);
      if (atlasState.manifests[manifestUrl] && atlasState.manifests[manifestUrl].promise) {
        return atlasState.manifests[manifestUrl].promise;
      }

      const dirPrefix = resolveDirPrefix(manifestUrl);
      const p = loadJson(withAssetVer(manifestUrl)).then(function (manifest) {
        if (!manifest) {
          atlasState.manifests[manifestUrl] = { status: 'missing', frames: 0 };
          return 0;
        }

        const sheetRes = parseManifestResolution(manifest);
        const sheetJobs = [];
        const sheetMap = {};

        if (Array.isArray(manifest.sheets) && manifest.sheets.length > 0) {
          for (let i = 0; i < manifest.sheets.length; i++) {
            const s = manifest.sheets[i];
            const sheetUrl = withAssetVer(s.path || (dirPrefix + s.file));
            const sheetKey = s.file || s.id || ('sheet_' + i);
            const parsedSheetRes = parseFloat(s.resolution || s.scale || sheetRes);
            const perSheetRes = (isFinite(parsedSheetRes) && parsedSheetRes > 0) ? parsedSheetRes : sheetRes;
            sheetJobs.push(
              loadHtmlImage(sheetUrl).then(function (img) {
                const bt = createCrispBaseTextureFromImage(img, perSheetRes);
                atlasBaseTextures.push(bt);
                sheetMap[sheetKey] = bt;
                if (s.id) sheetMap[s.id] = bt;
                if (!sheetMap.__default) sheetMap.__default = bt;
              }).catch(function () { /* ignore missing sheet */ })
            );
          }
        } else {
          // Single-sheet TexturePacker or flat manifest
          const imageName = (manifest.meta && manifest.meta.image) || manifest.image || manifest.sheet;
          if (imageName) {
            const sheetUrl = withAssetVer((imageName.startsWith('./') || imageName.startsWith('/') || imageName.startsWith('http') || imageName.startsWith('data:'))
              ? imageName
              : (dirPrefix + imageName));
            sheetJobs.push(
              loadHtmlImage(sheetUrl).then(function (img) {
                const bt = createCrispBaseTextureFromImage(img, sheetRes);
                atlasBaseTextures.push(bt);
                sheetMap[imageName] = bt;
                sheetMap.__default = bt;
              }).catch(function () { /* ignore */ })
            );
          }
        }

        return Promise.all(sheetJobs).then(function () {
          atlasState.loadedManifests++;
          return registerAtlasFramesFromManifest(manifestUrl, manifest, sheetMap);
        });
      });

      atlasState.manifests[manifestUrl] = { status: 'loading', frames: 0, promise: p };
      return p;
    }

    function resolveAssetUrl(key) {
      if (!key || typeof key !== 'string') return null;
      const manifestPaths = window.STARFIRE_ASSET_PATHS;
      if (manifestPaths && manifestPaths[key]) {
        return withAssetVer(manifestPaths[key]);
      }
      if (key.startsWith('./') || key.startsWith('/') || key.startsWith('http://') || key.startsWith('https://') || key.startsWith('data:')) {
        return withAssetVer(key);
      }
      if (/\.(webp|png|jpg|jpeg)$/i.test(key)) {
        return withAssetVer('./assets/maps/' + key);
      }
      if (key.startsWith('map_') || key.startsWith('world_') || key.startsWith('interior_') || key.startsWith('capital_') || key.startsWith('district_') || key.startsWith('planet_')) {
        return withAssetVer('./assets/maps/' + key + '.webp');
      }
      return withAssetVer('./assets/sprites/' + key + '.webp');
    }

    function loadTexture(key) {
      if (!key) return Promise.resolve(null);
      if (textures.has(key)) return Promise.resolve(textures.get(key));
      if (isAtlasOnlyHdActorKey(key)) return Promise.resolve(null);
      if (failedKeys.has(key)) return Promise.resolve(null);
      if (pendingLoads.has(key)) return pendingLoads.get(key);

      const url = resolveAssetUrl(key);
      if (!url) {
        failedKeys.add(key);
        return Promise.resolve(null);
      }

      const p = loadHtmlImage(url)
        .then(function (img) {
          pendingLoads.delete(key);
          // If an atlas populated this key in the meantime, keep atlas version to maximize batching!
          if (textures.has(key)) return textures.get(key);
          const bt = createCrispBaseTextureFromImage(img, 1);
          const tex = new PIXI.Texture(bt);
          textures.set(key, tex);
          return tex;
        })
        .catch(function () {
          pendingLoads.delete(key);
          failedKeys.add(key);
          return null;
        });

      pendingLoads.set(key, p);
      return p;
    }

    // Boot default atlases asynchronously on startup
    const defaultAtlasUrls = Array.isArray(o.atlases)
      ? o.atlases
      : (o.autoLoadAtlases === false ? [] : [
          './assets/atlases/atlas_manifest.json?v=57',
          './assets/atlases/world_props.json?v=57',
          './assets/atlases/aoe2_land_atlas.json?v=57',
          './assets/atlases/aoe2_ocean_atlas.json?v=57',
          './assets/atlases/hd_actors_atlas.json?v=57'
        ]);

    const atlasBootPromise = Promise.all(defaultAtlasUrls.map(function (u) {
      return loadAtlas(u);
    })).then(function () {
      atlasState.bootDone = true;
      return atlasState;
    });

    const assets = {
      getTexture: function getTexture(key) {
        if (!key) return null;
        if (textures.has(key)) {
          return textures.get(key);
        }
        // HD actors live exclusively in hd_actors_atlas.json; never fire individual 404 sprite requests.
        if (isAtlasOnlyHdActorKey(key)) {
          return null;
        }
        if (failedKeys.has(key) || pendingLoads.has(key)) {
          return null;
        }
        // If atlas boot is still in flight and key looks like a sprite (not a map/world/interior),
        // wait briefly for the atlas instead of fetching individual sprites redundantly.
        const isMapLike = key.startsWith('map_') || key.startsWith('world_') || key.startsWith('interior_') || key.startsWith('capital_') || key.startsWith('district_') || key.indexOf('/') >= 0;
        if (!atlasState.bootDone && !isMapLike) {
          atlasBootPromise.then(function () {
            if (!textures.has(key) && !failedKeys.has(key) && !pendingLoads.has(key)) {
              loadTexture(key);
            }
          });
          return null;
        }
        loadTexture(key);
        return null;
      },
      hasTexture: function hasTexture(key) {
        return textures.has(key);
      },
      getFrameMeta: function getFrameMeta(key) {
        return frameMeta.get(key) || null;
      },
      resolveHdActorKey: resolveHdActorKey,
      isHdActorKey: isAtlasOnlyHdActorKey,
      loadTexture: loadTexture,
      loadAtlas: loadAtlas,
      loadJson: loadJson,
      waitAtlases: function waitAtlases() {
        return atlasBootPromise;
      },
      preload: function preload(keys) {
        const list = Array.isArray(keys) ? keys : [];
        return atlasBootPromise.then(function () {
          return Promise.all(list.map(function (k) {
            return textures.has(k) ? Promise.resolve(textures.get(k)) : loadTexture(k);
          }));
        });
      },
      getStats: function getStats() {
        return {
          bootDone: atlasState.bootDone,
          loadedManifests: atlasState.loadedManifests,
          atlasFramesLoaded: atlasState.atlasFramesLoaded,
          cachedTextures: textures.size,
          loadingCount: pendingLoads.size,
          failedCount: failedKeys.size,
          jsonCached: jsonCache.size,
          manifests: Object.keys(atlasState.manifests).reduce(function (acc, k) {
            acc[k] = {
              status: atlasState.manifests[k].status,
              frames: atlasState.manifests[k].frames
            };
            return acc;
          }, {})
        };
      }
    };

    // -----------------------------------------------------------------------
    // TerrainBaker Offscreen GPU Cache: createTerrainBaker(w, h, bakerOpts)
    // -----------------------------------------------------------------------
    const trackedBakers = new Set();

    function destroyTempContainerSafely(node) {
      if (!node || node.destroyed) return;
      if (node.children && node.children.length > 0) {
        const kids = node.children.slice();
        for (let i = 0; i < kids.length; i++) {
          destroyTempContainerSafely(kids[i]);
        }
      }
      // Destroy PIXI.Text's own private canvas texture; never destroy shared atlas/cached textures!
      const isText = typeof PIXI.Text === 'function' && (node instanceof PIXI.Text);
      try {
        node.destroy({
          children: false,
          texture: isText,
          baseTexture: isText
        });
      } catch (_) { /* already destroyed */ }
    }

    function createTerrainBaker(w, h, bakerOpts) {
      let width = Math.max(1, Math.round(w || viewW));
      let height = Math.max(1, Math.round(h || viewH));
      const bo = bakerOpts || {};
      // Default to 2x physical texel density (e.g. 1280x720 logical -> 2560x1440 physical backing buffer)
      // so 2x HD terrain maps match @2x HD building atlases 1:1 even at 1.4x-2.0x Retina zoom!
      let bakerRes = (typeof bo.resolution === 'number' && isFinite(bo.resolution) && bo.resolution > 0) ? bo.resolution : 2;
      if (isWebGL && app && app.renderer && app.renderer.context && app.renderer.context.gl) {
        try {
          const gl = app.renderer.context.gl;
          const maxTex = gl.getParameter(gl.MAX_TEXTURE_SIZE) || 4096;
          if (width * bakerRes > maxTex || height * bakerRes > maxTex) {
            bakerRes = Math.max(1, Math.min(bakerRes, Math.floor(Math.min(maxTex / width, maxTex / height) * 100) / 100));
          }
        } catch (_) { /* keep requested resolution */ }
      }

      const mipMode = PIXI.MIPMAP_MODES
        ? (isWebGL2 ? PIXI.MIPMAP_MODES.ON : (isWebGL ? PIXI.MIPMAP_MODES.POW2 : PIXI.MIPMAP_MODES.OFF))
        : 0;
      const renderTexture = PIXI.RenderTexture.create({
        width: width,
        height: height,
        scaleMode: PIXI.SCALE_MODES.LINEAR,
        resolution: bakerRes
      });
      if (renderTexture.baseTexture) {
        renderTexture.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
        if (PIXI.MIPMAP_MODES) renderTexture.baseTexture.mipmap = mipMode;
      }

      // Logical sprite dimensions remain width x height (1280x720, scale=1) backed by 2560x1440 physical texels
      const sprite = new PIXI.Sprite(renderTexture);
      sprite.name = 'TerrainBakerSprite';
      let bakeCount = 0;
      let lastBakeMs = 0;
      let destroyed = false;

      function refreshMipmaps() {
        if (isWebGL2 && renderTexture.baseTexture && renderTexture.baseTexture.mipmap) {
          renderTexture.baseTexture.dirtyStyleId++;
        }
      }

      function normalizeTexToLogicalSprite(texOrDisplay, fallbackW, fallbackH) {
        if (!texOrDisplay) return null;
        if (texOrDisplay instanceof PIXI.Sprite && texOrDisplay.texture) {
          const sp = new PIXI.Sprite(texOrDisplay.texture);
          sp.width = fallbackW;
          sp.height = fallbackH;
          return { node: sp, ownedTex: null, externalNode: false };
        }
        if (texOrDisplay instanceof PIXI.DisplayObject) {
          if (typeof texOrDisplay.width === 'number' && texOrDisplay.width > 0) {
            texOrDisplay.width = fallbackW;
            texOrDisplay.height = fallbackH;
          }
          return { node: texOrDisplay, ownedTex: null, externalNode: true };
        }
        if (texOrDisplay instanceof PIXI.Texture) {
          const sp = new PIXI.Sprite(texOrDisplay);
          sp.width = fallbackW;
          sp.height = fallbackH;
          return { node: sp, ownedTex: null, externalNode: false };
        }
        // HTMLCanvasElement / HTMLImageElement / OffscreenCanvas source -> temporary linear BaseTexture
        const bt = PIXI.BaseTexture.from(texOrDisplay, {
          scaleMode: PIXI.SCALE_MODES.LINEAR,
          mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
          resolution: 1
        });
        bt.scaleMode = PIXI.SCALE_MODES.LINEAR;
        const ownedTex = new PIXI.Texture(bt);
        const sp = new PIXI.Sprite(ownedTex);
        sp.width = fallbackW;
        sp.height = fallbackH;
        return { node: sp, ownedTex: ownedTex, externalNode: false };
      }

      const baker = {
        sprite: sprite,
        renderTexture: renderTexture,
        texture: renderTexture,
        get width() { return width; },
        get height() { return height; },
        get resolution() { return renderTexture.baseTexture ? renderTexture.baseTexture.resolution : bakerRes; },
        get physicalWidth() { return renderTexture.baseTexture ? renderTexture.baseTexture.realWidth : Math.round(width * bakerRes); },
        get physicalHeight() { return renderTexture.baseTexture ? renderTexture.baseTexture.realHeight : Math.round(height * bakerRes); },
        bake: function bake(buildContainerFn, bakeOpts) {
          if (destroyed) return sprite;
          const t0 = performance.now();
          const temp = new PIXI.Container();
          let target = temp;
          try {
            if (typeof buildContainerFn === 'function') {
              const returned = buildContainerFn(temp);
              if (returned && returned !== temp && returned instanceof PIXI.DisplayObject) {
                target = returned;
              }
            }
            const clearFlag = !(bakeOpts && bakeOpts.clear === false);
            app.renderer.render(target, { renderTexture: renderTexture, clear: clearFlag });
            refreshMipmaps();
            bakeCount++;
            lastBakeMs = performance.now() - t0;
          } finally {
            destroyTempContainerSafely(temp);
            if (target !== temp) {
              destroyTempContainerSafely(target);
            }
          }
          return sprite;
        },
        /**
         * Bake a 1:1 full-2x-resolution wild <-> paved terrain composite directly into the 2560x1440 RenderTexture
         * with ZERO intermediate 1280x720 downscale.
         * wildTex / pavedTex may be 2560x1440 PIXI.Textures (fitted to logical width x height so 2560x1440 maps 1:1
         * into the resolution=2 RenderTexture); maskSource may be a PIXI.Texture, Canvas/Image, or PIXI.Sprite.
         */
        bakeWildPaved: function bakeWildPaved(wildTex, pavedTex, maskSource, extraOverlayFn, bakeOpts) {
          if (destroyed) return sprite;
          const t0 = performance.now();
          const temp = new PIXI.Container();
          const ownedTextures = [];
          const externalNodes = [];
          try {
            if (wildTex) {
              const wWrapped = normalizeTexToLogicalSprite(wildTex, width, height);
              if (wWrapped) {
                if (wWrapped.ownedTex) ownedTextures.push(wWrapped.ownedTex);
                if (wWrapped.externalNode) externalNodes.push(wWrapped.node);
                temp.addChild(wWrapped.node);
              }
            }

            if (pavedTex && maskSource) {
              if (isWebGL) {
                const pWrapped = normalizeTexToLogicalSprite(pavedTex, width, height);
                const mWrapped = normalizeTexToLogicalSprite(maskSource, width, height);
                if (pWrapped && mWrapped) {
                  if (pWrapped.ownedTex) ownedTextures.push(pWrapped.ownedTex);
                  if (mWrapped.ownedTex) ownedTextures.push(mWrapped.ownedTex);
                  if (pWrapped.externalNode) externalNodes.push(pWrapped.node);
                  if (mWrapped.externalNode) externalNodes.push(mWrapped.node);
                  // Add maskSprite to temp so PixiJS computes its full 1280x720 worldTransform cleanly
                  temp.addChild(mWrapped.node);
                  pWrapped.node.mask = mWrapped.node;
                  temp.addChild(pWrapped.node);
                }
              } else {
                // CanvasRenderer fallback: composite soft-feathered paved mask at full physical 2x resolution
                const pw = Math.round(width * bakerRes);
                const ph = Math.round(height * bakerRes);
                const c2d = document.createElement('canvas');
                c2d.width = pw;
                c2d.height = ph;
                const ctx = c2d.getContext('2d');
                const pSrc = (pavedTex.baseTexture && pavedTex.baseTexture.resource && pavedTex.baseTexture.resource.source) || pavedTex;
                const mSrc = (maskSource.baseTexture && maskSource.baseTexture.resource && maskSource.baseTexture.resource.source)
                  || (maskSource.texture && maskSource.texture.baseTexture && maskSource.texture.baseTexture.resource && maskSource.texture.baseTexture.resource.source)
                  || maskSource;
                if (ctx && pSrc && mSrc) {
                  ctx.drawImage(mSrc, 0, 0, pw, ph);
                  ctx.globalCompositeOperation = 'source-in';
                  ctx.drawImage(pSrc, 0, 0, pw, ph);
                  ctx.globalCompositeOperation = 'source-over';
                  const compBt = PIXI.BaseTexture.from(c2d, {
                    scaleMode: PIXI.SCALE_MODES.LINEAR,
                    mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
                    resolution: bakerRes
                  });
                  const compTex = new PIXI.Texture(compBt);
                  ownedTextures.push(compTex);
                  const compSp = new PIXI.Sprite(compTex);
                  compSp.width = width;
                  compSp.height = height;
                  temp.addChild(compSp);
                }
              }
            }

            if (typeof extraOverlayFn === 'function') {
              extraOverlayFn(temp, width, height);
            }

            const clearFlag = !(bakeOpts && bakeOpts.clear === false);
            app.renderer.render(temp, { renderTexture: renderTexture, clear: clearFlag });
            refreshMipmaps();
            bakeCount++;
            lastBakeMs = performance.now() - t0;
          } finally {
            for (let i = 0; i < externalNodes.length; i++) {
              const ext = externalNodes[i];
              if (ext && ext.parent === temp) temp.removeChild(ext);
            }
            destroyTempContainerSafely(temp);
            for (let i = 0; i < ownedTextures.length; i++) {
              try { ownedTextures[i].destroy(true); } catch (_) { /* ignore */ }
            }
          }
          return sprite;
        },
        clear: function clear() {
          if (destroyed) return;
          const empty = new PIXI.Container();
          app.renderer.render(empty, { renderTexture: renderTexture, clear: true });
          refreshMipmaps();
          empty.destroy();
        },
        resize: function resize(nw, nh) {
          if (destroyed) return;
          width = Math.max(1, Math.round(nw));
          height = Math.max(1, Math.round(nh));
          renderTexture.resize(width, height, true);
          refreshMipmaps();
        },
        getStats: function getStats() {
          return {
            width: width,
            height: height,
            resolution: renderTexture.baseTexture ? renderTexture.baseTexture.resolution : bakerRes,
            physicalWidth: renderTexture.baseTexture ? renderTexture.baseTexture.realWidth : Math.round(width * bakerRes),
            physicalHeight: renderTexture.baseTexture ? renderTexture.baseTexture.realHeight : Math.round(height * bakerRes),
            bakeCount: bakeCount,
            lastBakeMs: lastBakeMs,
            destroyed: destroyed
          };
        },
        destroy: function destroy() {
          if (destroyed) return;
          destroyed = true;
          trackedBakers.delete(baker);
          if (sprite.parent) sprite.parent.removeChild(sprite);
          try { sprite.destroy({ children: true, texture: false, baseTexture: false }); } catch (_) { /* ignore */ }
          try { renderTexture.destroy(true); } catch (_) { /* ignore */ }
        }
      };

      trackedBakers.add(baker);
      return baker;
    }

    // -----------------------------------------------------------------------
    // Dynamic Fog Mask Helper: createFogMask(w = 128, h = 72)
    // Plugs directly into BayerCloudFogFilter (R channel = 0 fog .. 255 clear)
    // -----------------------------------------------------------------------
    const trackedFogMasks = new Set();

    function createFogMask(w, h) {
      const mw = Math.max(4, Math.round(w || 128));
      const mh = Math.max(4, Math.round(h || 72));
      const buffer = new Uint8Array(mw * mh * 4);
      // Initialize opaque alpha=255, RGB=0 (fully fogged)
      for (let i = 0; i < mw * mh; i++) {
        buffer[i * 4 + 3] = 255;
      }

      let texture = null;
      try {
        texture = PIXI.Texture.fromBuffer(buffer, mw, mh, {
          scaleMode: PIXI.SCALE_MODES.LINEAR,
          mipmap: PIXI.MIPMAP_MODES ? PIXI.MIPMAP_MODES.OFF : 0,
          wrapMode: PIXI.WRAP_MODES ? PIXI.WRAP_MODES.CLAMP : undefined
        });
      } catch (_) {
        texture = PIXI.Texture.WHITE;
      }

      let dirty = true;
      let uploadCount = 0;
      let destroyed = false;

      function normalizeByte(val) {
        if (val === undefined || val === null) return 0;
        if (val <= 1.0 && val >= 0) return clamp(Math.round(val * 255), 0, 255);
        return clamp(Math.round(val), 0, 255);
      }

      function pointInPoly(px, py, pts) {
        let inside = false;
        for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
          const xi = pts[i][0], yi = pts[i][1];
          const xj = pts[j][0], yj = pts[j][1];
          const intersect = ((yi > py) !== (yj > py)) &&
            (px < ((xj - xi) * (py - yi)) / ((yj - yi) || 1e-9) + xi);
          if (intersect) inside = !inside;
        }
        return inside;
      }

      function distToSegmentSq(px, py, ax, ay, bx, by) {
        const vx = bx - ax;
        const vy = by - ay;
        const wx = px - ax;
        const wy = py - ay;
        const len2 = vx * vx + vy * vy;
        let t = len2 > 1e-12 ? (wx * vx + wy * vy) / len2 : 0;
        t = clamp(t, 0, 1);
        const dx = px - (ax + t * vx);
        const dy = py - (ay + t * vy);
        return dx * dx + dy * dy;
      }

      const mask = {
        width: mw,
        height: mh,
        buffer: buffer,
        texture: texture,
        clear: function clear(val) {
          const b = normalizeByte(val);
          for (let i = 0; i < mw * mh; i++) {
            const idx = i * 4;
            buffer[idx] = b;
            buffer[idx + 1] = b;
            buffer[idx + 2] = b;
            buffer[idx + 3] = 255;
          }
          dirty = true;
          return mask;
        },
        revealCircle: function revealCircle(nx, ny, rNorm, feather, value) {
          const r = Math.max(0.001, rNorm || 0.15);
          const f = Math.max(0.001, typeof feather === 'number' ? feather : 0.08);
          const targetByte = value === undefined ? 255 : normalizeByte(value);
          const aspect = mw / mh;
          const rOut = r + f * 0.5;
          const rIn = Math.max(0, r - f * 0.5);

          const xSpan = rOut / aspect;
          const minX = clamp(Math.floor((nx - xSpan) * mw) - 1, 0, mw - 1);
          const maxX = clamp(Math.ceil((nx + xSpan) * mw) + 1, 0, mw - 1);
          const minY = clamp(Math.floor((ny - rOut) * mh) - 1, 0, mh - 1);
          const maxY = clamp(Math.ceil((ny + rOut) * mh) + 1, 0, mh - 1);

          for (let y = minY; y <= maxY; y++) {
            const py = (y + 0.5) / mh;
            const dy = py - ny;
            for (let x = minX; x <= maxX; x++) {
              const px = (x + 0.5) / mw;
              const dx = (px - nx) * aspect;
              const dist = Math.hypot(dx, dy);
              if (dist >= rOut) continue;
              const alpha = dist <= rIn ? 1.0 : (1.0 - smoothstep(rIn, rOut, dist));
              const v = Math.round(targetByte * alpha);
              const idx = (y * mw + x) * 4;
              if (v > buffer[idx]) {
                buffer[idx] = v;
                buffer[idx + 1] = v;
                buffer[idx + 2] = v;
                buffer[idx + 3] = 255;
              }
            }
          }
          dirty = true;
          return mask;
        },
        revealPoly: function revealPoly(normPts, feather, value) {
          if (!Array.isArray(normPts) || normPts.length < 3) return mask;
          const pts = [];
          let bMinX = 1, bMaxX = 0, bMinY = 1, bMaxY = 0;
          for (let i = 0; i < normPts.length; i++) {
            const p = normPts[i];
            const px = Array.isArray(p) ? p[0] : p.x;
            const py = Array.isArray(p) ? p[1] : p.y;
            pts.push([px, py]);
            if (px < bMinX) bMinX = px;
            if (px > bMaxX) bMaxX = px;
            if (py < bMinY) bMinY = py;
            if (py > bMaxY) bMaxY = py;
          }

          const f = Math.max(0, typeof feather === 'number' ? feather : 0.045);
          const targetByte = value === undefined ? 255 : normalizeByte(value);
          const aspect = mw / mh;
          const padX = f / aspect;
          const minX = clamp(Math.floor((bMinX - padX) * mw) - 1, 0, mw - 1);
          const maxX = clamp(Math.ceil((bMaxX + padX) * mw) + 1, 0, mw - 1);
          const minY = clamp(Math.floor((bMinY - f) * mh) - 1, 0, mh - 1);
          const maxY = clamp(Math.ceil((bMaxY + f) * mh) + 1, 0, mh - 1);

          // Pre-scale aspect-corrected edge segments for smooth feathering
          const scaledPts = pts.map(function (pt) { return [pt[0] * aspect, pt[1]]; });
          const f2 = f * f;

          for (let y = minY; y <= maxY; y++) {
            const py = (y + 0.5) / mh;
            for (let x = minX; x <= maxX; x++) {
              const px = (x + 0.5) / mw;
              const inside = pointInPoly(px, py, pts);
              let alpha = 0;
              if (inside) {
                alpha = 1.0;
              } else if (f > 0.0005) {
                const spx = px * aspect;
                let bestD2 = Infinity;
                for (let i = 0, j = scaledPts.length - 1; i < scaledPts.length; j = i++) {
                  const d2 = distToSegmentSq(spx, py, scaledPts[j][0], scaledPts[j][1], scaledPts[i][0], scaledPts[i][1]);
                  if (d2 < bestD2) bestD2 = d2;
                }
                if (bestD2 < f2) {
                  alpha = 1.0 - smoothstep(0, f, Math.sqrt(bestD2));
                }
              }
              if (alpha <= 0) continue;
              const v = Math.round(targetByte * alpha);
              const idx = (y * mw + x) * 4;
              if (v > buffer[idx]) {
                buffer[idx] = v;
                buffer[idx + 1] = v;
                buffer[idx + 2] = v;
                buffer[idx + 3] = 255;
              }
            }
          }
          dirty = true;
          return mask;
        },
        sample: function sample(nx, ny) {
          const x = clamp(Math.floor(nx * mw), 0, mw - 1);
          const y = clamp(Math.floor(ny * mh), 0, mh - 1);
          return buffer[(y * mw + x) * 4] / 255;
        },
        upload: function upload() {
          if (destroyed) return mask;
          if (texture && texture.baseTexture && typeof texture.baseTexture.update === 'function') {
            texture.baseTexture.update();
          }
          dirty = false;
          uploadCount++;
          return mask;
        },
        getStats: function getStats() {
          return { width: mw, height: mh, dirty: dirty, uploadCount: uploadCount, destroyed: destroyed };
        },
        destroy: function destroy() {
          if (destroyed) return;
          destroyed = true;
          trackedFogMasks.delete(mask);
          if (texture && texture !== PIXI.Texture.WHITE) {
            try { texture.destroy(true); } catch (_) { /* ignore */ }
          }
        }
      };

      trackedFogMasks.add(mask);
      return mask;
    }

    // -----------------------------------------------------------------------
    // HiDPI Crisp DOM Label & Floating Hint Manager (core.overlay)
    // Zero-churn pooled DOM tags rendered at native display resolution above WebGL
    // -----------------------------------------------------------------------
    const VALID_VARIANTS = {
      nation: 1, empire: 1, district: 1, doorway: 1, room: 1,
      exit: 1, header: 1, lock: 1, ocean: 1, beacon: 1, hotspot: 1
    };
    const VALID_ALIGNS = {
      center: 1, bottom: 1, 'bottom-center': 1, top: 1, 'top-center': 1,
      'top-left': 1, 'top-right': 1, 'bottom-left': 1, 'bottom-right': 1,
      left: 1, right: 1
    };
    const VALID_BADGE_TONES = {
      gold: 1, teal: 1, emerald: 1, amber: 1, rose: 1, slate: 1, sky: 1
    };

    const labelPool = new Map(); // id -> pooled DOM descriptor
    const activeHints = [];
    let labelSyncGen = 0;
    let labelsVisible = true;
    let zoomBadgeEl = null;
    let zoomBadgeTimer = 0;
    let zoomBadgeVisible = false;

    function createPooledLabelEntry(id) {
      const el = document.createElement('div');
      el.className = 'sf-wlabel';
      el.dataset.wlabelId = id;

      const rowEl = document.createElement('div');
      rowEl.className = 'sf-wlabel-row';

      const iconEl = document.createElement('span');
      iconEl.className = 'sf-wlabel-icon';
      iconEl.style.display = 'none';

      const textEl = document.createElement('span');
      textEl.className = 'sf-wlabel-text';

      const badgeEl = document.createElement('span');
      badgeEl.className = 'sf-wlabel-badge';
      badgeEl.style.display = 'none';

      const subEl = document.createElement('div');
      subEl.className = 'sf-wlabel-sub';
      subEl.style.display = 'none';

      rowEl.appendChild(iconEl);
      rowEl.appendChild(textEl);
      rowEl.appendChild(badgeEl);
      el.appendChild(rowEl);
      el.appendChild(subEl);

      const entry = {
        id: id,
        el: el,
        iconEl: iconEl,
        textEl: textEl,
        badgeEl: badgeEl,
        subEl: subEl,
        sig: '',
        gen: 0,
        visible: true,
        clickable: false,
        onClick: null,
        onHover: null,
        suppressNextClick: false,
        lastLeft: '',
        lastTop: '',
        lastText: null,
        lastIcon: null,
        lastBadge: null,
        lastBadgeTone: null,
        lastSub: null,
        lastZIndex: ''
      };

      el.addEventListener('pointerdown', function (e) {
        if (!entry.clickable) return;
        if (e.button !== undefined && e.button !== 0 && e.pointerType !== 'touch') return;
        entry.suppressNextClick = false;
        if (camera.pannable) {
          handlePointerDown(e);
          pointerState.fromLabel = true;
          activeLabelDragEntry = entry;
          window.addEventListener('pointermove', handleLabelWindowPointerMove);
        }
      });

      el.addEventListener('click', function (e) {
        if (!entry.clickable) return;
        e.stopPropagation();
        if (entry.suppressNextClick) {
          entry.suppressNextClick = false;
          return;
        }
        if (typeof entry.onClick === 'function') {
          entry.onClick(e);
        }
      });

      el.addEventListener('mouseenter', function (e) {
        if (!entry.clickable || pointerState.isDragging) return;
        if (typeof entry.onHover === 'function') {
          entry.onHover(true, e);
        }
      });

      el.addEventListener('mouseleave', function (e) {
        if (!entry.clickable) return;
        if (typeof entry.onHover === 'function') {
          entry.onHover(false, e);
        }
      });

      el.addEventListener('wheel', function (e) {
        handleWheel(e);
      }, { passive: false });

      if (overlayRoot) {
        overlayRoot.appendChild(el);
      }
      return entry;
    }

    function syncLabels(items) {
      if (!overlayRoot) return;
      labelSyncGen++;

      const list = Array.isArray(items) ? items : [];
      for (let i = 0; i < list.length; i++) {
        const item = list[i];
        if (!item || item.id === undefined || item.id === null) continue;
        const id = String(item.id);
        if (!id) continue;

        const isScreen = item.space === 'screen';
        const rawX = typeof item.x === 'number' && isFinite(item.x) ? item.x : viewW * 0.5;
        const rawY = typeof item.y === 'number' && isFinite(item.y) ? item.y : viewH * 0.5;
        const pos = isScreen ? { x: rawX, y: rawY } : camera.worldToScreen(rawX, rawY);

        const isOffscreen = !isScreen && (
          pos.x < -40 || pos.x > viewW + 40 || pos.y < -30 || pos.y > viewH + 30
        );
        const textStr = item.text != null ? String(item.text) : '';
        const badgeStr = item.badge != null ? String(item.badge) : '';
        const subStr = item.subtext != null ? String(item.subtext) : '';
        const iconStr = item.icon != null ? String(item.icon) : '';
        const isHidden = !!item.hidden || isOffscreen || (!textStr && !badgeStr && !subStr);

        let entry = labelPool.get(id);
        if (isHidden) {
          if (entry) {
            entry.gen = labelSyncGen;
            entry.onClick = typeof item.onClick === 'function' ? item.onClick : null;
            entry.onHover = typeof item.onHover === 'function' ? item.onHover : null;
            entry.clickable = !!item.clickable;
            if (entry.visible) {
              entry.el.style.display = 'none';
              entry.visible = false;
            }
          }
          continue;
        }

        if (!entry) {
          entry = createPooledLabelEntry(id);
          labelPool.set(id, entry);
        }

        entry.gen = labelSyncGen;
        entry.onClick = typeof item.onClick === 'function' ? item.onClick : null;
        entry.onHover = typeof item.onHover === 'function' ? item.onHover : null;
        entry.clickable = !!item.clickable;

        const variant = (item.variant && VALID_VARIANTS[item.variant]) ? item.variant : 'district';
        const align = (item.align && VALID_ALIGNS[item.align]) ? item.align : 'center';
        const isOcean = !!item.isOcean;
        const badgeTone = (item.badgeTone && VALID_BADGE_TONES[item.badgeTone])
          ? item.badgeTone
          : (isOcean ? 'sky' : 'gold');
        const active = !!item.active;
        const hovered = !!item.hovered;
        const dimmed = !!item.dimmed;
        const clickable = !!item.clickable;
        const zStr = (typeof item.zIndex === 'number' && isFinite(item.zIndex)) ? String(item.zIndex) : '';
        const titleStr = item.title != null ? String(item.title) : '';

        const sig = variant + '|' + align + '|' + textStr + '|' + badgeStr + '|' + badgeTone + '|' +
          subStr + '|' + iconStr + '|' + (isOcean ? 1 : 0) + (active ? 1 : 0) + (hovered ? 1 : 0) +
          (dimmed ? 1 : 0) + (clickable ? 1 : 0) + '|' + zStr + '|' + titleStr;

        if (entry.sig !== sig) {
          entry.sig = sig;
          entry.el.className = 'sf-wlabel sf-wlabel--' + variant + ' sf-walign--' + align +
            (isOcean ? ' is-ocean' : '') +
            (active ? ' is-active' : '') +
            (hovered ? ' is-hovered' : '') +
            (dimmed ? ' is-dimmed' : '') +
            (clickable ? ' is-clickable' : '');

          if (entry.lastText !== textStr) {
            entry.textEl.textContent = textStr;
            entry.textEl.style.display = textStr ? '' : 'none';
            entry.lastText = textStr;
          }
          if (entry.lastIcon !== iconStr) {
            entry.iconEl.textContent = iconStr;
            entry.iconEl.style.display = iconStr ? '' : 'none';
            entry.lastIcon = iconStr;
          }
          if (entry.lastBadge !== badgeStr || entry.lastBadgeTone !== badgeTone) {
            entry.badgeEl.textContent = badgeStr;
            entry.badgeEl.className = 'sf-wlabel-badge sf-wbadge--' + badgeTone;
            entry.badgeEl.style.display = badgeStr ? '' : 'none';
            entry.lastBadge = badgeStr;
            entry.lastBadgeTone = badgeTone;
          }
          if (entry.lastSub !== subStr) {
            entry.subEl.textContent = subStr;
            entry.subEl.style.display = subStr ? '' : 'none';
            entry.lastSub = subStr;
          }
          if (entry.lastZIndex !== zStr) {
            entry.el.style.zIndex = zStr;
            entry.lastZIndex = zStr;
          }
          if (titleStr) {
            entry.el.title = titleStr;
          } else if (entry.el.title) {
            entry.el.removeAttribute('title');
          }
        }

        if (!entry.visible) {
          entry.el.style.display = '';
          entry.visible = true;
        }

        let pctX = (pos.x / viewW) * 100;
        let pctY = (pos.y / viewH) * 100;
        if (item.clampEdge !== false) {
          pctX = clamp(pctX, 4, 96);
          pctY = clamp(pctY, 5, 95);
        }
        const leftStr = pctX.toFixed(2) + '%';
        const topStr = pctY.toFixed(2) + '%';
        if (entry.lastLeft !== leftStr) {
          entry.el.style.left = leftStr;
          entry.lastLeft = leftStr;
        }
        if (entry.lastTop !== topStr) {
          entry.el.style.top = topStr;
          entry.lastTop = topStr;
        }
      }

      // Remove stale DOM nodes whose id is no longer present in items
      labelPool.forEach(function (entry, id) {
        if (entry.gen !== labelSyncGen) {
          if (activeLabelDragEntry === entry) {
            stopLabelWindowDrag();
          }
          if (entry.el.parentNode) {
            entry.el.parentNode.removeChild(entry.el);
          }
          labelPool.delete(id);
        }
      });
    }

    function clearOverlayHints() {
      for (let i = 0; i < activeHints.length; i++) {
        const h = activeHints[i];
        if (h.el && h.el.parentNode) {
          h.el.parentNode.removeChild(h.el);
        }
      }
      activeHints.length = 0;
    }

    function hideZoomOverlay() {
      zoomBadgeTimer = 0;
      zoomBadgeVisible = false;
      if (zoomBadgeEl) {
        zoomBadgeEl.style.display = 'none';
        zoomBadgeEl.style.opacity = '0';
      }
    }

    function showZoomOverlay(zoomVal) {
      if (!overlayRoot) return;
      const z = typeof zoomVal === 'number' && isFinite(zoomVal) ? zoomVal : 1;
      if (!zoomBadgeEl) {
        zoomBadgeEl = document.createElement('div');
        zoomBadgeEl.className = 'sf-wlabel sf-wlabel--zoom';
        overlayRoot.appendChild(zoomBadgeEl);
      }
      const pct = Math.round(z * 100);
      const label = pct + '%';
      if (zoomBadgeEl.textContent !== label) {
        zoomBadgeEl.textContent = label;
      }
      zoomBadgeEl.dataset.zoom = z.toFixed(2);
      if (!zoomBadgeVisible) {
        zoomBadgeEl.style.display = '';
        zoomBadgeVisible = true;
      }
      zoomBadgeEl.style.opacity = '1';
      zoomBadgeTimer = 1.6;
    }

    function clearOverlayLabels(includeHints) {
      stopLabelWindowDrag();
      labelPool.forEach(function (entry) {
        if (entry.el.parentNode) {
          entry.el.parentNode.removeChild(entry.el);
        }
      });
      labelPool.clear();
      hideZoomOverlay();
      if (includeHints === true) {
        clearOverlayHints();
      }
    }

    function spawnOverlayHint(text, sxOrWx, syOrWy, color, isWorldCoord) {
      if (!text || !overlayRoot) return null;

      // Keep active hint DOM count bounded cleanly under rapid clicks
      if (activeHints.length >= 24) {
        const oldest = activeHints.shift();
        if (oldest && oldest.el && oldest.el.parentNode) {
          oldest.el.parentNode.removeChild(oldest.el);
        }
      }

      const fillStr = typeof color === 'number' && isFinite(color)
        ? '#' + (color & 0xffffff).toString(16).padStart(6, '0')
        : (typeof color === 'string' && color.trim() ? color.trim() : '#fff7d6');

      const hexNum = parseColorHex(color, 0xfbbf24);
      const hr = (hexNum >> 16) & 255;
      const hg = (hexNum >> 8) & 255;
      const hb = hexNum & 255;

      const el = document.createElement('div');
      el.className = 'sf-whint';
      el.textContent = String(text);
      el.style.color = fillStr;
      el.style.borderColor = 'rgba(' + hr + ',' + hg + ',' + hb + ',0.62)';

      const isWorld = !!isWorldCoord;
      const baseX = typeof sxOrWx === 'number' && isFinite(sxOrWx) ? sxOrWx : viewW * 0.5;
      const baseY = typeof syOrWy === 'number' && isFinite(syOrWy) ? syOrWy : viewH * 0.5;
      const initPos = isWorld ? camera.worldToScreen(baseX, baseY) : { x: baseX, y: baseY };
      const initPctX = clamp((initPos.x / viewW) * 100, 6, 94);
      const initPctY = clamp((initPos.y / viewH) * 100, 6, 94);
      el.style.left = initPctX.toFixed(2) + '%';
      el.style.top = initPctY.toFixed(2) + '%';
      el.style.opacity = '0.01';
      overlayRoot.appendChild(el);

      const item = {
        el: el,
        isWorld: isWorld,
        x: baseX,
        y: baseY,
        age: 0,
        duration: 1.18,
        risePx: 28
      };
      activeHints.push(item);
      return item;
    }

    function setOverlayVisible(visible) {
      labelsVisible = visible !== false;
      if (overlayRoot) {
        overlayRoot.classList.toggle('is-labels-hidden', !labelsVisible);
      }
      return labelsVisible;
    }

    overlay = {
      el: overlayRoot,
      syncLabels: syncLabels,
      clear: clearOverlayLabels,
      spawnHint: spawnOverlayHint,
      showZoom: showZoomOverlay,
      hideZoom: hideZoomOverlay,
      setVisible: setOverlayVisible,
      isVisible: function isVisible() { return labelsVisible; },
      getStats: function getStats() {
        let visCount = 0;
        labelPool.forEach(function (e) { if (e.visible) visCount++; });
        return {
          labels: labelPool.size,
          visibleLabels: visCount,
          hints: activeHints.length,
          zoomVisible: zoomBadgeVisible,
          labelsVisible: labelsVisible
        };
      },
      destroy: function destroyOverlay() {
        clearOverlayLabels(true);
        if (zoomBadgeEl && zoomBadgeEl.parentNode) {
          zoomBadgeEl.parentNode.removeChild(zoomBadgeEl);
        }
        zoomBadgeEl = null;
        if (overlayRoot) {
          overlayRoot.classList.remove('is-dragging', 'is-labels-hidden');
          overlayRoot.textContent = '';
          if (createdOverlayRoot && overlayRoot.parentNode) {
            overlayRoot.parentNode.removeChild(overlayRoot);
          }
        }
      }
    };

    // -----------------------------------------------------------------------
    // Click Bursts (fxContainer) & HiDPI Floating Hints Bridge
    // -----------------------------------------------------------------------
    const burstGraphics = new PIXI.Graphics();
    burstGraphics.name = 'clickBurstGraphics';
    fxContainer.addChild(burstGraphics);

    const activeSparks = [];
    const activeRings = [];

    function spawnFloatingHint(text, sxOrWx, syOrWy, color, isWorldCoord) {
      return overlay.spawnHint(text, sxOrWx, syOrWy, color, isWorldCoord);
    }

    function spawnClickBurst(wx, wy, color, count, isWorldCoord) {
      const hex = parseColorHex(color, 0xffdf7a);
      const n = clamp(Math.round(count || 10), 4, 28);
      const isWorld = isWorldCoord !== false;

      activeRings.push({
        x: wx,
        y: wy,
        isWorld: isWorld,
        color: hex,
        age: 0,
        duration: 0.34,
        maxRadius: 16
      });

      for (let i = 0; i < n; i++) {
        const ang = (Math.PI * 2 * i) / n + (Math.random() - 0.5) * 0.42;
        const spd = 28 + Math.random() * 44;
        activeSparks.push({
          x: wx,
          y: wy,
          isWorld: isWorld,
          vx: Math.cos(ang) * spd,
          vy: Math.sin(ang) * spd - 10,
          size: Math.random() > 0.45 ? 2 : 3,
          color: hex,
          age: 0,
          duration: 0.32 + Math.random() * 0.16
        });
      }
    }

    function updateFx(dt) {
      // Update HiDPI DOM floating hints (world-space hints track live camera pan/zoom)
      for (let i = activeHints.length - 1; i >= 0; i--) {
        const h = activeHints[i];
        h.age += dt;
        const p = h.age / h.duration;
        if (p >= 1) {
          if (h.el && h.el.parentNode) h.el.parentNode.removeChild(h.el);
          activeHints.splice(i, 1);
          continue;
        }
        const rise = easeOutCubic(p) * h.risePx;
        const pos = h.isWorld ? camera.worldToScreen(h.x, h.y) : { x: h.x, y: h.y };
        const pctX = clamp((pos.x / viewW) * 100, 6, 94);
        const pctY = clamp(((pos.y - rise) / viewH) * 100, 5, 95);
        const alpha = p < 0.14 ? (p / 0.14) : (p > 0.68 ? clamp(1 - (p - 0.68) / 0.32, 0, 1) : 1);
        h.el.style.left = pctX.toFixed(2) + '%';
        h.el.style.top = pctY.toFixed(2) + '%';
        h.el.style.opacity = alpha.toFixed(3);
      }

      // Redraw click burst sparks & rings in 1 Graphics pass
      burstGraphics.clear();
      for (let i = activeRings.length - 1; i >= 0; i--) {
        const r = activeRings[i];
        r.age += dt;
        const p = r.age / r.duration;
        if (p >= 1) {
          activeRings.splice(i, 1);
          continue;
        }
        const pos = r.isWorld ? camera.worldToScreen(r.x, r.y) : { x: r.x, y: r.y };
        const rad = 3 + easeOutCubic(p) * r.maxRadius;
        const alpha = (1 - p) * 0.85;
        burstGraphics.lineStyle(1.5, r.color, alpha);
        burstGraphics.drawCircle(Math.round(pos.x), Math.round(pos.y), rad);
      }

      burstGraphics.lineStyle(0);
      for (let i = activeSparks.length - 1; i >= 0; i--) {
        const s = activeSparks[i];
        s.age += dt;
        const p = s.age / s.duration;
        if (p >= 1) {
          activeSparks.splice(i, 1);
          continue;
        }
        s.x += s.vx * dt;
        s.y += s.vy * dt;
        s.vy += 68 * dt;
        const pos = s.isWorld ? camera.worldToScreen(s.x, s.y) : { x: s.x, y: s.y };
        const alpha = 1 - p * p;
        const sz = Math.max(1, Math.round(s.size * (1 - p * 0.45)));
        burstGraphics.beginFill(s.color, alpha);
        burstGraphics.drawRect(Math.round(pos.x - sz * 0.5), Math.round(pos.y - sz * 0.5), sz, sz);
        burstGraphics.endFill();
      }

      // Fade out crisp HiDPI DOM zoom badge
      if (zoomBadgeTimer > 0 && zoomBadgeEl) {
        zoomBadgeTimer -= dt;
        if (zoomBadgeTimer <= 0) {
          hideZoomOverlay();
        } else if (zoomBadgeTimer < 0.4) {
          zoomBadgeEl.style.opacity = clamp(zoomBadgeTimer / 0.4, 0, 1).toFixed(3);
        }
      }
    }

    // -----------------------------------------------------------------------
    // Smooth 0.45s Cloud-Zoom Layer Transition
    // -----------------------------------------------------------------------
    const transitionGfx = new PIXI.Graphics();
    transitionContainer.addChild(transitionGfx);

    // Pre-seeded deterministic cloud puff rings around screen edges for crisp cloud dive
    const cloudPuffs = [];
    for (let i = 0; i < 22; i++) {
      const ang = (Math.PI * 2 * i) / 22 + (i % 3) * 0.14;
      const dist = 0.55 + (i % 4) * 0.14;
      cloudPuffs.push({
        ang: ang,
        dist: dist,
        rx: 66 + (i * 19) % 48,
        ry: 42 + (i * 13) % 30,
        phase: i * 0.7
      });
    }

    let activeTransition = null;

    function renderCloudTransition(tr) {
      const p = clamp(tr.age / tr.duration, 0, 1);
      // Bell envelope peaks at p = 0.5
      const cover = p < 0.5
        ? easeInOutCubic(p * 2.0)
        : easeInOutCubic((1.0 - p) * 2.0);

      // Subtle dive/pullback camera zoom punch
      if (tr.dir === 'in') {
        transitionZoomMul = p < 0.5
          ? lerp(1.0, 1.14, easeInOutCubic(p * 2.0))
          : lerp(0.92, 1.0, easeOutCubic((p - 0.5) * 2.0));
      } else {
        transitionZoomMul = p < 0.5
          ? lerp(1.0, 0.90, easeInOutCubic(p * 2.0))
          : lerp(1.10, 1.0, easeOutCubic((p - 0.5) * 2.0));
      }

      const mainCol = tr.isOcean ? 0x0b2538 : 0xf4efe4;
      const midCol = tr.isOcean ? 0x164e63 : 0xe4dfd2;
      const rimCol = tr.isOcean ? 0x38bdf8 : 0xfefce8;

      transitionGfx.clear();
      // Full-screen translucent atmospheric veil
      transitionGfx.beginFill(mainCol, cover * 0.88);
      transitionGfx.drawRect(0, 0, viewW, viewH);
      transitionGfx.endFill();

      // Converging / parting billowing cloud puffs
      const cx = viewW * 0.5;
      const cy = viewH * 0.5;
      const pull = 1.0 - cover * 0.86;
      for (let i = 0; i < cloudPuffs.length; i++) {
        const pf = cloudPuffs[i];
        const px = cx + Math.cos(pf.ang) * (viewW * 0.62 * pf.dist * pull);
        const py = cy + Math.sin(pf.ang) * (viewH * 0.64 * pf.dist * pull);
        const scale = 0.72 + cover * 0.75;
        const rx = pf.rx * scale;
        const ry = pf.ry * scale;
        transitionGfx.beginFill(i % 2 === 0 ? midCol : rimCol, cover * 0.62);
        transitionGfx.drawEllipse(Math.round(px), Math.round(py), Math.round(rx), Math.round(ry));
        transitionGfx.endFill();
      }
    }

    function startCloudZoomTransition(dir, onMidpoint, trOpts) {
      // If a transition is mid-flight and hasn't fired its midpoint yet, fire it cleanly first
      if (activeTransition && !activeTransition.midpointFired && typeof activeTransition.onMidpoint === 'function') {
        activeTransition.midpointFired = true;
        try { activeTransition.onMidpoint(); } catch (err) {
          if (console && console.error) console.error('[STARFIRE_WORLD_CORE] transition midpoint error:', err);
        }
      }
      const to = trOpts || {};
      activeTransition = {
        dir: dir === 'out' ? 'out' : 'in',
        age: 0,
        duration: typeof to.duration === 'number' && to.duration > 0.05 ? to.duration : 0.45,
        isOcean: !!to.isOcean,
        onMidpoint: typeof onMidpoint === 'function' ? onMidpoint : null,
        onComplete: typeof to.onComplete === 'function' ? to.onComplete : null,
        midpointFired: false
      };
      transitionContainer.visible = true;
      renderCloudTransition(activeTransition);
    }

    function updateTransition(dt) {
      if (!activeTransition) return;
      activeTransition.age += dt;

      if (!activeTransition.midpointFired && activeTransition.age >= activeTransition.duration * 0.5) {
        activeTransition.midpointFired = true;
        if (typeof activeTransition.onMidpoint === 'function') {
          try { activeTransition.onMidpoint(); } catch (err) {
            if (console && console.error) console.error('[STARFIRE_WORLD_CORE] transition midpoint error:', err);
          }
        }
      }

      if (activeTransition.age >= activeTransition.duration) {
        const doneCb = activeTransition.onComplete;
        activeTransition = null;
        transitionZoomMul = 1.0;
        transitionGfx.clear();
        transitionContainer.visible = false;
        applyCameraTransform();
        if (typeof doneCb === 'function') {
          try { doneCb(); } catch (_) { /* ignore */ }
        }
        return;
      }

      renderCloudTransition(activeTransition);
    }

    // -----------------------------------------------------------------------
    // Core Update Loop & Ticker Integration
    // -----------------------------------------------------------------------
    let elapsedSec = 0;
    let destroyed = false;
    let autoUpdate = o.autoUpdate !== false;

    function update(dt) {
      if (destroyed) return;
      const step = clamp(typeof dt === 'number' && isFinite(dt) ? dt : (1 / 60), 0, 0.1);
      elapsedSec += step;
      updateTransition(step);
      camera.update(step);
      updateFx(step);
    }

    function onTickerTick() {
      if (!autoUpdate || destroyed) return;
      const dt = (app.ticker && typeof app.ticker.deltaMS === 'number')
        ? Math.min(0.1, app.ticker.deltaMS / 1000)
        : (1 / 60);
      update(dt);
    }

    if (app.ticker) {
      app.ticker.add(onTickerTick);
    }

    // Default initial camera setup (640x360 non-pannable until a layer configures it)
    camera.configure({
      worldW: viewW,
      worldH: viewH,
      pannable: false,
      minZoom: 1,
      maxZoom: 1,
      startX: viewW * 0.5,
      startY: viewH * 0.5,
      startZoom: 1
    });

    function resize() {
      if (destroyed || !app || !app.renderer) return 1;
      const nextRes = computeHdResolution(host, viewW);
      if (Math.abs(nextRes - app.renderer.resolution) > 0.04) {
        app.renderer.resolution = nextRes;
        app.renderer.resize(viewW, viewH);
        view.style.width = '100%';
        view.style.height = '100%';
        if (window.STARFIRE_WORLD_SHADERS && typeof window.STARFIRE_WORLD_SHADERS.syncFilterResolution === 'function') {
          window.STARFIRE_WORLD_SHADERS.syncFilterResolution(nextRes);
        }
      }
      camera.applyTransform();
      if (overlay && typeof overlay.repositionAll === 'function') {
        overlay.repositionAll();
      }
      return app.renderer.resolution;
    }

    const core = {
      VIEW_W: viewW,
      VIEW_H: viewH,
      PIXI: PIXI,
      app: app,
      view: view,
      canvas: view,
      host: host,
      renderer: app.renderer,
      rendererType: rendererType,
      isWebGL: isWebGL,
      isWebGL2: isWebGL2,
      rootContainer: rootContainer,
      worldLayerContainer: worldLayerContainer,
      screenHudContainer: screenHudContainer,
      fxContainer: fxContainer,
      transitionContainer: transitionContainer,
      camera: camera,
      pointer: pointerState,
      assets: assets,
      overlay: overlay,
      createTerrainBaker: createTerrainBaker,
      createFogMask: createFogMask,
      spawnFloatingHint: spawnFloatingHint,
      spawnClickBurst: spawnClickBurst,
      startCloudZoomTransition: startCloudZoomTransition,
      isTransitioning: function isTransitioning() { return !!activeTransition; },
      setCursor: function setCursor(cursorStr) {
        if (pointerState.isDragging) return;
        view.style.cursor = cursorStr || (camera.pannable ? 'grab' : 'default');
      },
      setCallbacks: function setCallbacks(cb) {
        if (!cb) return;
        if ('onPointerMove' in cb) callbacks.onPointerMove = cb.onPointerMove || null;
        if ('onPointerClick' in cb) callbacks.onPointerClick = cb.onPointerClick || null;
        if ('onPointerLeave' in cb) callbacks.onPointerLeave = cb.onPointerLeave || null;
        if ('onCameraChange' in cb) callbacks.onCameraChange = cb.onCameraChange || null;
      },
      setAutoUpdate: function setAutoUpdate(enabled) {
        autoUpdate = !!enabled;
      },
      resize: resize,
      update: update,
      step: update,
      render: function render() {
        if (!destroyed && app && app.renderer) {
          app.renderer.render(app.stage);
        }
      },
      getTime: function getTime() {
        return elapsedSec;
      },
      getDebugInfo: function getDebugInfo() {
        let glAntialias = !!appConfig.antialias;
        try {
          if (isWebGL && app && app.renderer && app.renderer.context && app.renderer.context.gl &&
              typeof app.renderer.context.gl.getContextAttributes === 'function') {
            const attrs = app.renderer.context.gl.getContextAttributes();
            if (attrs && typeof attrs.antialias === 'boolean') {
              glAntialias = attrs.antialias;
            }
          }
        } catch (_) { /* ignore */ }
        return {
          rendererType: rendererType,
          rendererName: isWebGL ? (isWebGL2 ? 'WebGL2' : 'WebGL') : 'Canvas',
          isWebGL: isWebGL,
          isWebGL2: isWebGL2,
          antialias: glAntialias,
          rendererResolution: app && app.renderer ? app.renderer.resolution : 1,
          physicalWidth: app && app.renderer ? app.renderer.width : viewW,
          physicalHeight: app && app.renderer ? app.renderer.height : viewH,
          viewW: viewW,
          viewH: viewH,
          camera: {
            x: Math.round(camera.x * 100) / 100,
            y: Math.round(camera.y * 100) / 100,
            zoom: Math.round(camera.zoom * 1000) / 1000,
            worldW: camera.worldW,
            worldH: camera.worldH,
            pannable: camera.pannable
          },
          assets: assets.getStats(),
          overlay: overlay.getStats(),
          activeHints: activeHints.length,
          activeSparks: activeSparks.length,
          bakers: trackedBakers.size,
          fogMasks: trackedFogMasks.size,
          transitioning: !!activeTransition
        };
      },
      destroy: function destroy() {
        if (destroyed) return;
        destroyed = true;

        stopLabelWindowDrag();
        view.removeEventListener('pointerdown', handlePointerDown);
        view.removeEventListener('pointermove', handlePointerMove);
        window.removeEventListener('pointerup', handlePointerUp);
        window.removeEventListener('pointercancel', handlePointerCancel);
        view.removeEventListener('pointerleave', handlePointerLeave);
        view.removeEventListener('wheel', handleWheel);

        if (app.ticker) {
          app.ticker.remove(onTickerTick);
        }

        trackedBakers.forEach(function (b) { b.destroy(); });
        trackedBakers.clear();
        trackedFogMasks.forEach(function (m) { m.destroy(); });
        trackedFogMasks.clear();

        if (overlay) {
          try { overlay.destroy(); } catch (_) { /* ignore */ }
        }
        activeSparks.length = 0;
        activeRings.length = 0;

        for (let i = 0; i < atlasBaseTextures.length; i++) {
          try { atlasBaseTextures[i].destroy(); } catch (_) { /* ignore */ }
        }
        atlasBaseTextures.length = 0;
        textures.clear();

        try {
          app.destroy(true, { children: true, texture: false, baseTexture: false });
        } catch (_) { /* ignore */ }

        if (replacedOldCanvas && o.keepOldCanvas) {
          replacedOldCanvas.style.display = '';
          replacedOldCanvas.id = canvasId;
        }
      }
    };

    return core;
  }

  window.STARFIRE_WORLD_CORE = {
    VIEW_W: VIEW_W,
    VIEW_H: VIEW_H,
    createCore: createCore,
    configurePixiCrispDefaults: configurePixiCrispDefaults,
    computeHdResolution: computeHdResolution,
    clamp: clamp,
    lerp: lerp,
    easeOutCubic: easeOutCubic,
    easeInOutCubic: easeInOutCubic,
    smoothstep: smoothstep
  };
})();
