# Starfire 2.5D G-Buffer Visual Quality PoC — Review Notes

This branch (`feat/poc-gbuffer-25d`) isolates a standalone Proof-of-Concept validating **Cloud Blender 4.0 Cycles offline ray-traced 2.5D G-Buffer pre-rendering** paired with a **PixiJS v7.4.2 WebGL2 real-time 2.5D Deferred PBR engine**.

**Zero production files on `main` were modified** (`civ.html`, `index.html`, `js/`, `css/`, `assets/` are completely untouched).

---

## 1. File Manifest

- `tools/blender_poc_render.py` — Headless Blender 4.0+ Python script constructing a classical Mediterranean river-valley city-state diorama under a strict 2:1 orthographic isometric camera (`Euler(60°, 0°, 45°)`, `ORTHO_SCALE=73.5`), rendering and exporting pixel-aligned `1920×1080` G-Buffer channels + wilderness morph pass + `scene_meta.json`.
  - Supports `--cpu` (cloud CPU VMs, automatic OIDN detection with G-Buffer-guided 3-pass A-Trous edge-stopping wavelet denoiser fallback when built without OIDN) and `--gpu` (OptiX/CUDA for Colab/Kaggle 4K batch rendering).
  - Supports staged rendering via `--stage all|gbuffer|beauty|wild` + `--work-dir` to avoid single-process timeouts on low-core cloud VMs.
- `poc_gbuffer.html` — Fullscreen PixiJS v7.4.2 (`js/vendor/pixi-legacy.min.js`) WebGL2 2.5D Deferred PBR demo page with interactive time-of-day lighting, 2.5D depth-map ray-marched shadows, 3D handheld mouse torch, dynamic city point lights, night emissive bloom, living water shader, pixel-exact 3D depth occlusion for sailing ships under the 3-arch bridge & walking citizens, 0-seam wilderness-to-city growth morph, ACES Filmic tone mapping, and AMD CAS sharpening.
- `poc_gbuffer/` — Native `1920×1080` 1:1 pixel-aligned G-Buffer channels:
  - `beauty.webp` — Cycles ray-traced sunlit reference render.
  - `albedo.webp` — Pure PBR base color via `AOV_Albedo` (zero baked sun/shadows; preserves metallic bronze base color and submerged riverbed pebbles).
  - `ao.webp` — Cycles ray-traced ambient occlusion.
  - `normal.webp` — Lossless linear world-space unit normal (`RGB = N * 0.5 + 0.5`; Blender Z-up right-handed coordinates: `+X=SE, +Y=NE, +Z=UP`).
  - `depth.png` — Lossless RGB PNG carrying **RG16 linear camera distance** (`R=high byte, G=low byte`, sampled with `NEAREST` to avoid browser 16-bit grayscale truncation) + `B=normalized world Z elevation`. Exact bounds in `scene_meta.json` (`depthNear`, `depthFar`).
  - `material_aux.webp` — Lossless linear `R=Roughness, G=Metallic, B=Cavity` via `AOV_Aux`.
  - `emissive.webp` — Windows, street lanterns, braziers, and forge fire via `AOV_Emissive`.
  - `water_mask.webp` — Lossless linear `R=visible water coverage (0 on bridge/land, 1 on visible river including under arch), G=vertical water depth, B=shore/pier foam`.
  - `wild_albedo.webp`, `wild_ao.webp`, `wild_normal.webp` — Same-camera wilderness pass (city collections hidden) for 0-seam wilderness ↔ city morph.
  - `scene_meta.json` — Exact orthographic camera basis, depth bounds, 3D river spline passing through the central bridge arch, 3D citizen paths, and 3D city point lights.

---

## 2. How to Review & Reproduce

### Live WebGL2 Preview
Serve repository root over HTTP and open `poc_gbuffer.html`:
```bash
python3 -m http.server 8080
# Open http://localhost:8080/poc_gbuffer.html
```
Interactive controls in the top frosted bar:
- **View modes**: `电影延迟光照` / `Blender 光追原片` / `真 3D 法线` / `真深度图` / `真光追 AO` / `实时阴影遮罩`
- **Time-of-day**: `清晨破晓` / `阳光正午` / `黄金黄昏` / `月夜灯火` + continuous time slider
- **Features**: `鼠标火把` (3D world-space normal + shadow-casting point light), `荒野↔城邦` morph slider, `桥洞遮挡特写` camera focus, drag-to-pan + wheel zoom (`0.8×–2.6×`).

### Re-Render Commands
- **Cloud CPU (staged 1080p)**:
  ```bash
  blender -b --python tools/blender_poc_render.py -- --cpu --res 1920x1080 --samples 24 --stage gbuffer --work-dir /tmp/sf_cache
  blender -b --python tools/blender_poc_render.py -- --cpu --res 1920x1080 --samples 28 --stage beauty  --work-dir /tmp/sf_cache
  blender -b --python tools/blender_poc_render.py -- --cpu --res 1920x1080 --samples 16 --stage wild    --work-dir /tmp/sf_cache
  ```
- **GPU (Colab / Kaggle 4K UHD)**:
  ```bash
  blender -b --python tools/blender_poc_render.py -- --gpu --res 3840x2160 --samples 64 --stage all
  ```

---

## 3. Verification Summary
- Verified in headless Chromium (Playwright) at native `1920×1080` with **0 console / page errors**.
- Visually audited across Noon, Golden Dusk, Moonlit Night + 3D Mouse Torch, `2.4×` architectural macro close-up, `2.45×` sailing ship halfway under the stone bridge arch (0px occlusion error), 4-channel G-Buffer quad, and 55% wilderness morph.
