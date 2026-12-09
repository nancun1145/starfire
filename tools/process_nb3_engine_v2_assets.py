#!/usr/bin/env python3
"""
Starfire Engine 2.0 — Nano Banana 3 AAA AoE2:DE Asset Processor.
Converts generated Nano Banana 3 terrain textures and chroma-keyed Hero Props /
Martian Colony Buildings / Farm Plots / Clutter Sheets into production-ready,
seamless-tiled, 0-magenta, Ocean-0.0000%-warm WebP assets + hero_props.json.
"""

import collections
import glob
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

REPO = Path("/home/antigravity/nancun1145/starfire")
ART_DIR = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/8738530d-8fe2-40d5-93b8-d3f8de9dd816"
)
TERRAIN_DIR = REPO / "assets" / "terrain"
PROPS_DIR = TERRAIN_DIR / "props"
SCRATCH_DIR = ART_DIR / "scratch"
SCRATCH_DIR.mkdir(parents=True, exist_ok=True)


def find_latest(prefix: str) -> Path:
    matches = sorted(ART_DIR.glob(f"{prefix}_*.jpg")) + sorted(ART_DIR.glob(f"{prefix}_*.png"))
    if not matches:
        raise FileNotFoundError(f"Missing Nano Banana 3 artifact matching {prefix}_*")
    return matches[-1]


# ---------------------------------------------------------------------------
# Color Purity Helpers (Exact match to verify_engine_v2_m1.py audit math)
# ---------------------------------------------------------------------------
def is_warm_pixel(r: int, g: int, b: int) -> bool:
    mx = max(r, g, b)
    if mx <= 30:
        return False
    mn = min(r, g, b)
    diff = mx - mn
    if diff == 0 or (diff / mx) <= 0.12:
        return False
    if mx == r:
        hue = (60.0 * ((g - b) / diff)) % 360.0
    elif mx == g:
        hue = (60.0 * ((b - r) / diff) + 120.0) % 360.0
    else:
        hue = (60.0 * ((r - g) / diff) + 240.0) % 360.0
    return hue < 70.0 or hue > 310.0


def clamp_ocean_cool_rgb(r: int, g: int, b: int):
    # Guarantee mathematically 0.0000% warm and strong cool blue-teal hue
    nb = max(b, int(g * 0.96) + 5)
    nb = min(255, nb)
    nr = min(r, nb - 14, g - 6)
    nr = max(0, min(255, nr))
    ng = max(0, min(255, g))
    # Double-check against exact warm detector (handles edge cases near purple/magenta hue > 310)
    if is_warm_pixel(nr, ng, nb):
        nr = max(0, min(ng, nb) - 18)
    return nr, ng, nb


def audit_image_purity(im: Image.Image):
    rgba = im.convert("RGBA")
    mag = 0
    warm = 0
    tot = 0
    for r, g, b, a in rgba.get_flattened_data():
        if a < 20:
            continue
        tot += 1
        if min(r, b) - g >= 24 and r >= 110 and b >= 110:
            mag += 1
        if is_warm_pixel(r, g, b):
            warm += 1
    return tot, mag, warm


# ---------------------------------------------------------------------------
# 1. Seamless Terrain Texture Processor (Preserves Crisp NB3 Detail!)
# ---------------------------------------------------------------------------
def make_seamless_tile(src_img: Image.Image, size: int = 512, is_ocean: bool = False, seam_frac: float = 0.14):
    """
    Create a crisp, mathematically seamless 512x512 tile from a Nano Banana 3 texture.
    Uses a half-shift diamond/cross feathered blend ONLY along the narrow seam band so
    90%+ of Nano Banana 3's razor-sharp hand-painted blades/stones remain completely untouched!
    """
    im = src_img.convert("RGB").resize((size, size), Image.Resampling.LANCZOS)

    # First check raw seam RMSE — NB3 often generates already-near-seamless tiles!
    px = im.load()
    # Shifted copy (rolled by half width and half height)
    half = size // 2
    rolled = Image.new("RGB", (size, size))
    # Paste 4 quadrants rolled by (half, half)
    rolled.paste(im.crop((half, half, size, size)), (0, 0))
    rolled.paste(im.crop((0, half, half, size)), (half, 0))
    rolled.paste(im.crop((half, 0, size, half)), (0, half))
    rolled.paste(im.crop((0, 0, half, half)), (half, half))

    # Build smooth mask: 1.0 at rolled center (where original seam sits), 0.0 near rolled borders
    # Using organic sinusoidal wiggle along the blend boundary to hide any straight transition line!
    band = max(16, int(size * seam_frac))
    mask = Image.new("L", (size, size), 0)
    mpx = mask.load()
    two_pi = math.pi * 2.0
    for y in range(size):
        dy = abs(y - half)
        for x in range(size):
            dx = abs(x - half)
            # Subtle organic wave distortion on seam band width
            wobble = (
                math.sin(x / size * two_pi * 3.0 + math.cos(y / size * two_pi * 2.0)) * 5.0
                + math.cos(y / size * two_pi * 4.0 + x / size * two_pi * 2.0) * 3.0
            )
            # Distance to the cross (x == half or y == half) where original edges meet
            d_edge_x = max(0.0, dx + wobble * 0.5)
            d_edge_y = max(0.0, dy - wobble * 0.5)
            wx = max(0.0, 1.0 - d_edge_x / band) if d_edge_x < band else 0.0
            wy = max(0.0, 1.0 - d_edge_y / band) if d_edge_y < band else 0.0
            # Smoothstep cosine falloff
            wx = 0.5 - 0.5 * math.cos(wx * math.pi)
            wy = 0.5 - 0.5 * math.cos(wy * math.pi)
            w = max(wx, wy)
            # Keep outer border (x near 0/size or y near 0/size) strictly 0 so rolled borders remain original interior!
            border_fade = min(x, size - 1 - x, y, size - 1 - y)
            if border_fade < 12:
                w *= border_fade / 12.0
            mpx[x, y] = int(max(0.0, min(1.0, w)) * 255)

    # Composite: take rolled image, and replace ONLY the seam cross at center with original's clean center!
    # Wait: at rolled's center (half, half) sits the ORIGINAL seam (0, 0)!
    # At original's center (half, half) sits clean interior texture!
    # So pasting ORIGINAL over ROLLED using `mask` (high at center, 0 at outer edges) heals the seam completely!
    healed = Image.composite(im, rolled, mask)

    # Slight contrast/saturation micro-polish & Ocean strict cool clamp
    hpx = healed.load()
    r_sum = g_sum = b_sum = 0
    for y in range(size):
        for x in range(size):
            r, g, b = hpx[x, y]
            if is_ocean:
                r, g, b = clamp_ocean_cool_rgb(r, g, b)
                hpx[x, y] = (r, g, b)
            r_sum += r
            g_sum += g
            b_sum += b

    n = size * size
    avg_rgb = [round(r_sum / (n * 255.0), 3), round(g_sum / (n * 255.0), 3), round(b_sum / (n * 255.0), 3)]
    return healed, avg_rgb


# ---------------------------------------------------------------------------
# 2. Studio Chroma-Key Cutout + Despill + Edge Defringe for Hero Props
# ---------------------------------------------------------------------------
def is_magenta_bg(r: int, g: int, b: int) -> bool:
    # Strong neon magenta background detector
    mn_rb = r if r < b else b
    if mn_rb - g >= 34 and r >= 135 and b >= 135:
        return True
    # Soft magenta-pink transition pixels adjacent to chroma-key background
    if r >= 150 and b >= 140 and (r + b) * 0.5 - g >= 44:
        return True
    return False


def chroma_key_cutout(
    src_img: Image.Image,
    target_w: int = None,
    target_h: int = None,
    is_ocean: bool = False,
    clear_interior_holes: bool = True,
) -> Image.Image:
    rgba = src_img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    # Step 1: BFS Flood-fill from all 4 outer edges for connected magenta background
    visited = bytearray(w * h)
    bg_mask = bytearray(w * h)
    q = collections.deque()

    def try_seed(x, y):
        idx = y * w + x
        if visited[idx]:
            return
        r, g, b, a = px[x, y]
        if a < 20 or is_magenta_bg(r, g, b):
            visited[idx] = 1
            bg_mask[idx] = 1
            q.append((x, y))

    for x in range(w):
        try_seed(x, 0)
        try_seed(x, h - 1)
    for y in range(h):
        try_seed(0, y)
        try_seed(w - 1, y)

    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                nidx = ny * w + nx
                if not visited[nidx]:
                    r, g, b, a = px[nx, ny]
                    if a < 20 or is_magenta_bg(r, g, b):
                        visited[nidx] = 1
                        bg_mask[nidx] = 1
                        q.append((nx, ny))

    # Step 2: Optionally clear trapped interior neon-magenta holes (e.g., through archways, railings, fences)
    if clear_interior_holes:
        for y in range(h):
            row_off = y * w
            for x in range(w):
                idx = row_off + x
                if bg_mask[idx]:
                    continue
                r, g, b, a = px[x, y]
                if min(r, b) - g >= 58 and r >= 165 and b >= 165:
                    bg_mask[idx] = 1

    # Step 3: Remove soft 1-2px magenta fringe adjacent to bg_mask + despill remaining border pixels
    # First mark pixels with alpha=0 where bg_mask==1
    for y in range(h):
        row_off = y * w
        for x in range(w):
            if bg_mask[row_off + x]:
                px[x, y] = (0, 0, 0, 0)

    # Erode soft pinkish-magenta anti-aliased fringe (2 passes)
    for _ in range(2):
        to_clear = []
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a == 0:
                    continue
                # Check if touching transparent pixel
                touches_bg = False
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        nx, ny = x + dx, y + dy
                        if nx < 0 or ny < 0 or nx >= w or ny >= h or px[nx, ny][3] == 0:
                            touches_bg = True
                            break
                    if touches_bg:
                        break
                if not touches_bg:
                    continue
                # Any strong magenta/violet/hot-pink anti-aliased edge pixel gets cleanly trimmed or despilled
                mn_rb = min(r, b)
                if mn_rb - g >= 20 and r >= 100 and b >= 100:
                    to_clear.append((x, y))
                elif r >= 120 and b >= 115 and (r + b) * 0.5 - g >= 26:
                    to_clear.append((x, y))
        for x, y in to_clear:
            px[x, y] = (0, 0, 0, 0)

    # Despill ALL remaining pixels within 3px of transparency so zero magenta survives Lanczos resize
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            mn_rb = min(r, b)
            if mn_rb - g >= 14 and r >= 90 and b >= 90:
                # Replace magenta spill with clean neutral/neighbor color
                ng = min(255, int((r + b) * 0.5))
                nr = int(r * 0.80 + ng * 0.20)
                nb = int(b * 0.80 + ng * 0.20)
                px[x, y] = (nr, ng, nb, a)

    # Crop tight bounding box
    bbox = rgba.getbbox()
    if not bbox:
        raise ValueError("Cutout resulted in empty image!")
    cropped = rgba.crop(bbox)

    # Resize cleanly to @2x target dimensions preserving aspect ratio
    cw, ch = cropped.size
    if target_w and target_h:
        scale = min(target_w / cw, target_h / ch)
    elif target_w:
        scale = target_w / cw
    elif target_h:
        scale = target_h / ch
    else:
        scale = 1.0
    nw = max(8, int(round(cw * scale)))
    nh = max(8, int(round(ch * scale)))
    # Ensure even dimensions for crisp @2x logicalW/logicalH
    nw += nw % 2
    nh += nh % 2
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    # Final post-resize purity & Ocean cool-clamp pass
    rpx = resized.load()
    for y in range(nh):
        for x in range(nw):
            r, g, b, a = rpx[x, y]
            if a < 22:
                rpx[x, y] = (0, 0, 0, 0)
                continue
            # Solidify opaque body / eliminate lingering faint magenta fringe
            if min(r, b) - g >= 16 and r >= 95 and b >= 95:
                ng = min(255, max(g, int(min(r, b) - 6)))
                nr = min(r, ng + 10)
                nb = min(b, ng + 10)
                r, g, b = nr, ng, nb
            if is_ocean:
                r, g, b = clamp_ocean_cool_rgb(r, g, b)
            rpx[x, y] = (r, g, b, a)

    return resized


def split_2x2_sheet(src_img: Image.Image):
    w, h = src_img.size
    mx, my = w // 2, h // 2
    return [
        src_img.crop((0, 0, mx, my)),       # TL
        src_img.crop((mx, 0, w, my)),       # TR
        src_img.crop((0, my, mx, h)),       # BL
        src_img.crop((mx, my, w, h)),       # BR
    ]


def main():
    print("=== 1. PROCESSING 18 NANO BANANA 3 SEAMLESS TERRAIN TEXTURES ===")
    biome_specs = [
        ("temperate_earth", "v2_earth", False),
        ("abyssal_ocean", "v2_ocean", True),
        ("crimson_mars", "v2_mars", False),
    ]
    slots = ["base_ground", "rich_soil", "cliff_rock", "shore_sand", "cobble_plaza", "farmland_furrow"]
    bounce_report = {}

    for biome_id, prefix, is_ocean in biome_specs:
        out_dir = TERRAIN_DIR / biome_id
        out_dir.mkdir(parents=True, exist_ok=True)
        total_bytes = 0
        bounce_report[biome_id] = {}
        print(f"\n[{biome_id}]")
        for slot in slots:
            src_path = find_latest(f"{prefix}_{slot}")
            src_im = Image.open(src_path)
            # Slightly narrower seam blend on structured grids (plaza/furrows/cliffs) for maximum crispness
            sf = 0.11 if slot in ("cobble_plaza", "farmland_furrow", "cliff_rock") else 0.15
            tiled, avg_rgb = make_seamless_tile(src_im, size=512, is_ocean=is_ocean, seam_frac=sf)
            out_path = out_dir / f"{slot}.webp"
            # Adaptive WebP quality so each biome stays crisp & near/under ~500KB!
            q = 78 if slot in ("cliff_rock", "cobble_plaza", "farmland_furrow", "rich_soil") else 80
            tiled.save(out_path, "WEBP", quality=q, method=6)
            # Reload to verify exact post-WebP purity!
            reloaded = Image.open(out_path)
            tot, mag, warm = audit_image_purity(reloaded)
            if is_ocean and (warm > 0 or mag > 0):
                # Re-clamp slightly tighter if WebP chroma subsampling leaked 1-2px
                rl = reloaded.convert("RGB")
                px = rl.load()
                for yy in range(rl.height):
                    for xx in range(rl.width):
                        r, g, b = px[xx, yy]
                        nb = min(255, max(b, int(g * 0.98) + 8))
                        nr = max(0, min(r, nb - 20, g - 10))
                        px[xx, yy] = (nr, g, nb)
                rl.save(out_path, "WEBP", quality=q, method=6)
                reloaded = Image.open(out_path)
                tot, mag, warm = audit_image_purity(reloaded)
            sz = out_path.stat().st_size
            total_bytes += sz
            bounce_report[biome_id][slot] = avg_rgb
            print(f"  {slot:18s}: {sz/1024:6.1f} KB | avg={avg_rgb} | mag={mag} warm={warm}")
            assert mag == 0, f"Magenta leak in {out_path}: {mag}"
            if is_ocean:
                assert warm == 0, f"Ocean warm leak in {out_path}: {warm}"
        print(f"  TOTAL {biome_id}: {total_bytes/1024:.1f} KB")

    print("\n=== 2. PROCESSING NANO BANANA 3 HERO LANDMARKS, FARM PLOTS, CLUTTER & MARS BUILDINGS ===")
    manifest_path = PROPS_DIR / "hero_props.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    props_dict = manifest.get("props", {})

    # Single-object Hero Props: (key, src_prefix, target_w, target_h, anchorX, anchorY, is_ocean)
    single_specs = [
        ("hero_waterfall_earth", "hero_waterfall_earth", 340, 290, 0.50, 0.78, False),
        ("hero_waterfall_ocean", "hero_waterfall_ocean", 340, 290, 0.50, 0.78, True),
        ("hero_waterfall_mars", "hero_waterfall_mars", 340, 290, 0.50, 0.78, False),
        ("hero_wheat_field_earth", "hero_wheat_field_earth", 290, 200, 0.50, 0.56, False),
        ("hero_vineyard_earth", "hero_vineyard_earth", 290, 210, 0.50, 0.58, False),
        ("hero_kelp_garden_ocean", "hero_kelp_garden_ocean", 290, 205, 0.50, 0.56, True),
        ("hero_mars_greenhouse_plot", "hero_mars_greenhouse_plot", 290, 205, 0.50, 0.56, False),
        ("hero_plaza_fountain_earth", "hero_plaza_fountain_earth", 156, 156, 0.50, 0.72, False),
        ("hero_plaza_shrine_ocean", "hero_plaza_shrine_ocean", 168, 176, 0.50, 0.74, True),
        ("hero_plaza_relay_mars", "hero_plaza_relay_mars", 176, 200, 0.50, 0.76, False),
        ("mars_citadel", "hero_mars_citadel", 330, 320, 0.50, 0.78, False),
    ]

    for key, src_prefix, tw, th, ax, ay, is_ocean in single_specs:
        src_im = Image.open(find_latest(src_prefix))
        cut = chroma_key_cutout(src_im, target_w=tw, target_h=th, is_ocean=is_ocean)
        out_path = PROPS_DIR / f"{key}.webp"
        cut.save(out_path, "WEBP", quality=88, method=6)
        reloaded = Image.open(out_path)
        tot, mag, warm = audit_image_purity(reloaded)
        if mag > 0 or (is_ocean and warm > 0):
            # Strict pixel cleanup on reloaded WebP
            rl = reloaded.convert("RGBA")
            px = rl.load()
            for yy in range(rl.height):
                for xx in range(rl.width):
                    r, g, b, a = px[xx, yy]
                    if a < 20:
                        px[xx, yy] = (0, 0, 0, 0)
                        continue
                    if min(r, b) - g >= 20 and r >= 100 and b >= 100:
                        px[xx, yy] = (0, 0, 0, 0)
                        continue
                    if is_ocean:
                        r, g, b = clamp_ocean_cool_rgb(r, g, b)
                        px[xx, yy] = (r, g, b, a)
            rl.save(out_path, "WEBP", quality=88, method=6)
            reloaded = Image.open(out_path)
            tot, mag, warm = audit_image_purity(reloaded)

        w, h = reloaded.size
        props_dict[key] = {
            "url": f"./assets/terrain/props/{key}.webp",
            "w": w,
            "h": h,
            "logicalW": w // 2,
            "logicalH": h // 2,
            "anchorX": ax,
            "anchorY": ay,
        }
        print(f"  {key:28s}: {w:3d}x{h:3d} ({out_path.stat().st_size/1024:5.1f} KB) | mag={mag} warm={warm}")
        assert mag == 0, f"Magenta in {key}: {mag}"
        if is_ocean:
            assert warm == 0, f"Ocean warm in {key}: {warm}"

    # 2x2 Sheet Props: (src_prefix, is_ocean, [(key, tw, th, ax, ay), ...])
    sheet_specs = [
        (
            "hero_clutter_earth",
            False,
            [
                ("clutter_earth_crates", 108, 96, 0.50, 0.78),
                ("clutter_earth_boulders", 116, 98, 0.50, 0.78),
                ("clutter_earth_reeds", 112, 96, 0.50, 0.80),
                ("clutter_earth_obelisk", 104, 118, 0.50, 0.84),
            ],
        ),
        (
            "hero_clutter_ocean",
            True,
            [
                ("clutter_ocean_crates", 102, 96, 0.50, 0.78),
                ("clutter_ocean_boulders", 116, 98, 0.50, 0.78),
                ("clutter_ocean_reeds", 106, 108, 0.50, 0.82),
                ("clutter_ocean_lantern", 86, 116, 0.50, 0.86),
            ],
        ),
        (
            "hero_clutter_mars",
            False,
            [
                ("clutter_mars_solar", 112, 100, 0.50, 0.78),
                ("clutter_mars_boulders", 122, 102, 0.50, 0.78),
                ("clutter_mars_condenser", 86, 120, 0.50, 0.86),
                ("clutter_mars_rover", 112, 98, 0.50, 0.78),
            ],
        ),
        (
            "hero_earth_foliage_sheet",
            False,
            [
                ("prop_earth_cypress", 160, 186, 0.50, 0.86),
                ("prop_earth_thicket", 184, 168, 0.50, 0.84),
                ("prop_earth_ruins", 174, 174, 0.50, 0.82),
                ("prop_earth_jetty", 174, 134, 0.50, 0.72),
            ],
        ),
        (
            "hero_ocean_reef_sheet",
            True,
            [
                ("prop_ocean_reef_thicket", 178, 178, 0.50, 0.84),
                ("prop_ocean_ruins_arch", 174, 174, 0.50, 0.82),
                ("prop_ocean_hydro_vent", 160, 170, 0.50, 0.84),
                ("prop_ocean_jetty", 172, 138, 0.50, 0.72),
            ],
        ),
        (
            "hero_mars_habitat_sheet",
            False,
            [
                ("mars_habitat_dome", 176, 152, 0.50, 0.78),
                ("mars_dwelling", 168, 162, 0.50, 0.80),
                ("mars_biodome", 182, 164, 0.50, 0.78),
                ("mars_bazaar", 184, 158, 0.50, 0.78),
            ],
        ),
        (
            "hero_mars_industry_sheet",
            False,
            [
                ("mars_smelter", 186, 192, 0.50, 0.82),
                ("mars_windtower", 136, 196, 0.50, 0.84),
                ("mars_fortress", 206, 196, 0.50, 0.80),
                ("mars_watchtower", 136, 198, 0.50, 0.84),
            ],
        ),
    ]

    for src_prefix, is_ocean, quads in sheet_specs:
        sheet_im = Image.open(find_latest(src_prefix))
        parts = split_2x2_sheet(sheet_im)
        for part_im, (key, tw, th, ax, ay) in zip(parts, quads):
            cut = chroma_key_cutout(part_im, target_w=tw, target_h=th, is_ocean=is_ocean)
            out_path = PROPS_DIR / f"{key}.webp"
            cut.save(out_path, "WEBP", quality=88, method=6)
            reloaded = Image.open(out_path)
            tot, mag, warm = audit_image_purity(reloaded)
            if mag > 0 or (is_ocean and warm > 0):
                rl = reloaded.convert("RGBA")
                px = rl.load()
                for yy in range(rl.height):
                    for xx in range(rl.width):
                        r, g, b, a = px[xx, yy]
                        if a < 20:
                            px[xx, yy] = (0, 0, 0, 0)
                            continue
                        if min(r, b) - g >= 20 and r >= 100 and b >= 100:
                            px[xx, yy] = (0, 0, 0, 0)
                            continue
                        if is_ocean:
                            r, g, b = clamp_ocean_cool_rgb(r, g, b)
                            px[xx, yy] = (r, g, b, a)
                rl.save(out_path, "WEBP", quality=88, method=6)
                reloaded = Image.open(out_path)
                tot, mag, warm = audit_image_purity(reloaded)

            w, h = reloaded.size
            props_dict[key] = {
                "url": f"./assets/terrain/props/{key}.webp",
                "w": w,
                "h": h,
                "logicalW": w // 2,
                "logicalH": h // 2,
                "anchorX": ax,
                "anchorY": ay,
            }
            print(f"  {key:28s}: {w:3d}x{h:3d} ({out_path.stat().st_size/1024:5.1f} KB) | mag={mag} warm={warm}")
            assert mag == 0, f"Magenta in {key}: {mag}"
            if is_ocean:
                assert warm == 0, f"Ocean warm in {key}: {warm}"

    manifest["version"] = 2
    manifest["props"] = props_dict
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (SCRATCH_DIR / "nb3_bounce_report.json").write_text(json.dumps(bounce_report, indent=2), encoding="utf-8")

    # Build a crisp contact sheet of all new cutout props for immediate visual inspection!
    keys_sorted = sorted(props_dict.keys())
    cols = 7
    rows = math.ceil(len(keys_sorted) / cols)
    cell = 160
    sheet = Image.new("RGB", (cols * cell, rows * cell), (28, 36, 44))
    draw = ImageDraw.Draw(sheet)
    for idx, k in enumerate(keys_sorted):
        cx = (idx % cols) * cell
        cy = (idx // cols) * cell
        p_im = Image.open(PROPS_DIR / f"{k}.webp").convert("RGBA")
        sc = min((cell - 20) / p_im.width, (cell - 32) / p_im.height, 1.0)
        nw, nh = max(1, int(p_im.width * sc)), max(1, int(p_im.height * sc))
        p_sm = p_im.resize((nw, nh), Image.Resampling.LANCZOS)
        sheet.paste(p_sm, (cx + (cell - nw) // 2, cy + (cell - 24 - nh) // 2 + 4), p_sm)
        draw.text((cx + 6, cy + cell - 18), k[:22], fill=(220, 235, 245))
    sheet.save(SCRATCH_DIR / "nb3_props_contact_sheet.png")
    print(f"\nDONE! Saved {len(props_dict)} total Hero Props into {manifest_path}")
    print(f"Contact sheet: {SCRATCH_DIR / 'nb3_props_contact_sheet.png'}")


if __name__ == "__main__":
    main()
