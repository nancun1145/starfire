// Starfire · Layer 0: Astronomical Orbital Planet Globe (Post-Iron Preview / Unlockable)
// Registers window.STARFIRE_WORLD_LAYERS.planet
// Uses PlanetSphereFilter from js/world/shaders.js with seamless 360° equirectangular planet albedo,
// clean planet-occluded outer orbital arcs, crisp minimal home-continent reticle beacon,
// HiDPI DOM overlay sync (core.overlay.syncLabels) with PIXI.Text fallback, and smooth descent to Layer 1.
(function () {
  'use strict';

  window.STARFIRE_WORLD_LAYERS = window.STARFIRE_WORLD_LAYERS || {};

  const VIEW_W = 640;
  const VIEW_H = 360;
  const PLANET_RADIUS = 0.385;
  const AXIAL_TILT = 0.22;
  const MARKER_LON = 0.0;
  const MARKER_LAT = 0.34;
  // Oblique sunlit angle: sunlit right-center continent + amber twilight terminator + luminous night city lights on left
  const SUN_DIR = [0.78, 0.25, 0.44];
  const INITIAL_ROT_Y = 0.16;
  const SPIN_SPEED = 0.036; // rad/s majestic orbital rotation
  const MARKER_HIT_RADIUS = 28;

  const PLANET_ALBEDO_URLS = {
    planet_albedo_land: './assets/maps/planet_albedo_land.webp',
    planet_albedo_ocean: './assets/maps/planet_albedo_ocean.webp'
  };

  function detectIsOcean(state, profile) {
    if (profile && (profile.isAquatic || profile.isOcean)) return true;
    if (state && state.origin && state.origin.habitat === 'ocean') return true;
    if (state && state.isOcean) return true;
    return false;
  }

  function isUnlocked(state) {
    if (typeof window !== 'undefined' && window.STARFIRE_DEBUG_PLANET === true) {
      return true;
    }
    if (!state) return false;
    if (state.debugPlanetUnlocked || state.planetUnlocked) return true;
    const era = typeof state.era === 'number' ? state.era : 1;
    // Locked during Eras 1-3 (Stone / Bronze / Iron); unlocked post-Iron (era >= 4)
    return era >= 4;
  }

  function smoothstep(edge0, edge1, x) {
    if (edge1 === edge0) return x < edge0 ? 0 : 1;
    const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)));
    return t * t * (3 - 2 * t);
  }

  // Exact analytical inverse of shaders.js `invTiltAndRot(n, tilt, rotY)`
  // Projects planet-fixed spherical coordinates (lon, lat) -> view-space normal & screen (sx, sy)
  function projectLonLatToScreen(lon, lat, tilt, rotY, planetRadius, viewW, viewH) {
    const clat = Math.cos(lat);
    const snx = clat * Math.sin(lon);
    const sny = Math.sin(lat);
    const snz = clat * Math.cos(lon);

    // Step 1: t = R_y(+rotY) * sn
    const cr = Math.cos(rotY);
    const sr = Math.sin(rotY);
    const tx = snx * cr + snz * sr;
    const ty = sny;
    const tz = -snx * sr + snz * cr;

    // Step 2: n = R_x(-tilt) * t
    const ct = Math.cos(tilt);
    const st = Math.sin(tilt);
    const nx = tx;
    const ny = ty * ct - tz * st;
    const nz = ty * st + tz * ct;

    const rPx = planetRadius * viewH;
    const sx = viewW * 0.5 + nx * rPx;
    const sy = viewH * 0.5 - ny * rPx;
    return { sx: sx, sy: sy, nx: nx, ny: ny, nz: nz, visible: nz > 0.08 };
  }

  // Runtime state for mounted Layer 0 instance
  let mounted = null;

  function hasDomOverlay(core) {
    return !!(core && core.overlay && typeof core.overlay.syncLabels === 'function');
  }

  function getHeaderLabel(isOcean) {
    return isOcean ? '轨道天文视野 · 蔚蓝深海母星' : '轨道天文视野 · 星火母星';
  }

  function getBeaconLabel(isOcean) {
    return isOcean ? '主海盆 · 下潜视野 ↘' : '母陆疆域 · 降落大陆 ↘';
  }

  function getLockLabel() {
    return '铁器时代后解锁天文全球视野';
  }

  function buildCanvasFallbackGlobe(gfx, viewW, viewH, isOcean, rotY, t) {
    gfx.clear();
    const cx = viewW * 0.5;
    const cy = viewH * 0.5;
    const rad = PLANET_RADIUS * viewH;
    const starExclusion = rad * 1.18;

    // Deep space background
    gfx.beginFill(0x050b18, 1);
    gfx.drawRect(0, 0, viewW, viewH);
    gfx.endFill();

    // Deterministic clean spaced stars strictly outside atmospheric halo
    for (let i = 0; i < 64; i++) {
      const sx = ((i * 197 + 31) % viewW);
      const sy = ((i * 113 + 53) % viewH);
      if (Math.hypot(sx - cx, sy - cy) < starExclusion) continue;
      const twinkle = 0.65 + 0.35 * Math.sin(t * (1.4 + (i % 5) * 0.3) + i);
      const col = i % 3 === 0 ? (isOcean ? 0xe0f2fe : 0xfef3c7) : 0xbae6fd;
      gfx.beginFill(col, twinkle * 0.78);
      gfx.drawRect(sx, sy, 1, 1);
      gfx.endFill();
    }

    // Outer Rayleigh blue halo
    gfx.beginFill(isOcean ? 0x22d3ee : 0x3b82f6, 0.14);
    gfx.drawCircle(cx, cy, rad + 13);
    gfx.endFill();
    gfx.beginFill(isOcean ? 0x38bdf8 : 0x60a5fa, 0.22);
    gfx.drawCircle(cx, cy, rad + 5);
    gfx.endFill();

    // Base ocean body
    gfx.beginFill(isOcean ? 0x0b2d4d : 0x103b66, 1);
    gfx.drawCircle(cx, cy, rad);
    gfx.endFill();

    // Procedural continent / coral basin mass projected from rotY
    const proj = projectLonLatToScreen(MARKER_LON, MARKER_LAT, AXIAL_TILT, rotY, PLANET_RADIUS, viewW, viewH);
    if (proj.nz > -0.1) {
      const landCol = isOcean ? 0x14b8a6 : 0x4d7c3f;
      const hiCol = isOcean ? 0x2dd4bf : 0x8a7d4a;
      const scaleX = Math.max(0.25, proj.nz);
      gfx.beginFill(landCol, 0.92);
      gfx.drawEllipse(proj.sx, proj.sy, 38 * scaleX, 26);
      gfx.drawEllipse(proj.sx - 18 * scaleX, proj.sy + 14, 24 * scaleX, 16);
      gfx.endFill();
      gfx.beginFill(hiCol, 0.72);
      gfx.drawEllipse(proj.sx + 4 * scaleX, proj.sy - 5, 16 * scaleX, 10);
      gfx.endFill();
    }

    // Crescent night shadow on left limb
    gfx.beginFill(0x030712, 0.58);
    gfx.drawEllipse(cx - rad * 0.48, cy, rad * 0.52, rad * 0.98);
    gfx.endFill();

    // Rim highlight
    gfx.lineStyle(2, isOcean ? 0x67e8f9 : 0x93c5fd, 0.75);
    gfx.drawCircle(cx, cy, rad);
    gfx.lineStyle(0);
  }

  // Draws tilted outer-space orbital telemetry arcs STRICTLY BEHIND/OUTSIDE the planet sphere
  // (never cuts across the front face of the globe; cleanly occluded at rPx + 5px with soft limb fade)
  function drawOccludedOuterOrbitalArc(gfx, cx, cy, rPx, accentHex, glowHex, t) {
    const rOrb = rPx * 1.38;
    const tiltIncl = 0.27;   // elliptical foreshortening
    const rollAng = -0.22;   // aligned with planet's axial tilt
    const cosRoll = Math.cos(rollAng);
    const sinRoll = Math.sin(rollAng);
    const sinIncl = Math.sin(tiltIncl);
    const clipR = rPx + 5.0;
    const fadeR = rPx + 24.0;
    const steps = 144;

    let prev = null;
    for (let i = 0; i <= steps; i++) {
      const th = (i / steps) * Math.PI * 2;
      const ox = rOrb * Math.cos(th);
      const oz = rOrb * Math.sin(th); // oz < 0 is behind planet, oz > 0 is toward viewer
      const py0 = oz * sinIncl;

      const sx = cx + ox * cosRoll - py0 * sinRoll;
      const sy = cy + ox * sinRoll + py0 * cosRoll;
      const dist = Math.hypot(sx - cx, sy - cy);
      // Strictly clip out everything inside the planet disk (+5px atmospheric limb margin)
      const outside = dist > clipR;

      if (prev && prev.outside && outside) {
        const minDist = Math.min(prev.dist, dist);
        const limbFade = smoothstep(clipR, fadeR, minDist);
        // Slightly crisper on the rear upper-right / lower-left orbital wings
        const baseAlpha = oz < 0 ? 0.28 : 0.22;
        const alpha = baseAlpha * limbFade;
        if (alpha > 0.015) {
          gfx.lineStyle(1, accentHex, alpha);
          gfx.moveTo(prev.sx, prev.sy);
          gfx.lineTo(sx, sy);
        }
      }
      prev = { sx: sx, sy: sy, dist: dist, outside: outside };
    }

    // Subtle orbiting telemetry relay glint traveling strictly along the outer-space orbital wings
    const satTh = (t * 0.24 + 0.18) % (Math.PI * 2);
    const sox = rOrb * Math.cos(satTh);
    const soz = rOrb * Math.sin(satTh);
    const spy0 = soz * sinIncl;
    const ssx = cx + sox * cosRoll - spy0 * sinRoll;
    const ssy = cy + sox * sinRoll + spy0 * cosRoll;
    const sDist = Math.hypot(ssx - cx, ssy - cy);
    if (sDist > rPx + 14) {
      const satFade = smoothstep(rPx + 14, rPx + 28, sDist);
      gfx.lineStyle(0);
      gfx.beginFill(glowHex, 0.72 * satFade);
      gfx.drawCircle(ssx, ssy, 1.8);
      gfx.endFill();
      gfx.beginFill(0xffffff, 0.85 * satFade);
      gfx.drawRect(Math.round(ssx) - 0.5, Math.round(ssy) - 0.5, 1, 1);
      gfx.endFill();
    }
  }

  function redrawHeaderChrome(m) {
    if (!m.headerGfx || !m.headerText) return;
    const hw = Math.ceil(m.headerText.width) + 16;
    m.headerGfx.clear();
    m.headerGfx.beginFill(0x071020, 0.76);
    m.headerGfx.lineStyle(1, m.isOcean ? 0x38bdf8 : 0x60a5fa, 0.48);
    m.headerGfx.drawRoundedRect(10, 10, hw, 20, 4);
    m.headerGfx.endFill();
  }

  function syncDomOverlayLabels(m, core, badgeLayout) {
    if (!hasDomOverlay(core)) return false;

    // Hide legacy PIXI text/chrome nodes when HiDPI DOM overlay is active
    if (m.headerGfx) m.headerGfx.visible = false;
    if (m.headerText) m.headerText.visible = false;
    if (m.markerLabelText) m.markerLabelText.visible = false;
    if (m.lockBadge) m.lockBadge.visible = false;

    const beaconVisible = !!(badgeLayout && m.markerProj && m.markerProj.visible);
    const labels = [
      {
        id: 'planet_header',
        variant: 'header',
        text: getHeaderLabel(m.isOcean),
        space: 'screen',
        x: 12,
        y: 12,
        align: 'top-left',
        clampEdge: false,
        hidden: false,
        isOcean: m.isOcean,
        clickable: false
      },
      {
        id: 'planet_beacon',
        variant: 'beacon',
        text: getBeaconLabel(m.isOcean),
        space: 'screen',
        x: beaconVisible ? badgeLayout.anchorX : -999,
        y: beaconVisible ? badgeLayout.anchorY : -999,
        align: badgeLayout && badgeLayout.dirX < 0 ? 'right' : 'left',
        clampEdge: false,
        hidden: !beaconVisible,
        isOcean: m.isOcean,
        clickable: true,
        hovered: !!m.isHoveringMarker,
        onClick: function () {
          triggerOrbitalDescent(m, core, m.lastState, m.lastProfile);
        },
        onHover: function (hov) {
          m.isHoveringMarker = !!hov;
          if (core && typeof core.setCursor === 'function') {
            core.setCursor(hov ? 'pointer' : 'default');
          }
        }
      },
      {
        id: 'planet_lock',
        variant: 'lock',
        text: getLockLabel(),
        space: 'screen',
        x: 12,
        y: m.viewH - 12,
        align: 'bottom-left',
        clampEdge: false,
        hidden: !!m.unlocked,
        isOcean: m.isOcean,
        clickable: false
      }
    ];

    core.overlay.syncLabels(labels);
    return true;
  }

  function drawOrbitalOverlay(m, t) {
    const viewW = m.viewW;
    const viewH = m.viewH;
    const cx = viewW * 0.5;
    const cy = viewH * 0.5;
    const rPx = PLANET_RADIUS * viewH;

    const proj = projectLonLatToScreen(MARKER_LON, MARKER_LAT, AXIAL_TILT, m.rotY, PLANET_RADIUS, viewW, viewH);
    m.markerProj = proj;

    const gfx = m.overlayGfx;
    gfx.clear();

    const accentHex = m.isOcean ? 0x38bdf8 : 0xfbbf24;
    const glowHex = m.isOcean ? 0x67e8f9 : 0xfef08a;

    // Subtle outer-space orbital arc strictly behind/outside the planet sphere (zero front-crossing ellipse!)
    drawOccludedOuterOrbitalArc(gfx, cx, cy, rPx, accentHex, glowHex, t);

    const domMode = hasDomOverlay(m.core);
    let badgeLayout = null;

    if (proj.visible) {
      const mx = Math.round(proj.sx);
      const my = Math.round(proj.sy);
      const pulse = 0.5 + 0.5 * Math.sin(t * 3.8);
      const hoverBoost = m.isHoveringMarker ? 1.0 : 0.0;
      const ringR = 7.5 + pulse * 2.4 + hoverBoost * 2.0;

      // Soft expanding orbital beacon ripple
      const waveT = (t * 0.65) % 1.0;
      const waveR = 5 + waveT * 15;
      gfx.lineStyle(1, glowHex, (1.0 - waveT) * (0.58 + hoverBoost * 0.25));
      gfx.drawCircle(mx, my, waveR);

      // Crisp minimal pulsing reticle ring
      gfx.lineStyle(1.25, accentHex, 0.86 + hoverBoost * 0.14);
      gfx.drawCircle(mx, my, ringR);

      // Four tiny razor-crisp crosshair ticks
      const tIn = Math.round(ringR + 1.5);
      const tOut = tIn + 3;
      gfx.lineStyle(1, glowHex, 0.92);
      gfx.moveTo(mx - tOut, my); gfx.lineTo(mx - tIn, my);
      gfx.moveTo(mx + tIn, my);  gfx.lineTo(mx + tOut, my);
      gfx.moveTo(mx, my - tOut); gfx.lineTo(mx, my - tIn);
      gfx.moveTo(mx, my + tIn);  gfx.lineTo(mx, my + tOut);

      // Pinpoint luminous core
      gfx.lineStyle(0);
      gfx.beginFill(glowHex, 0.96);
      gfx.drawCircle(mx, my, 2.4 + hoverBoost * 0.6);
      gfx.endFill();
      gfx.beginFill(0xffffff, 0.98);
      gfx.drawRect(mx - 0.5, my - 0.5, 1, 1);
      gfx.endFill();

      // Leader line to floating callout badge positioned cleanly to upper-right (or upper-left near right limb)
      const dirX = mx > cx + 72 ? -1 : 1;
      const elbowX = mx + dirX * 20;
      const elbowY = my - 20;
      const badgeW = Math.ceil(m.markerLabelText.width) + 14;
      const badgeH = 20;
      const badgeX = dirX > 0 ? elbowX : (elbowX - badgeW);
      const badgeY = Math.max(12, Math.min(viewH - badgeH - 12, elbowY - badgeH * 0.5));

      gfx.lineStyle(1, glowHex, 0.72);
      gfx.moveTo(mx + dirX * 6, my - 6);
      gfx.lineTo(elbowX, Math.round(badgeY + badgeH * 0.5));

      badgeLayout = {
        dirX: dirX,
        anchorX: Math.round(elbowX),
        anchorY: Math.round(badgeY + badgeH * 0.5),
        x: badgeX,
        y: badgeY,
        w: badgeW,
        h: badgeH
      };
      m.markerBadgeRect = { x: badgeX, y: badgeY, w: badgeW, h: badgeH };

      if (!domMode) {
        gfx.lineStyle(1, m.isHoveringMarker ? glowHex : accentHex, m.isHoveringMarker ? 0.98 : 0.72);
        gfx.beginFill(0x071020, m.isHoveringMarker ? 0.92 : 0.80);
        gfx.drawRoundedRect(Math.round(badgeX), Math.round(badgeY), badgeW, badgeH, 4);
        gfx.endFill();

        m.markerLabelText.visible = true;
        m.markerLabelText.position.set(Math.round(badgeX + 7), Math.round(badgeY + 4));
      }
    } else {
      if (m.markerLabelText) m.markerLabelText.visible = false;
      m.markerBadgeRect = null;
    }

    if (domMode) {
      syncDomOverlayLabels(m, m.core, badgeLayout);
    } else {
      if (m.headerGfx) m.headerGfx.visible = true;
      if (m.headerText) m.headerText.visible = true;
      if (m.lockBadge) m.lockBadge.visible = !m.unlocked;
    }
  }

  function tryBindPlanetAlbedoTexture(m, core) {
    if (!m.filter || m.boundContinentKey === m.targetContinentKey) return;
    const key = m.targetContinentKey;
    const manifest = window.STARFIRE_ASSET_PATHS || {};
    const directUrl = PLANET_ALBEDO_URLS[key] || ('./assets/maps/' + key + '.webp');

    // Prefer manifest/cached key when available, otherwise load directly via URL fallback
    let tex = null;
    if (manifest[key] || core.assets.hasTexture(key)) {
      tex = core.assets.getTexture(key);
    } else {
      tex = core.assets.getTexture(directUrl);
    }

    if (tex && tex.baseTexture && tex.baseTexture.valid) {
      const PIXI = core.PIXI || window.PIXI;
      // 1024x512 is exact Power-of-Two: LINEAR + REPEAT eliminates minification shimmer & 180° wrap seams
      if (PIXI && PIXI.SCALE_MODES) {
        tex.baseTexture.scaleMode = PIXI.SCALE_MODES.LINEAR;
      }
      if (PIXI && PIXI.WRAP_MODES) {
        tex.baseTexture.wrapMode = PIXI.WRAP_MODES.REPEAT;
      }
      if (typeof tex.baseTexture.update === 'function') {
        try { tex.baseTexture.update(); } catch (_) { /* ignore */ }
      }
      m.filter.setContinentTexture(tex);
      m.boundContinentKey = key;
    }
  }

  function hitTestMarker(m, sx, sy) {
    if (!m || !m.markerProj || !m.markerProj.visible) return false;
    const dist = Math.hypot(sx - m.markerProj.sx, sy - m.markerProj.sy);
    if (dist <= MARKER_HIT_RADIUS) return true;
    const r = m.markerBadgeRect;
    if (r && sx >= r.x && sx <= r.x + r.w && sy >= r.y && sy <= r.y + r.h) return true;
    return false;
  }

  function triggerOrbitalDescent(m, core, state, profile) {
    if (!m || m.descending) return;
    m.descending = true;

    const accent = m.isOcean ? '#67e8f9' : '#fde68a';
    const burstCol = m.isOcean ? 0x38bdf8 : 0xfbbf24;
    const sx = m.markerProj && m.markerProj.visible ? m.markerProj.sx : m.viewW * 0.5;
    const sy = m.markerProj && m.markerProj.visible ? m.markerProj.sy : m.viewH * 0.5;

    core.spawnClickBurst(sx, sy, burstCol, 14, false);
    core.spawnFloatingHint(
      m.isOcean ? '下潜海盆轨道 ↘' : '降落母陆轨道 ↘',
      sx,
      sy - 14,
      accent,
      false
    );

    core.startCloudZoomTransition('in', function () {
      m.descending = false;
      const worldApi = window.STARFIRE_WORLD || window.STARFIRE_CIV_SCENE;
      if (worldApi && typeof worldApi.setLayer === 'function') {
        worldApi.setLayer('continent');
      }
    }, { isOcean: m.isOcean, duration: 0.45 });
  }

  const planetLayer = {
    id: 'planet',
    worldW: VIEW_W,
    worldH: VIEW_H,
    pannable: false,
    isUnlocked: isUnlocked,

    mount: function mount(core, container, subId, state, profile) {
      this.unmount(core);

      const PIXI = core.PIXI || window.PIXI;
      const viewW = core.VIEW_W || VIEW_W;
      const viewH = core.VIEW_H || VIEW_H;
      const isOcean = detectIsOcean(state, profile);
      const unlocked = isUnlocked(state);

      core.camera.configure({
        worldW: viewW,
        worldH: viewH,
        pannable: false,
        minZoom: 1.0,
        maxZoom: 1.0,
        startX: viewW * 0.5,
        startY: viewH * 0.5,
        startZoom: 1.0
      });

      const root = new PIXI.Container();
      root.name = 'layer0_planet_root';

      let filter = null;
      let bgSprite = null;
      let fallbackGfx = null;

      const shaders = window.STARFIRE_WORLD_SHADERS;
      if (core.isWebGL && shaders && typeof shaders.createPlanetSphereFilter === 'function') {
        filter = shaders.createPlanetSphereFilter({
          renderer: core.renderer,
          time: 0,
          rotY: INITIAL_ROT_Y,
          tilt: AXIAL_TILT,
          sunDir: SUN_DIR,
          isOcean: isOcean,
          planetRadius: PLANET_RADIUS,
          cityIntensity: 1.12,
          markerLonLat: [MARKER_LON, MARKER_LAT]
        });
      }

      if (filter) {
        bgSprite = new PIXI.Sprite(PIXI.Texture.WHITE);
        bgSprite.width = viewW;
        bgSprite.height = viewH;
        bgSprite.filterArea = new PIXI.Rectangle(0, 0, viewW, viewH);
        bgSprite.filters = [filter];
        root.addChild(bgSprite);
      } else {
        fallbackGfx = new PIXI.Graphics();
        root.addChild(fallbackGfx);
      }

      const overlayGfx = new PIXI.Graphics();
      root.addChild(overlayGfx);

      const textRes = Math.min(2, (typeof window !== 'undefined' && window.devicePixelRatio) || 2);

      const markerLabelText = new PIXI.Text(
        getBeaconLabel(isOcean),
        {
          fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
          fontSize: 10,
          fontWeight: '700',
          fill: isOcean ? '#cffafe' : '#fef3c7'
        }
      );
      markerLabelText.resolution = textRes;
      root.addChild(markerLabelText);

      // Clean astronomical header badge (top-left) — automatically hidden when HiDPI DOM overlay is active
      const headerGfx = new PIXI.Graphics();
      const headerText = new PIXI.Text(
        getHeaderLabel(isOcean),
        {
          fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
          fontSize: 10,
          fontWeight: '700',
          fill: isOcean ? '#bae6fd' : '#e2e8f0'
        }
      );
      headerText.resolution = textRes;
      headerText.position.set(18, 14);
      root.addChild(headerGfx);
      root.addChild(headerText);

      // Lock notice badge when previewing pre-Iron (Eras 1-3)
      const lockBadge = new PIXI.Container();
      const lockText = new PIXI.Text(getLockLabel(), {
        fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
        fontSize: 10,
        fontWeight: '600',
        fill: '#fde68a'
      });
      lockText.resolution = textRes;
      const lw = Math.ceil(lockText.width) + 16;
      const lockBg = new PIXI.Graphics();
      lockBg.beginFill(0x1e1b10, 0.80);
      lockBg.lineStyle(1, 0xf59e0b, 0.65);
      lockBg.drawRoundedRect(0, 0, lw, 20, 4);
      lockBg.endFill();
      lockText.position.set(8, 4);
      lockBadge.addChild(lockBg);
      lockBadge.addChild(lockText);
      lockBadge.position.set(10, viewH - 30);
      lockBadge.visible = !unlocked;
      root.addChild(lockBadge);

      container.addChild(root);

      mounted = {
        core: core,
        container: container,
        root: root,
        viewW: viewW,
        viewH: viewH,
        isOcean: isOcean,
        unlocked: unlocked,
        filter: filter,
        bgSprite: bgSprite,
        fallbackGfx: fallbackGfx,
        overlayGfx: overlayGfx,
        markerLabelText: markerLabelText,
        headerGfx: headerGfx,
        headerText: headerText,
        lockBadge: lockBadge,
        lastState: state || null,
        lastProfile: profile || null,
        rotY: INITIAL_ROT_Y,
        time: 0,
        isHoveringMarker: false,
        descending: false,
        markerProj: null,
        markerBadgeRect: null,
        targetContinentKey: isOcean ? 'planet_albedo_ocean' : 'planet_albedo_land',
        boundContinentKey: null
      };

      redrawHeaderChrome(mounted);
      tryBindPlanetAlbedoTexture(mounted, core);
      if (fallbackGfx) {
        buildCanvasFallbackGlobe(fallbackGfx, viewW, viewH, isOcean, mounted.rotY, 0);
      }
      drawOrbitalOverlay(mounted, 0);
    },

    unmount: function unmount(core) {
      if (!mounted) return;
      const m = mounted;
      mounted = null;
      if (hasDomOverlay(core || m.core)) {
        try { (core || m.core).overlay.syncLabels([]); } catch (_) { /* ignore */ }
      }
      if (m.bgSprite) {
        m.bgSprite.filters = null;
      }
      if (m.root) {
        if (m.root.parent) m.root.parent.removeChild(m.root);
        try {
          m.root.destroy({ children: true, texture: false, baseTexture: false });
        } catch (_) { /* ignore */ }
      }
      if (core && typeof core.setCursor === 'function') {
        core.setCursor('default');
      }
    },

    update: function update(core, dt, t, state, profile) {
      if (!mounted) return;
      const m = mounted;
      const step = Math.max(0, Math.min(0.1, dt || 0));
      m.time = typeof t === 'number' && isFinite(t) ? t : (m.time + step);
      m.lastState = state || m.lastState;
      m.lastProfile = profile || m.lastProfile;

      const isOceanNow = detectIsOcean(state, profile);
      if (isOceanNow !== m.isOcean) {
        m.isOcean = isOceanNow;
        m.targetContinentKey = isOceanNow ? 'planet_albedo_ocean' : 'planet_albedo_land';
        m.boundContinentKey = null;
        if (m.filter) {
          m.filter.setOcean(isOceanNow);
          m.filter.setContinentTexture(null);
        }
        m.markerLabelText.text = getBeaconLabel(isOceanNow);
        m.markerLabelText.style.fill = isOceanNow ? '#cffafe' : '#fef3c7';
        m.headerText.text = getHeaderLabel(isOceanNow);
        m.headerText.style.fill = isOceanNow ? '#bae6fd' : '#e2e8f0';
        redrawHeaderChrome(m);
      }

      if (state) {
        m.unlocked = isUnlocked(state);
        if (m.lockBadge && !hasDomOverlay(core)) {
          m.lockBadge.visible = !m.unlocked;
        }
      }

      // Gently slow spin while hovering the home beacon for effortless clicking
      const spinMul = m.isHoveringMarker ? 0.15 : 1.0;
      m.rotY += step * SPIN_SPEED * spinMul;

      if (m.filter) {
        m.filter.setTime(m.time);
        m.filter.setRotY(m.rotY);
        tryBindPlanetAlbedoTexture(m, core);
      } else if (m.fallbackGfx) {
        buildCanvasFallbackGlobe(m.fallbackGfx, m.viewW, m.viewH, m.isOcean, m.rotY, m.time);
      }

      drawOrbitalOverlay(m, m.time);
    },

    setRotY: function setRotY(rad) {
      if (!mounted || typeof rad !== 'number' || !isFinite(rad)) return;
      mounted.rotY = rad;
      if (mounted.filter) {
        mounted.filter.setRotY(mounted.rotY);
      } else if (mounted.fallbackGfx) {
        buildCanvasFallbackGlobe(mounted.fallbackGfx, mounted.viewW, mounted.viewH, mounted.isOcean, mounted.rotY, mounted.time);
      }
      drawOrbitalOverlay(mounted, mounted.time);
    },

    onPointerMove: function onPointerMove(core, wx, wy, sx, sy) {
      if (!mounted) return null;
      const hit = hitTestMarker(mounted, sx, sy);
      mounted.isHoveringMarker = hit;
      if (hit) {
        core.setCursor('pointer');
        return {
          id: 'home_continent',
          label: mounted.isOcean ? '主海盆 · 蔚蓝母星' : '母陆疆域 · 星火母星',
          hint: mounted.isOcean ? '点击下潜进入海盆大陆视野' : '点击降落进入大陆疆域视野',
          cursor: 'pointer',
          sx: mounted.markerProj.sx,
          sy: mounted.markerProj.sy
        };
      }
      core.setCursor('default');
      return null;
    },

    onPointerClick: function onPointerClick(core, wx, wy, sx, sy, state, profile) {
      if (!mounted) return false;
      if (hitTestMarker(mounted, sx, sy)) {
        triggerOrbitalDescent(mounted, core, state, profile);
        return {
          handled: true,
          action: 'enter_continent',
          layer: 'continent'
        };
      }
      // Clicking elsewhere on the globe smoothly brings the home continent back toward the front
      const cx = mounted.viewW * 0.5;
      const cy = mounted.viewH * 0.5;
      const rPx = PLANET_RADIUS * mounted.viewH;
      if (Math.hypot(sx - cx, sy - cy) <= rPx) {
        mounted.rotY = INITIAL_ROT_Y;
        core.spawnClickBurst(sx, sy, mounted.isOcean ? 0x38bdf8 : 0x93c5fd, 8, false);
        return { handled: true, action: 'focus_home_continent' };
      }
      return false;
    },

    onEraTransition: function onEraTransition(core, newEra) {
      if (!mounted) return;
      mounted.unlocked = newEra >= 4 || (typeof window !== 'undefined' && window.STARFIRE_DEBUG_PLANET === true);
      if (mounted.lockBadge && !hasDomOverlay(core || mounted.core)) {
        mounted.lockBadge.visible = !mounted.unlocked;
      }
      drawOrbitalOverlay(mounted, mounted.time);
    },

    getDebugInfo: function getDebugInfo() {
      if (!mounted) return { mounted: false, id: 'planet' };
      return {
        mounted: true,
        id: 'planet',
        isOcean: mounted.isOcean,
        unlocked: mounted.unlocked,
        hasShaderFilter: !!mounted.filter,
        hasDomOverlay: hasDomOverlay(mounted.core),
        targetContinentKey: mounted.targetContinentKey,
        boundContinentKey: mounted.boundContinentKey,
        rotY: Math.round(mounted.rotY * 1000) / 1000,
        markerProj: mounted.markerProj ? {
          sx: Math.round(mounted.markerProj.sx * 10) / 10,
          sy: Math.round(mounted.markerProj.sy * 10) / 10,
          nz: Math.round(mounted.markerProj.nz * 1000) / 1000,
          visible: mounted.markerProj.visible
        } : null
      };
    }
  };

  window.STARFIRE_WORLD_LAYERS.planet = planetLayer;
})();
