// Starfire · Layer 0: Astronomical Orbital Planet Globe (Post-Iron Preview / Unlockable)
// Registers window.STARFIRE_WORLD_LAYERS.planet
// Uses PlanetSphereFilter from js/world/shaders.js with crisp orbital marker & smooth descent to Layer 1 (continent).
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
  const MARKER_HIT_RADIUS = 30;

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
    return { sx: sx, sy: sy, nx: nx, ny: ny, nz: nz, visible: nz > 0.06 };
  }

  // Runtime state for mounted Layer 0 instance
  let mounted = null;

  function buildCanvasFallbackGlobe(gfx, viewW, viewH, isOcean, rotY, t) {
    gfx.clear();
    const cx = viewW * 0.5;
    const cy = viewH * 0.5;
    const rad = PLANET_RADIUS * viewH;

    // Deep space background
    gfx.beginFill(0x050b18, 1);
    gfx.drawRect(0, 0, viewW, viewH);
    gfx.endFill();

    // Deterministic crisp stars
    for (let i = 0; i < 88; i++) {
      const sx = ((i * 197 + 31) % viewW);
      const sy = ((i * 113 + 53) % viewH);
      const twinkle = 0.55 + 0.45 * Math.sin(t * (1.8 + (i % 5) * 0.4) + i);
      const col = i % 3 === 0 ? 0xfef3c7 : 0xbae6fd;
      gfx.beginFill(col, twinkle * 0.85);
      gfx.drawRect(sx, sy, i % 7 === 0 ? 2 : 1, i % 7 === 0 ? 2 : 1);
      gfx.endFill();
    }

    // Outer Rayleigh blue halo
    gfx.beginFill(isOcean ? 0x22d3ee : 0x3b82f6, 0.16);
    gfx.drawCircle(cx, cy, rad + 13);
    gfx.endFill();
    gfx.beginFill(isOcean ? 0x38bdf8 : 0x60a5fa, 0.24);
    gfx.drawCircle(cx, cy, rad + 5);
    gfx.endFill();

    // Base ocean body
    gfx.beginFill(isOcean ? 0x0b2d4d : 0x103b66, 1);
    gfx.drawCircle(cx, cy, rad);
    gfx.endFill();

    // Procedural continent / reef mass projected from rotY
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
    gfx.lineStyle(2, isOcean ? 0x67e8f9 : 0x93c5fd, 0.78);
    gfx.drawCircle(cx, cy, rad);
    gfx.lineStyle(0);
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

    // Subtle astronomical equatorial / orbital reference ring (ultra-clean sci-fi telemetry feel)
    const accentHex = m.isOcean ? 0x38bdf8 : 0xfbbf24;
    const glowHex = m.isOcean ? 0x67e8f9 : 0xfef08a;

    gfx.lineStyle(1, accentHex, 0.16);
    gfx.drawEllipse(cx, cy, rPx * 1.24, rPx * 0.34);

    // Subtle tick notches on outer telemetry ring
    for (let i = 0; i < 4; i++) {
      const a = (Math.PI * 0.5) * i + 0.35;
      const rx0 = cx + Math.cos(a) * (rPx + 14);
      const ry0 = cy + Math.sin(a) * (rPx + 14);
      const rx1 = cx + Math.cos(a) * (rPx + 20);
      const ry1 = cy + Math.sin(a) * (rPx + 20);
      gfx.lineStyle(1, glowHex, 0.35);
      gfx.moveTo(Math.round(rx0), Math.round(ry0));
      gfx.lineTo(Math.round(rx1), Math.round(ry1));
    }

    if (proj.visible) {
      const mx = Math.round(proj.sx);
      const my = Math.round(proj.sy);
      const pulse = 0.5 + 0.5 * Math.sin(t * 4.2);
      const hoverBoost = m.isHoveringMarker ? 1.0 : 0.0;
      const outerR = 11 + pulse * 6 + hoverBoost * 3;
      const innerR = 5.5 + hoverBoost * 1.5;

      // Expanding orbital sonar / beacon wave
      const waveT = (t * 0.72) % 1.0;
      const waveR = 6 + waveT * 20;
      gfx.lineStyle(1.5, glowHex, (1.0 - waveT) * (0.65 + hoverBoost * 0.25));
      gfx.drawCircle(mx, my, waveR);

      // Crisp pulsing reticle ring + crosshairs
      gfx.lineStyle(1.5, accentHex, 0.85 + hoverBoost * 0.15);
      gfx.drawCircle(mx, my, outerR * 0.78);

      // Four crisp pixel reticle brackets around continent beacon
      const br = Math.round(innerR + 4);
      gfx.lineStyle(1.5, glowHex, 0.95);
      gfx.moveTo(mx - br - 3, my); gfx.lineTo(mx - br + 1, my);
      gfx.moveTo(mx + br - 1, my); gfx.lineTo(mx + br + 3, my);
      gfx.moveTo(mx, my - br - 3); gfx.lineTo(mx, my - br + 1);
      gfx.moveTo(mx, my + br - 1); gfx.lineTo(mx, my + br + 3);

      // Bright core diamond/dot
      gfx.lineStyle(0);
      gfx.beginFill(glowHex, 0.96);
      gfx.drawCircle(mx, my, 3.2 + hoverBoost * 0.8);
      gfx.endFill();
      gfx.beginFill(0xffffff, 0.95);
      gfx.drawRect(mx - 1, my - 1, 2, 2);
      gfx.endFill();

      // Leader line + sleek floating callout badge positioned cleanly to upper-right of marker
      const dirX = mx > cx + 70 ? -1 : 1;
      const elbowX = mx + dirX * 22;
      const elbowY = my - 22;
      const badgeW = Math.ceil(m.markerLabelText.width) + 14;
      const badgeH = 20;
      const badgeX = dirX > 0 ? elbowX : (elbowX - badgeW);
      const badgeY = Math.max(12, Math.min(viewH - badgeH - 12, elbowY - badgeH * 0.5));

      gfx.lineStyle(1, glowHex, 0.78);
      gfx.moveTo(mx + dirX * 6, my - 6);
      gfx.lineTo(elbowX, elbowY);

      gfx.lineStyle(1, m.isHoveringMarker ? glowHex : accentHex, m.isHoveringMarker ? 0.98 : 0.72);
      gfx.beginFill(0x091324, m.isHoveringMarker ? 0.92 : 0.78);
      gfx.drawRoundedRect(Math.round(badgeX), Math.round(badgeY), badgeW, badgeH, 4);
      gfx.endFill();

      m.markerLabelText.visible = true;
      m.markerLabelText.position.set(Math.round(badgeX + 7), Math.round(badgeY + 4));
      m.markerBadgeRect = { x: badgeX, y: badgeY, w: badgeW, h: badgeH };
    } else {
      m.markerLabelText.visible = false;
      m.markerBadgeRect = null;
    }
  }

  function tryBindContinentTexture(m, core) {
    if (!m.filter || m.boundContinentKey === m.targetContinentKey) return;
    const key = m.targetContinentKey;
    const manifest = window.STARFIRE_ASSET_PATHS || {};
    // Only fetch when registered in manifest or already cached in core.assets (prevents noisy 404s)
    if (!manifest[key] && !core.assets.hasTexture(key)) return;
    const tex = core.assets.getTexture(key);
    if (tex && tex.baseTexture && tex.baseTexture.valid) {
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
          cityIntensity: 1.05,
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

      const markerLabelText = new PIXI.Text(
        isOcean ? '主海盆 · 下潜视野 ↘' : '母陆疆域 · 降落大陆 ↘',
        {
          fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
          fontSize: 10,
          fontWeight: '700',
          fill: isOcean ? '#cffafe' : '#fef3c7'
        }
      );
      root.addChild(markerLabelText);

      // Clean astronomical header badge (top-left)
      const headerGfx = new PIXI.Graphics();
      const headerText = new PIXI.Text(
        isOcean ? '轨道天文视野 · 蔚蓝深海母星' : '轨道天文视野 · 星火母星',
        {
          fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
          fontSize: 10,
          fontWeight: '700',
          fill: isOcean ? '#bae6fd' : '#e2e8f0'
        }
      );
      const hw = Math.ceil(headerText.width) + 16;
      headerGfx.beginFill(0x081122, 0.72);
      headerGfx.lineStyle(1, isOcean ? 0x38bdf8 : 0x60a5fa, 0.45);
      headerGfx.drawRoundedRect(10, 10, hw, 20, 4);
      headerGfx.endFill();
      headerText.position.set(18, 14);
      root.addChild(headerGfx);
      root.addChild(headerText);

      // Lock notice badge when previewing pre-Iron (Eras 1-3)
      const lockBadge = new PIXI.Container();
      const lockText = new PIXI.Text('铁器时代后解锁天文全球视野', {
        fontFamily: 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif',
        fontSize: 10,
        fontWeight: '600',
        fill: '#fde68a'
      });
      const lw = Math.ceil(lockText.width) + 16;
      const lockBg = new PIXI.Graphics();
      lockBg.beginFill(0x1e1b10, 0.78);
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
        headerText: headerText,
        lockBadge: lockBadge,
        rotY: INITIAL_ROT_Y,
        time: 0,
        isHoveringMarker: false,
        descending: false,
        markerProj: null,
        markerBadgeRect: null,
        targetContinentKey: isOcean ? 'world_continent_ocean' : 'world_continent_land',
        boundContinentKey: null
      };

      tryBindContinentTexture(mounted, core);
      if (fallbackGfx) {
        buildCanvasFallbackGlobe(fallbackGfx, viewW, viewH, isOcean, mounted.rotY, 0);
      }
      drawOrbitalOverlay(mounted, 0);
    },

    unmount: function unmount(core) {
      if (!mounted) return;
      const m = mounted;
      mounted = null;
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

      const isOceanNow = detectIsOcean(state, profile);
      if (isOceanNow !== m.isOcean) {
        m.isOcean = isOceanNow;
        m.targetContinentKey = isOceanNow ? 'world_continent_ocean' : 'world_continent_land';
        m.boundContinentKey = null;
        if (m.filter) m.filter.setOcean(isOceanNow);
        m.markerLabelText.text = isOceanNow ? '主海盆 · 下潜视野 ↘' : '母陆疆域 · 降落大陆 ↘';
        m.headerText.text = isOceanNow ? '轨道天文视野 · 蔚蓝深海母星' : '轨道天文视野 · 星火母星';
      }

      if (state) {
        m.unlocked = isUnlocked(state);
        if (m.lockBadge) m.lockBadge.visible = !m.unlocked;
      }

      // Gently pause spin while user hovers the home marker for easy clicking
      const spinMul = m.isHoveringMarker ? 0.15 : 1.0;
      m.rotY += step * SPIN_SPEED * spinMul;

      if (m.filter) {
        m.filter.setTime(m.time);
        m.filter.setRotY(m.rotY);
        tryBindContinentTexture(m, core);
      } else if (m.fallbackGfx) {
        buildCanvasFallbackGlobe(m.fallbackGfx, m.viewW, m.viewH, m.isOcean, m.rotY, m.time);
      }

      drawOrbitalOverlay(m, m.time);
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
      if (mounted.lockBadge) mounted.lockBadge.visible = !mounted.unlocked;
    },

    getDebugInfo: function getDebugInfo() {
      if (!mounted) return { mounted: false, id: 'planet' };
      return {
        mounted: true,
        id: 'planet',
        isOcean: mounted.isOcean,
        unlocked: mounted.unlocked,
        hasShaderFilter: !!mounted.filter,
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
