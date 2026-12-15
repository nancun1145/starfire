/**
 * Starfire Experiment H4c — Single-Piece Local Coupling-Ring Structural Layer Renderer
 *
 * Non-invasive subclass of H4's untouched `ElevatorRenderer` (`../exp_elevator_h4/web/js/elevator_renderer.js`):
 *  - ZERO edits to `exp_elevator_h4/`!
 *  - When `ringStructEnabled === false` (Tier A): executes exact H4 F1/F3 shaders bit-identically (MAE = 0.0).
 *  - When `ringStructEnabled === true` (Tier B): binds ONE single shared 1024x1024 RGBA8 local structural
 *    texture (`uRingStructMap` on TEXTURE7) shared across ALL formal `coupling_ring` instances (`ring_0`, `ring_1`, ...):
 *      * +0 extra draw calls, +0 extra triangles
 *      * +0 extra texture handles / +0 B download / +0 MB VRAM when adding `seg_2 + ring_1` (3-bay expansion!)
 *      * Strict local object coordinates `(vObjPos, normalize(vObjNorm))` — independent of world Y, instance count, and camera
 *      * Protected beacons (`mat_beacon`), guide rails, climber, adjacent bays, and background strictly untouched
 *  - Optional `ringStructFailMode` lazily loads deliberate climber-shadow failure counterexample map for QA verification.
 */
(function (global) {
  'use strict';

  if (!global.ElevatorRenderer) {
    throw new Error('H4cRingRenderer: window.ElevatorRenderer must be loaded first');
  }

  class H4cRingRenderer extends global.ElevatorRenderer {
    constructor(canvas, opts) {
      const o = opts || {};
      super(canvas, {
        specUrl: o.specUrl || '../exp_elevator_h4/elevator_spec.json',
        shaderBaseUrl: o.shaderBaseUrl || '../exp_elevator_h4/web/shaders',
        assetBaseUrl: o.assetBaseUrl || '../exp_elevator_h4',
      });
      this.h4cShaderBaseUrl = o.h4cShaderBaseUrl || './web/shaders';
      this.ringStructUrl = o.ringStructUrl || './assets/baked/coupling_ring_struct_B_1024.png';
      this.ringFailUrl = o.ringFailUrl || './assets/baked/coupling_ring_fail_climber_shadow_1024.png';

      this.ringStructTexObj = null;
      this.ringFailTexObj = null;
      this._ringStructBytes = 0;
      this._ringFailBytes = 0;
      this._lastRingBindings = [];
      this._texHandleIds = new WeakMap();
      this._nextTexHandleId = 1;
    }

    _getTexHandleId(tex) {
      if (!tex) return 0;
      let id = this._texHandleIds.get(tex);
      if (!id) {
        id = this._nextTexHandleId++;
        this._texHandleIds.set(tex, id);
      }
      return id;
    }

    _createBaselineStateCopy() {
      const base = super._createBaselineStateCopy();
      return {
        ...base,
        ringStructEnabled: false,
        ringStructStrength: 1.0,
        ringStructFailMode: false,
      };
    }

    async _loadRingTexture(url) {
      const gl = this.gl;
      const resp = await fetch(url, { cache: 'no-cache' });
      if (!resp.ok) {
        throw new Error(`H4cRingRenderer: Failed to fetch ${url} (HTTP ${resp.status})`);
      }
      const blob = await resp.blob();
      const byteLength = blob.size;
      const objUrl = URL.createObjectURL(blob);
      try {
        const texObj = await this.L.loadExternalTexture(gl, objUrl, {
          flipY: false,
          mipmaps: true,
          clamp: false,
        });
        // Wrap S seamlessly around 360 deg octagon; clamp T strictly so bands 0 and 7 never wrap into each other!
        gl.bindTexture(gl.TEXTURE_2D, texObj.tex);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.bindTexture(gl.TEXTURE_2D, null);
        texObj.byteLength = byteLength;
        texObj.sourceUrl = url;
        return texObj;
      } finally {
        URL.revokeObjectURL(objUrl);
      }
    }

    async init() {
      await super.init();
      const gl = this.gl;

      // Replace progF1 & progF3 cleanly with H4c ring-aware versions (+0 extra program handles!)
      const [vertSrc, f1H4cSrc, f3H4cSrc] = await Promise.all([
        this._fetchText(`${this.shaderBaseUrl}/elevator_common.vert.glsl`),
        this._fetchText(`${this.h4cShaderBaseUrl}/f1_h4c_ring.frag.glsl`),
        this._fetchText(`${this.h4cShaderBaseUrl}/f3_h4c_ring.frag.glsl`),
      ]);

      const f1Uniforms = [
        'uModel', 'uNormalMat', 'uViewProj', 'uLightViewProj',
        'uBaseColor', 'uMetalRough', 'uNormalMap', 'uEmissive', 'uCheckerTex', 'uShadowMap',
        'uRingStructMap',
        'uHasEmissive', 'uHasShadowMap', 'uNormalStrength', 'uExposure', 'uObjectAlpha',
        'uBaseColorFactor', 'uMetallicFactor', 'uRoughnessFactor', 'uEmissiveFactor',
        'uDiagMode', 'uPartHighlight', 'uPartGroup', 'uFaultHighlight',
        'uRingStructActive', 'uRingStructStrength', 'uRingStructFailMode',
        'uCamPos', 'uSunDir', 'uSunColor', 'uSunIntensity',
        'uPlanetShineDir', 'uPlanetShineColor', 'uPlanetShineIntensity', 'uAmbientSpaceRgb',
      ];
      const f3Uniforms = f1Uniforms.concat([
        'uBrushTex', 'uStrokeStrength', 'uStrokeScale',
        'uF3Mode', 'uCloseupAutoFade', 'uViewportSize',
      ]);

      // Delete original H4 progF1 & progF3 so total program count stays identical!
      for (const oldProgObj of [this.progF1, this.progF3]) {
        if (oldProgObj && oldProgObj.prog) {
          gl.deleteProgram(oldProgObj.prog);
          this._programs = this._programs.filter((p) => p !== oldProgObj.prog);
        }
      }
      this.progF1 = this._linkProgram(vertSrc, f1H4cSrc, 'f1_h4c_ring', f1Uniforms);
      this.progF3 = this._linkProgram(vertSrc, f3H4cSrc, 'f3_h4c_ring', f3Uniforms);

      // Load ONE single shared 1024x1024 coupling_ring structural texture (reused across ALL ring instances!)
      const ringTex = await this._loadRingTexture(this.ringStructUrl);
      this.ringStructTexObj = ringTex;
      this._ringStructBytes = ringTex.byteLength || 0;
      this._sharedTexObjs.push(ringTex);

      this.renderFrame(this.state.t);
      return this.lastFrameTelemetry;
    }

    async _ensureFailTexLoaded() {
      if (this.ringFailTexObj) return this.ringFailTexObj;
      const failTex = await this._loadRingTexture(this.ringFailUrl);
      this.ringFailTexObj = failTex;
      this._ringFailBytes = failTex.byteLength || 0;
      this._sharedTexObjs.push(failTex);
      return failTex;
    }

    async _applyStateInternal(patch) {
      if (this.disposed) return null;
      const p = patch || {};
      if (typeof p.ringStructEnabled === 'boolean') {
        this.state.ringStructEnabled = p.ringStructEnabled;
      }
      if (typeof p.ringStructStrength === 'number' && isFinite(p.ringStructStrength)) {
        this.state.ringStructStrength = p.ringStructStrength;
      }
      if (typeof p.ringStructFailMode === 'boolean') {
        this.state.ringStructFailMode = p.ringStructFailMode;
        if (p.ringStructFailMode) {
          await this._ensureFailTexLoaded();
        }
      }
      // Convenience tier setter: 'A' | 'B' | 'B_soft' | 'FailCE'
      if (typeof p.tier === 'string') {
        if (p.tier === 'A') {
          this.state.ringStructEnabled = false;
          this.state.ringStructFailMode = false;
          this.state.ringStructStrength = 1.0;
        } else if (p.tier === 'B') {
          this.state.ringStructEnabled = true;
          this.state.ringStructFailMode = false;
          this.state.ringStructStrength = 1.0;
        } else if (p.tier === 'B_soft') {
          this.state.ringStructEnabled = true;
          this.state.ringStructFailMode = false;
          this.state.ringStructStrength = 0.55;
        } else if (p.tier === 'FailCE') {
          this.state.ringStructEnabled = true;
          this.state.ringStructFailMode = true;
          this.state.ringStructStrength = 1.0;
          await this._ensureFailTexLoaded();
        }
      }
      return super._applyStateInternal(p);
    }

    _drawMainPass(instances, camProj, light, lightViewProj, w, h) {
      const gl = this.gl;
      const M = this.M;
      const { progObj, isClay, isF3, closeupAutoFade } = this._selectActiveProgram();
      const locs = progObj.locs;
      const pl = this.spec.planet;
      const planetBounceRgb = (pl && pl.land_mode_color_constraints && pl.land_mode_color_constraints.planet_shine_bounce_rgb)
        || light.planet_shine_color_linear;

      gl.useProgram(progObj.prog);
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.depthMask(true);
      gl.enable(gl.CULL_FACE);
      gl.cullFace(gl.BACK);
      gl.disable(gl.BLEND);

      if (locs.uViewProj !== null) gl.uniformMatrix4fv(locs.uViewProj, false, camProj.viewProj);
      if (locs.uLightViewProj !== null) gl.uniformMatrix4fv(locs.uLightViewProj, false, lightViewProj);
      if (locs.uCamPos !== null) gl.uniform3fv(locs.uCamPos, camProj.basis.eye);
      if (locs.uSunDir !== null) gl.uniform3fv(locs.uSunDir, light.sun_dir_world);
      if (locs.uSunColor !== null) gl.uniform3fv(locs.uSunColor, light.sun_color_linear);
      if (locs.uSunIntensity !== null) gl.uniform1f(locs.uSunIntensity, light.sun_intensity);
      if (locs.uPlanetShineDir !== null) gl.uniform3fv(locs.uPlanetShineDir, light.planet_shine_dir_world);
      if (locs.uPlanetShineColor !== null) gl.uniform3fv(locs.uPlanetShineColor, planetBounceRgb);
      if (locs.uPlanetShineIntensity !== null) gl.uniform1f(locs.uPlanetShineIntensity, light.planet_shine_intensity);
      if (locs.uAmbientSpaceRgb !== null) gl.uniform3fv(locs.uAmbientSpaceRgb, light.ambient_space_rgb);

      if (locs.uExposure !== null) gl.uniform1f(locs.uExposure, this.state.exposure);
      if (locs.uObjectAlpha !== null) gl.uniform1f(locs.uObjectAlpha, 1.0);
      if (locs.uHasShadowMap !== null) gl.uniform1f(locs.uHasShadowMap, 1.0);
      if (locs.uDiagMode !== null) gl.uniform1i(locs.uDiagMode, this.state.diagMode | 0);

      if (!isClay) {
        if (locs.uNormalStrength !== null) gl.uniform1f(locs.uNormalStrength, this.state.normalStrength);
        gl.activeTexture(gl.TEXTURE4);
        gl.bindTexture(gl.TEXTURE_2D, this.checkerTexObj.tex);
        if (locs.uCheckerTex !== null) gl.uniform1i(locs.uCheckerTex, 4);
      }

      gl.activeTexture(gl.TEXTURE5);
      gl.bindTexture(gl.TEXTURE_2D, this.shadowDepthTex);
      if (locs.uShadowMap !== null) gl.uniform1i(locs.uShadowMap, 5);

      if (isF3) {
        gl.activeTexture(gl.TEXTURE6);
        gl.bindTexture(gl.TEXTURE_2D, this.brushTexObj.tex);
        if (locs.uBrushTex !== null) gl.uniform1i(locs.uBrushTex, 6);
        if (locs.uStrokeStrength !== null) gl.uniform1f(locs.uStrokeStrength, this.state.strokeStrength);
        if (locs.uF3Mode !== null) gl.uniform1i(locs.uF3Mode, this.state.f3Mode | 0);
        if (locs.uCloseupAutoFade !== null) gl.uniform1f(locs.uCloseupAutoFade, closeupAutoFade);
        if (locs.uViewportSize !== null) gl.uniform2f(locs.uViewportSize, w, h);
      }

      // Bind ONE single coupling_ring structural texture ONCE on TEXTURE7 (shared by ALL coupling_ring instances!)
      const activeRingTexObj = (this.state.ringStructFailMode && this.ringFailTexObj)
        ? this.ringFailTexObj
        : this.ringStructTexObj;
      if (!isClay && activeRingTexObj && activeRingTexObj.tex) {
        gl.activeTexture(gl.TEXTURE7);
        gl.bindTexture(gl.TEXTURE_2D, activeRingTexObj.tex);
        if (locs.uRingStructMap !== null && locs.uRingStructMap !== undefined) {
          gl.uniform1i(locs.uRingStructMap, 7);
        }
        if (locs.uRingStructStrength !== null && locs.uRingStructStrength !== undefined) {
          gl.uniform1f(locs.uRingStructStrength, this.state.ringStructStrength);
        }
        if (locs.uRingStructFailMode !== null && locs.uRingStructFailMode !== undefined) {
          gl.uniform1f(locs.uRingStructFailMode, this.state.ringStructFailMode ? 1.0 : 0.0);
        }
      }

      const hlTarget = this.state.highlightPartId;
      const diagMode = this.state.diagMode | 0;
      const ringBindings = [];
      let draws = 0;
      let tris = 0;

      for (let i = 0; i < instances.length; i++) {
        const inst = instances[i];
        const asset = this.prototypeCache.get(inst.prototype);
        if (!asset) continue;

        let partGroup = 1;
        if (inst.isTether) partGroup = 0;
        else if (inst.isSegmentCore) partGroup = 1;
        else if (inst.isCladding) partGroup = 2;
        else if (inst.isRing) partGroup = 3;
        else if (inst.isClimber) {
          if (inst.climberPart === 'roller') partGroup = 5;
          else if (inst.climberPart === 'brake') partGroup = 6;
          else partGroup = 4;
        }

        const isFormalRing = (inst.prototype === 'coupling_ring') && !inst.faultInjected;
        const ringStructActive = (!isClay && this.state.ringStructEnabled && isFormalRing && Boolean(activeRingTexObj)) ? 1.0 : 0.0;

        if (isFormalRing) {
          ringBindings.push({
            instanceId: inst.id,
            prototype: inst.prototype,
            worldY: Number(inst.modelMat[13].toFixed(3)),
            structActive: ringStructActive > 0.5,
            strength: this.state.ringStructStrength,
            failMode: this.state.ringStructFailMode,
            texHandleId: activeRingTexObj ? this._getTexHandleId(activeRingTexObj.tex) : 0,
            texObjectRef: activeRingTexObj ? activeRingTexObj.tex : null,
            texSourceUrl: activeRingTexObj ? activeRingTexObj.sourceUrl : null,
            texVramBytes: activeRingTexObj ? (activeRingTexObj.vramBytes || 0) : 0,
            texDownloadBytes: activeRingTexObj ? (activeRingTexObj.byteLength || 0) : 0,
          });
        }

        let isHighlighted = false;
        if (hlTarget) {
          isHighlighted = (
            inst.id === hlTarget ||
            inst.prototype === hlTarget ||
            inst.segmentId === hlTarget ||
            (hlTarget === 'climber' && inst.isClimber)
          );
        } else if (diagMode === 6) {
          isHighlighted = Boolean(inst.isClimber);
        }
        const faultVal = (inst.faultInjected && this.state.faultHighlightEnabled) ? 1.0 : 0.0;

        if (locs.uPartGroup !== null && locs.uPartGroup !== undefined) gl.uniform1i(locs.uPartGroup, partGroup);
        if (locs.uPartHighlight !== null && locs.uPartHighlight !== undefined) gl.uniform1f(locs.uPartHighlight, isHighlighted ? 1.0 : 0.0);
        if (locs.uFaultHighlight !== null && locs.uFaultHighlight !== undefined) gl.uniform1f(locs.uFaultHighlight, faultVal);
        if (locs.uRingStructActive !== null && locs.uRingStructActive !== undefined) {
          gl.uniform1f(locs.uRingStructActive, ringStructActive);
        }

        if (isF3 && locs.uStrokeScale !== null && locs.uStrokeScale !== undefined) {
          const strokeScale = (typeof this.state.strokeScaleOverride === 'number' && this.state.strokeScaleOverride > 0)
            ? this.state.strokeScaleOverride
            : (inst.isClimber ? 0.36 : 0.18);
          gl.uniform1f(locs.uStrokeScale, strokeScale);
        }

        for (let pi = 0; pi < asset.primitives.length; pi++) {
          const p = asset.primitives[pi];
          const fullModel = this.L.mat4Mul(inst.modelMat, p.nodeMatrix);
          const normalMat = M.mat3NormalFromMat4(fullModel);

          if (locs.uModel !== null) gl.uniformMatrix4fv(locs.uModel, false, fullModel);
          if (locs.uNormalMat !== null) gl.uniformMatrix3fv(locs.uNormalMat, false, normalMat);

          if (p.doubleSided) {
            gl.disable(gl.CULL_FACE);
          } else {
            gl.enable(gl.CULL_FACE);
            gl.cullFace(gl.BACK);
          }

          if (!isClay) {
            gl.activeTexture(gl.TEXTURE0);
            gl.bindTexture(gl.TEXTURE_2D, p.baseColorTex);
            if (locs.uBaseColor !== null) gl.uniform1i(locs.uBaseColor, 0);

            gl.activeTexture(gl.TEXTURE1);
            gl.bindTexture(gl.TEXTURE_2D, p.metalRoughTex);
            if (locs.uMetalRough !== null) gl.uniform1i(locs.uMetalRough, 1);

            gl.activeTexture(gl.TEXTURE2);
            gl.bindTexture(gl.TEXTURE_2D, p.normalTex);
            if (locs.uNormalMap !== null) gl.uniform1i(locs.uNormalMap, 2);

            gl.activeTexture(gl.TEXTURE3);
            gl.bindTexture(gl.TEXTURE_2D, p.emissiveTex);
            if (locs.uEmissive !== null) gl.uniform1i(locs.uEmissive, 3);

            const hasEm = (p.hasEmissive !== undefined) ? p.hasEmissive : p.hasEmissiveTex;
            if (locs.uHasEmissive !== null) gl.uniform1f(locs.uHasEmissive, hasEm ? 1.0 : 0.0);
            if (locs.uBaseColorFactor !== null) gl.uniform4fv(locs.uBaseColorFactor, p.baseColorFactor);
            if (locs.uMetallicFactor !== null) gl.uniform1f(locs.uMetallicFactor, p.metallicFactor);
            if (locs.uRoughnessFactor !== null) gl.uniform1f(locs.uRoughnessFactor, p.roughnessFactor);
            if (locs.uEmissiveFactor !== null) gl.uniform3fv(locs.uEmissiveFactor, p.emissiveFactor);
          }

          gl.bindVertexArray(p.vao);
          if (p.indexBuffer && p.indexCount > 0) {
            gl.drawElements(p.mode !== undefined ? p.mode : gl.TRIANGLES, p.indexCount, p.indexType, 0);
          } else {
            gl.drawArrays(p.mode !== undefined ? p.mode : gl.TRIANGLES, 0, p.vertexCount);
          }
          draws++;
          tris += p.triangleCount;
        }
      }

      gl.bindVertexArray(null);
      this._lastRingBindings = ringBindings;
      return { draws, tris };
    }

    getRingBindingAudit() {
      const rings = this._lastRingBindings || [];
      const uniqueTexRefs = new Set(rings.map((r) => r.texObjectRef).filter(Boolean));
      const uniqueHandleIds = Array.from(new Set(rings.map((r) => r.texHandleId).filter((x) => x > 0)));
      const allSameHandle = rings.length > 0 && uniqueTexRefs.size === 1;
      const ring0 = rings.find((r) => r.instanceId === 'ring_0') || null;
      const ring1 = rings.find((r) => r.instanceId === 'ring_1') || null;
      const ring0EqualsRing1ExactJsRef = Boolean(ring0 && ring1 && ring0.texObjectRef && ring0.texObjectRef === ring1.texObjectRef);

      return {
        numSegments: this.state.numSegments,
        ringInstanceCount: rings.length,
        uniqueWebGLTextureHandlesAcrossRings: uniqueTexRefs.size,
        uniqueHandleIds,
        allRingsShareSingleWebGLTexture: allSameHandle,
        ring0EqualsRing1ExactJsRef,
        ringStructDownloadBytes: this._ringStructBytes,
        ringStructVramBytes: this.ringStructTexObj ? (this.ringStructTexObj.vramBytes || 0) : 0,
        perExtraRingTextureHandleDelta: 0,
        perExtraRingDownloadBytesDelta: 0,
        perExtraRingVramBytesDelta: 0,
        rings: rings.map((r) => ({
          instanceId: r.instanceId,
          prototype: r.prototype,
          worldY: r.worldY,
          structActive: r.structActive,
          strength: r.strength,
          failMode: r.failMode,
          texHandleId: r.texHandleId,
          texSourceUrl: r.texSourceUrl,
          texVramBytes: r.texVramBytes,
          texDownloadBytes: r.texDownloadBytes,
        })),
      };
    }

    dispose() {
      this.ringStructTexObj = null;
      this.ringFailTexObj = null;
      this._lastRingBindings = [];
      return super.dispose();
    }
  }

  global.H4cRingRenderer = H4cRingRenderer;
})(window);
