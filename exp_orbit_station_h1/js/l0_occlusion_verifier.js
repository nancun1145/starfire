// Starfire Experiment H1: L0 Planet Analytic Sphere Occlusion Verifier
// Exposes window.H1L0OcclusionVerifier
// Directly mounts the repository's UNMODIFIED js/vendor/pixi-legacy.min.js and
// js/world/shaders.js (STARFIRE_WORLD_SHADERS.createPlanetSphereFilter) with
// assets/maps/planet_albedo_land.webp & planet_albedo_ocean.webp.
// Uses autoStart:false (zero internal RAF loops) and renders deterministically via renderAtTime(tSec).
(function () {
  'use strict';

  const PLANET_RADIUS = 0.385;
  const AXIAL_TILT = 0.22;
  const INITIAL_ROT_Y = 0.16;
  const SPIN_SPEED = 0.036;
  const MARKER_LON = 0.0;
  const MARKER_LAT = 0.34;
  const DEFAULT_SUN_DIR = [0.78, 0.25, 0.44];
  const RELIGHT_SUN_DIR = [-0.80, 0.26, -0.44];

  // Exact analytical inverse of js/world/shaders.js invTiltAndRot (matches js/world/layer0_planet.js)
  function projectLonLatToScreen(lon, lat, tilt, rotY, planetRadius, viewW, viewH) {
    const clat = Math.cos(lat);
    const snx = clat * Math.sin(lon);
    const sny = Math.sin(lat);
    const snz = clat * Math.cos(lon);

    const cr = Math.cos(rotY);
    const sr = Math.sin(rotY);
    const tx = snx * cr + snz * sr;
    const ty = sny;
    const tz = -snx * sr + snz * cr;

    const ct = Math.cos(tilt);
    const st = Math.sin(tilt);
    const nx = tx;
    const ny = ty * ct - tz * st;
    const nz = ty * st + tz * ct;

    const rPx = planetRadius * viewH;
    const sx = viewW * 0.5 + nx * rPx;
    const sy = viewH * 0.5 - ny * rPx;
    return { sx, sy, nx, ny, nz, visible: nz > 0.08 };
  }

  function loadPixiTextureFromUrl(url) {
    return new Promise((resolve) => {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = () => {
        try {
          const tex = window.PIXI.Texture.from(img);
          if (tex && tex.baseTexture) {
            tex.baseTexture.wrapMode = window.PIXI.WRAP_MODES.REPEAT;
          }
          resolve(tex);
        } catch (_) {
          resolve(null);
        }
      };
      img.onerror = () => resolve(null);
      img.src = url;
    });
  }

  class H1L0OcclusionVerifier {
    constructor(hostElement, opts) {
      this.host = hostElement;
      const o = opts || {};
      this.width = o.width || 1280;
      this.height = o.height || 720;
      this.disposed = false;
      this.ready = false;

      this.state = {
        habitat: o.habitat || 'land',
        occlusionEnabled: o.occlusionEnabled !== undefined ? !!o.occlusionEnabled : true,
        relightSun: false,
        time: 0.0
      };

      this.textures = { land: null, ocean: null };
      this.app = null;
      this.filter = null;
      this.bgSprite = null;
      this.overlayGfx = null;
      this.beaconText = null;
      this.stationText = null;
      this.bannerText = null;
      this.lastTelemetry = {
        rotY: INITIAL_ROT_Y,
        stationOccluded: false,
        stationZNorm: 0,
        sphereZNorm: 0,
        clearanceRatio: 0.42
      };

      this._initPixi();
    }

    _initPixi() {
      if (!window.PIXI || !window.STARFIRE_WORLD_SHADERS) {
        throw new Error('PIXI or STARFIRE_WORLD_SHADERS not loaded before H1L0OcclusionVerifier');
      }

      // Strictly autoStart:false & sharedTicker:false -> ZERO leaked internal Pixi RAF loops!
      this.app = new window.PIXI.Application({
        width: this.width,
        height: this.height,
        backgroundColor: 0x050914,
        antialias: true,
        autoDensity: false,
        resolution: 1,
        autoStart: false,
        sharedTicker: false,
        preserveDrawingBuffer: true
      });
      if (this.app.ticker) {
        this.app.ticker.autoStart = false;
        this.app.ticker.stop();
      }

      this.app.view.className = 'h1-l0-canvas';
      this.app.view.style.width = '100%';
      this.app.view.style.height = '100%';
      this.app.view.style.display = 'block';
      this.host.innerHTML = '';
      this.host.appendChild(this.app.view);

      // Directly invoke the project's UNMODIFIED PlanetSphereFilter factory from js/world/shaders.js!
      this.filter = window.STARFIRE_WORLD_SHADERS.createPlanetSphereFilter({
        renderer: this.app.renderer,
        resolution: 1,
        time: 0,
        rotY: INITIAL_ROT_Y,
        tilt: AXIAL_TILT,
        sunDir: DEFAULT_SUN_DIR,
        isOcean: this.state.habitat === 'ocean',
        planetRadius: PLANET_RADIUS,
        cityIntensity: 1.12,
        markerLonLat: [MARKER_LON, MARKER_LAT]
      });

      this.bgSprite = new window.PIXI.Sprite(window.PIXI.Texture.WHITE);
      this.bgSprite.width = this.width;
      this.bgSprite.height = this.height;
      this.bgSprite.filterArea = new window.PIXI.Rectangle(0, 0, this.width, this.height);
      if (this.filter) {
        this.bgSprite.filters = [this.filter];
      }
      this.app.stage.addChild(this.bgSprite);

      this.overlayGfx = new window.PIXI.Graphics();
      this.app.stage.addChild(this.overlayGfx);

      const fontFamily = 'system-ui, "PingFang SC", "Microsoft YaHei", sans-serif';
      this.beaconText = new window.PIXI.Text('母陆标记（非电梯锚点）', {
        fontFamily,
        fontSize: 13,
        fontWeight: '600',
        fill: '#fde68a',
        stroke: '#070c17',
        strokeThickness: 3
      });
      this.app.stage.addChild(this.beaconText);

      this.stationText = new window.PIXI.Text('星火一号轨道站', {
        fontFamily,
        fontSize: 13,
        fontWeight: '700',
        fill: '#e2e8f0',
        stroke: '#070c17',
        strokeThickness: 3
      });
      this.app.stage.addChild(this.stationText);

      this.bannerText = new window.PIXI.Text('', {
        fontFamily,
        fontSize: 14,
        fontWeight: '600',
        fill: '#cbd5e1',
        stroke: '#070c17',
        strokeThickness: 3
      });
      this.bannerText.position.set(22, this.height - 40);
      this.app.stage.addChild(this.bannerText);
    }

    async init() {
      if (this.disposed) return;
      const [landTex, oceanTex] = await Promise.all([
        loadPixiTextureFromUrl('../assets/maps/planet_albedo_land.webp'),
        loadPixiTextureFromUrl('../assets/maps/planet_albedo_ocean.webp')
      ]);
      if (this.disposed) {
        if (landTex) landTex.destroy(true);
        if (oceanTex) oceanTex.destroy(true);
        return;
      }
      this.textures.land = landTex;
      this.textures.ocean = oceanTex;
      this.ready = true;
      this._syncHabitatTexture();
      this.renderAtTime(this.state.time);
    }

    _syncHabitatTexture() {
      if (!this.filter || this.disposed) return;
      const isOcean = this.state.habitat === 'ocean';
      this.filter.setOcean(isOcean);
      const tex = isOcean ? this.textures.ocean : this.textures.land;
      this.filter.setContinentTexture(tex);
      if (this.beaconText) {
        this.beaconText.text = isOcean ? '主海盆标记（非电梯锚点）' : '母陆标记（非电梯锚点）';
        this.beaconText.style.fill = isOcean ? '#a5f3fc' : '#fde68a';
      }
    }

    setState(patch) {
      if (!patch || this.disposed) return;
      const prevHab = this.state.habitat;
      Object.assign(this.state, patch);
      if (this.state.habitat !== prevHab) {
        this._syncHabitatTexture();
      }
    }

    setResolution(w, h) {
      if (this.disposed || !this.app) return;
      const rw = Math.max(320, Math.round(w));
      const rh = Math.max(180, Math.round(h));
      if (rw === this.width && rh === this.height) return;
      this.width = rw;
      this.height = rh;
      this.app.renderer.resize(rw, rh);
      if (this.bgSprite) {
        this.bgSprite.width = rw;
        this.bgSprite.height = rh;
        this.bgSprite.filterArea = new window.PIXI.Rectangle(0, 0, rw, rh);
      }
      if (this.bannerText) {
        this.bannerText.position.set(22, rh - 40);
      }
      if (this.ready) {
        this.renderAtTime(this.state.time);
      }
    }

    // Evaluate 3D circular orbital coordinate around L0 sphere & exact analytical sphere-depth test
    _evalOrbitPoint(theta, cx, cy, rPx) {
      const rOrb = rPx * 1.42; // Strictly outside planet radius (0.42 R clearance -> zero intersection!)
      const incl = 0.4538;     // 26 deg orbital inclination
      const roll = -AXIAL_TILT;

      const x0 = rOrb * Math.cos(theta);
      const z0 = rOrb * Math.sin(theta); // > 0 front hemisphere, < 0 far hemisphere

      const x1 = x0;
      const y1 = -z0 * Math.sin(incl);
      const z1 = z0 * Math.cos(incl);

      const cr = Math.cos(roll);
      const sr = Math.sin(roll);
      const px = x1 * cr - y1 * sr;
      const py = x1 * sr + y1 * cr;
      const pz = z1;

      const sx = cx + px;
      const sy = cy - py;
      const r2 = px * px + py * py;
      const R2 = rPx * rPx;
      const insideDisk = r2 < R2;
      const zSphere = insideDisk ? Math.sqrt(Math.max(0, R2 - r2)) : -Infinity;
      const occludedBySphere = insideDisk && (pz < zSphere);

      return {
        sx,
        sy,
        px,
        py,
        pz,
        rOrb,
        insideDisk,
        zSphere,
        occludedBySphere
      };
    }

    renderAtTime(tSec) {
      if (this.disposed || !this.app) return;
      const t = (typeof tSec === 'number' && isFinite(tSec)) ? tSec : this.state.time;
      this.state.time = t;

      const rotY = INITIAL_ROT_Y + t * SPIN_SPEED;
      const sunDir = this.state.relightSun ? RELIGHT_SUN_DIR : DEFAULT_SUN_DIR;
      if (this.filter) {
        this.filter.setTime(t);
        this.filter.setRotY(rotY);
        if (this.filter.uniforms && this.filter.uniforms.uSunDir) {
          this.filter.uniforms.uSunDir[0] = sunDir[0];
          this.filter.uniforms.uSunDir[1] = sunDir[1];
          this.filter.uniforms.uSunDir[2] = sunDir[2];
        }
      }

      const w = this.width;
      const h = this.height;
      const cx = w * 0.5;
      const cy = h * 0.5;
      const rPx = PLANET_RADIUS * h;
      const isOcean = this.state.habitat === 'ocean';
      const occOn = !!this.state.occlusionEnabled;

      const gfx = this.overlayGfx;
      gfx.clear();

      // 1. Read-only Home Continent / Main Ocean Basin Marker from layer0_planet.js math
      const beacon = projectLonLatToScreen(MARKER_LON, MARKER_LAT, AXIAL_TILT, rotY, PLANET_RADIUS, w, h);
      if (beacon.visible) {
        const bx = beacon.sx;
        const by = beacon.sy;
        const pulse = 0.5 + 0.5 * Math.sin(t * 3.6);
        const beaconHex = isOcean ? 0x38bdf8 : 0xfbbf24;
        gfx.lineStyle(1.4, beaconHex, 0.85);
        gfx.drawCircle(bx, by, 7.5 + pulse * 2.2);
        gfx.lineStyle(0);
        gfx.beginFill(beaconHex, 0.95);
        gfx.drawCircle(bx, by, 2.5);
        gfx.endFill();

        // Crisp leader line to read-only label
        gfx.lineStyle(1, beaconHex, 0.55);
        gfx.moveTo(bx + 10, by - 4);
        gfx.lineTo(bx + 26, by - 14);
        this.beaconText.visible = true;
        this.beaconText.position.set(bx + 30, by - 22);
      } else {
        this.beaconText.visible = false;
      }

      // 2. 3D Orbital Trajectory Ring around L0 Sphere (comparing Naive Overlay vs Analytic Sphere Occlusion!)
      const steps = 180;
      const frontHex = isOcean ? 0x67e8f9 : 0x93c5fd;
      const rearNaiveHex = 0xf97316; // Warning orange-red for erroneously visible occluded far hemisphere!
      let prev = null;
      for (let i = 0; i <= steps; i++) {
        const th = (i / steps) * Math.PI * 2;
        const pt = this._evalOrbitPoint(th, cx, cy, rPx);
        if (prev) {
          const bothOccluded = prev.occludedBySphere && pt.occludedBySphere;
          const anyOccluded = prev.occludedBySphere || pt.occludedBySphere;
          if (occOn) {
            // H1 Analytic Sphere Occlusion: strictly hide segments behind planet front hemisphere!
            if (!anyOccluded) {
              const isFront = pt.pz >= 0;
              gfx.lineStyle(isFront ? 2.0 : 1.3, frontHex, isFront ? 0.78 : 0.36);
              gfx.moveTo(prev.sx, prev.sy);
              gfx.lineTo(pt.sx, pt.sy);
            }
          } else {
            // Naive Overlay (NO Sphere Depth): erroneously draws far-side arc right across the planet!
            if (bothOccluded) {
              gfx.lineStyle(2.0, rearNaiveHex, 0.72);
            } else {
              gfx.lineStyle(pt.pz >= 0 ? 2.0 : 1.4, frontHex, pt.pz >= 0 ? 0.78 : 0.42);
            }
            gfx.moveTo(prev.sx, prev.sy);
            gfx.lineTo(pt.sx, pt.sy);
          }
        }
        prev = pt;
      }

      // 3. Orbiting Station Marker (completes 1 full 360-deg orbit per 10.0s loop)
      // At t = 2.5s -> front hemisphere crossing; at t = 7.5s -> directly behind occluded far hemisphere!
      const stationTheta = ((t % 10.0) / 10.0) * Math.PI * 2.0;
      const st = this._evalOrbitPoint(stationTheta, cx, cy, rPx);

      const stationHidden = occOn && st.occludedBySphere;
      if (!stationHidden) {
        const errOverlay = !occOn && st.occludedBySphere;
        const ringCol = errOverlay ? 0xfb923c : 0xe2e8f0;
        const accentCol = errOverlay ? 0xef4444 : 0xd4a348;

        // Crisp hard-sci-fi miniature ring station silhouette (axial hub + spinning habitat ring)
        gfx.lineStyle(2.2, ringCol, 0.95);
        gfx.drawCircle(st.sx, st.sy, 8.5);
        gfx.lineStyle(2.0, accentCol, 0.95);
        gfx.moveTo(st.sx - 12.5, st.sy - 3.5);
        gfx.lineTo(st.sx + 12.5, st.sy + 3.5);
        gfx.lineStyle(0);
        gfx.beginFill(0xffffff, 0.95);
        gfx.drawCircle(st.sx, st.sy, 2.6);
        gfx.endFill();

        if (errOverlay) {
          // Highlight the naive-overlay bug with an explicit warning ring
          gfx.lineStyle(1.4, 0xef4444, 0.9);
          gfx.drawCircle(st.sx, st.sy, 15.0);
        }

        this.stationText.visible = true;
        this.stationText.text = errOverlay
          ? '星火一号 [未做球体遮挡：背面穿帮]'
          : (st.pz >= 0 ? '星火一号轨道站（近侧可见）' : '星火一号轨道站（星盘外侧）');
        this.stationText.style.fill = errOverlay ? '#fca5a5' : '#f1f5f9';
        this.stationText.position.set(st.sx + 16, st.sy - 10);
      } else {
        this.stationText.visible = false;
      }

      // Bottom-left compact L0 analytic depth status bar
      const zStNorm = (st.pz / rPx).toFixed(2);
      const zSpNorm = st.insideDisk ? (st.zSphere / rPx).toFixed(2) : '外侧';
      if (occOn) {
        this.bannerText.text = stationHidden
          ? `L0 解析球体深度遮挡 [已启用] · 轨道站位于背面 (z=${zStNorm}R < z_sphere=${zSpNorm}R) → 已精确隐藏 · 零穿星`
          : `L0 解析球体深度遮挡 [已启用] · 轨道半径 1.42R (净空 +0.42R) · 当前 z=${zStNorm}R · 零穿星`;
        this.bannerText.style.fill = '#93c5fd';
      } else {
        this.bannerText.text = st.occludedBySphere
          ? `L0 朴素 2D 叠加 [对照失败态] · 未检球体深度 (z=${zStNorm}R < z_sphere=${zSpNorm}R) → 背面轨道与空间站错误浮于星表前方`
          : `L0 朴素 2D 叠加 [对照失败态] · 当空间站绕至背面 (t≈6~9s) 时将直接穿帮覆盖在行星正面`;
        this.bannerText.style.fill = '#fdba74';
      }

      this.lastTelemetry = {
        rotY: Math.round(rotY * 1000) / 1000,
        stationOccluded: st.occludedBySphere,
        stationHiddenByFilter: stationHidden,
        stationZNorm: Number(zStNorm),
        sphereZNorm: st.insideDisk ? Number((st.zSphere / rPx).toFixed(2)) : null,
        clearanceRatio: 0.42
      };

      this.app.renderer.render(this.app.stage);
    }

    getTelemetry() {
      return Object.assign({
        width: this.width,
        height: this.height,
        occlusionEnabled: this.state.occlusionEnabled,
        habitat: this.state.habitat,
        disposed: this.disposed,
        usesUnmodifiedL0Shader: true
      }, this.lastTelemetry);
    }

    dispose() {
      if (this.disposed) return;
      this.disposed = true;
      this.ready = false;

      if (this.bgSprite) {
        this.bgSprite.filters = null;
      }
      if (this.filter && typeof this.filter.destroy === 'function') {
        try { this.filter.destroy(); } catch (_) { /* ignore */ }
      }
      this.filter = null;

      if (this.textures.land) {
        try { this.textures.land.destroy(true); } catch (_) { /* ignore */ }
        this.textures.land = null;
      }
      if (this.textures.ocean) {
        try { this.textures.ocean.destroy(true); } catch (_) { /* ignore */ }
        this.textures.ocean = null;
      }

      if (this.app) {
        try {
          if (this.app.ticker) this.app.ticker.stop();
          this.app.destroy(true, { children: true, texture: true, baseTexture: true });
        } catch (_) { /* ignore */ }
        this.app = null;
      }

      if (this.host) {
        this.host.innerHTML = '';
      }
    }
  }

  window.H1L0OcclusionVerifier = H1L0OcclusionVerifier;
})();
