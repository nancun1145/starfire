# tools/ — 星火 pixel-art pipeline

All new raster assets must go through this pipeline. Never ship an AI image that has only been scaled down.
The engine renders a **416×234** native canvas with nearest-neighbour upscaling. Art is 3/4 top-down 2.5D, has 1px dark
outlines, uses 4×4 Bayer dithering for lights, and has bright warm light in the prehistoric eras.

## Setup (once per machine)

```bash
pip install --user numpy opencv-python-headless pillow     # add --break-system-packages on Ubuntu 24.04 system Python
```

## Workflow: HD master → pixelize → register

1. **HD master.** Paint or generate a 16:9 RGB image for a map (≈1120×625 to 1376×768), or an RGBA image with a transparent
   or plain flat background for a sprite (≈125–210 px on the long side). Save it as **lossless webp** in
   `assets/hd_masters/<key>.webp`.
   *Maps:* keep the middle open for the hero and put 3–4 readable landmark clusters (hot spots) away from the centre.
   Use an underwater camera (no sea surface or sky) for sea maps. Use only real or plausible organisms.
   Don't paint strong translucent light blobs or beams. The engine adds Bayer-dithered light.
   When generating, pass `assets/hd_masters/bg_ocean_panorama.webp` (or an approved new master) as the style reference.
2. **Pixelize.**
   ```bash
   # map → assets/maps/<key>.webp (416×234, lossless). Shipped maps used 34–42 colours, dither 5.2, sat 1.12
   python3 tools/pixelize.py map    assets/hd_masters/<key>.webp assets/maps/<key>.webp --colors 38 [--dither 5.2] [--sat 1.12] [--seed 1]
   #   green/yellow land scenes: --sat 0.92–0.95 (otherwise the greens go neon). Batch-1 maps all used --seed 1.

   # sprite → assets/sprites/<key>.webp (48×48 transparent, 22 colours, 1px Sel-Out outline)
   python3 tools/pixelize.py sprite assets/hd_masters/<id>.webp assets/sprites/<id>.webp [--size 48 | --width W --height H] [--colors 22] [--seed 1]
   #   RGB masters without transparency get their flat background keyed out automatically (tune with --key-tol).
   #   Use a saturated backdrop (e.g. flat magenta) not white, or white highlights touching the edge get keyed out.
   #   --keep-white keeps enclosed near-white areas (the old "jellyfish" exception).

   # QA: N× nearest-neighbour preview, optionally side by side with an existing asset
   python3 tools/pixelize.py preview assets/maps/<key>.webp /tmp/<key>_4x.png --scale 4 --compare assets/maps/map_ep4_cambrian.webp

   # QA: draw the map's layout sidecar (hero cross, landmark circles, swimZone box) over a 4× preview
   python3 tools/pixelize.py overlay assets/maps/<key>.webp assets/maps/<key>.layout.json /tmp/<key>_layout.png

   # QA: labelled contact sheet (grid, nearest-neighbour, CJK labels OK)
   python3 tools/pixelize.py sheet /tmp/sheet.png assets/maps/map_a.webp assets/maps/map_b.webp --labels "A 名称" "B 名称" --cols 2 --scale 2
   ```
   Check the preview: crisp pixels, readable silhouettes, dark outlines on the key objects, and no muddy translucent patches.
   If the result is wrong, adjust `--colors`, `--sat` or the master and run it again. Without `--seed`, k-means is
   randomly seeded, so a re-run gives a slightly different (equally valid) palette. Pass `--seed N` (map and sprite) to get
   byte-identical output on every run.
3. **Crisis / mood variants (`tint`).** HSV recolour of either a master or a finished map:
   ```bash
   # finished map -> variant, snapped back to the source colour count without dithering (stays crisp)
   python3 tools/pixelize.py tint assets/maps/map_ord_cephalopod_reef.webp assets/maps/map_crisis_ord_ice.webp \
       --colorize 9fd8ff --strength 0.7 --val 1.05 --requantize
   # or tint the master and pixelize it again (better gradients)
   python3 tools/pixelize.py tint assets/hd_masters/<key>.webp /tmp/<key>_anoxia.webp --colorize 7a8a3a --strength 0.6 --val 0.8 --darken-top 0.35
   python3 tools/pixelize.py map  /tmp/<key>_anoxia.webp assets/maps/map_crisis_anoxia.webp --colors 36 --seed 1
   ```
   Options: `--hue DEG` (rotation), `--sat`/`--val` (multipliers), `--gamma` (>1 darker mid-tones),
   `--colorize RRGGBB` (pull every hue to one colour, keeping luminance), `--strength 0..1`, `--darken-top 0..1`,
   `--requantize [N]` (no value = source colour count), `--preview out.png`.
4. **Layout sidecar (maps).** Write `assets/maps/<key>.layout.json` in 416×234 coordinates (same schema as `js/map_layouts.js`).
   Copy the structure of an existing sidecar (e.g. `map_ord_cephalopod_reef.layout.json`):
   ```json
   {"view": "underwater|shore|land", "hero": [x, y],
    "heroSpots": {"water": [x, y], "swim": [x, y], "fly": [x, y], "land": [x, y]},
    "landmarks": [{"id": "coral_mound", "kind": "energy|mineral|gene|food", "role": "rna|protein|dna|biomass",
                   "x": 0, "y": 0, "r": 0, "label": "简短中文 +蛋白", "badge": [x, y], "focus": [x, y, 1.6], "glow": [x, y, r]}],
    "swimZone": [x0, y0, x1, y1], "predatorRing": [62, 34], "lights": [], "decor": {}, "fauna": {}}
   ```
   kind ↔ role pairs: energy↔rna, mineral↔protein, gene↔dna, food↔biomass. `overlay` colours circles by either field.
5. **Register.** Add `"<key>": "./assets/maps/<key>.webp"` (or `./assets/sprites/<id>.webp`) to
   `window.STARFIRE_ASSET_PATHS` in `js/assets_manifest.js`. Only do this once the art has been approved.

## Files

| file | role |
|---|---|
| `pixelize.py` | **CLI entry point** (`map`, `sprite`, `preview`, `overlay`, `tint`, `sheet`; `--seed` on map/sprite). |
| `pixeloe_core.py` | NumPy port of PixelOE: outline expansion, contrast-aware block downscale, weighted LAB k-means, despeckle. Running it directly writes a 4-way comparison demo. |
| `aseprite_grade.py` | `studio_aseprite_map()` map recipe (bilateral → 4× cubic → PixelOE thickness 1 → contrast downscale → 4×4 Bayer on low-edge L → saturation → k-means → despeckle → Aseprite L-corner thinning) and the older `studio_aseprite_sprite()`. |
| `build_aseprite_v4_assets.py` | `clean_and_pixelize_sprite()` (the sprite recipe used by `pixelize.py sprite`) plus the full rebuild of the 21 shipped sprites and the 7 epoch/crisis maps. Those maps are HSV/region variants of `bg_ocean_panorama`. `python3 tools/build_aseprite_v4_assets.py --out /tmp/v4 [--only sprites\|maps]` writes into a scratch folder and never into `assets/` directly. |

Importing any module has no side effects. All demos sit behind `if __name__ == '__main__':`.
