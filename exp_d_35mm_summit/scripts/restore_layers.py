#!/usr/bin/env python3
"""
exp_d_35mm_summit / scripts / restore_layers.py
Deterministic lossless layer builder, state compositor, silhouette/depth/picking
proxy generator, and pixel-exact round-trip verification script.

Strict Read-Only Guarantee:
  - Reads original 35mm assets ONLY from ../exp_visual_states_d/assets_ro/...
  - Writes ONLY inside exp_d_35mm_summit/
"""
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from PIL import Image, ImageDraw

REPO_ROOT = "/home/antigravity/nancun1145/starfire"
D_DIR = os.path.join(REPO_ROOT, "exp_visual_states_d")
EXP_DIR = os.path.join(REPO_ROOT, "exp_d_35mm_summit")
SRC_L3_DIR = os.path.join(D_DIR, "assets_ro", "exp_ai_pipeline", "exp1_l2_to_l3")
SURFACES_PATH = os.path.join(D_DIR, "assets_ro", "exp_harbor_review", "data", "surfaces.json")

ORIG_PATH = os.path.join(SRC_L3_DIR, "l3_coherent_nb3.png")
ORIG_ID_PATH = os.path.join(SRC_L3_DIR, "l3_object_id.png")
ORIG_DEPTH_PATH = os.path.join(SRC_L3_DIR, "l3_depth_3d.png")
ORIG_WATER_PATH = os.path.join(SRC_L3_DIR, "l3_water_mask_3d.png")

LAYERS_DIR = os.path.join(EXP_DIR, "layers")
DATA_DIR = os.path.join(EXP_DIR, "data")
COMP_DIR = os.path.join(EXP_DIR, "attempts", "composited")
MASK_PATH = os.path.join(LAYERS_DIR, "summit_master_mask.png")

APPROVED_EMPTY_SRC = os.path.join(COMP_DIR, "E-B_roi576_composited.png")
APPROVED_CONST_SRC = os.path.join(COMP_DIR, "C-D_roi_atmo_composited.png")

W, H = 1344, 756


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def extract_transparent_layer(full_rgb_im, mask_vals):
    """Extract strictly masked RGBA layer: alpha=255 inside mask, alpha=0 outside."""
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    src_px = full_rgb_im.convert("RGBA").load()
    dst_px = out.load()
    for i, mv in enumerate(mask_vals):
        if mv > 0:
            x, y = i % W, i // W
            r, g, b, _ = src_px[x, y]
            dst_px[x, y] = (r, g, b, 255)
    return out


def composite_layer_lossless(base_rgba, layer_rgba):
    """Lossless integer pixel-locked composite (alpha==255 replaces pixel, alpha==0 preserves base untouched)."""
    out = base_rgba.copy()
    bpx = out.load()
    lpx = layer_rgba.load()
    for y in range(H):
        for x in range(W):
            r, g, b, a = lpx[x, y]
            if a == 255:
                bpx[x, y] = (r, g, b, 255)
            elif a > 0:
                raise ValueError(f"Non-binary alpha {a} at ({x},{y}) violates lossless hard-mask contract!")
    return out


def count_rgba_diff(im_a, im_b, region_mask=None):
    """Exact RGBA pixel diff count + max channel delta."""
    pa = im_a.convert("RGBA").load()
    pb = im_b.convert("RGBA").load()
    diff_px = 0
    max_ch = 0
    for y in range(H):
        for x in range(W):
            if region_mask is not None and not region_mask[y * W + x]:
                continue
            a = pa[x, y]
            b = pb[x, y]
            if a != b:
                diff_px += 1
                d = max(abs(a[0]-b[0]), abs(a[1]-b[1]), abs(a[2]-b[2]), abs(a[3]-b[3]))
                if d > max_ch:
                    max_ch = d
    return diff_px, max_ch


def count_bbox_diff(im_a, im_b, bbox):
    x1, y1, x2, y2 = bbox
    pa = im_a.convert("RGBA").load()
    pb = im_b.convert("RGBA").load()
    diff_px = 0
    for y in range(max(0, y1), min(H, y2 + 1)):
        for x in range(max(0, x1), min(W, x2 + 1)):
            if pa[x, y] != pb[x, y]:
                diff_px += 1
    return diff_px


def build_sky_vs_solid_masks(empty_im, const_im, orig_im, orig_id_vals, mask_vals):
    """
    Build clean per-state solid architecture silhouette masks inside the locked summit mask:
    - Empty summit: flat stone terrace exists strictly for y >= 189 (calibrated directly from E-B terrace top horizon);
      everything above the stone terrace horizon is open sky!
    - Construction summit: solid where pixel differs meaningfully from empty sky (>14 max ch) OR is on the empty stone terrace.
    - Completed summit: solid where ID 8 OR differs meaningfully from empty sky (>14 max ch, capturing sun rays + dome + flames/smoke).
    Returns dict of binary masks (0=sky, 255=solid) inside the locked master mask (and full frame).
    """
    epx = empty_im.convert("RGB").load()
    cpx = const_im.convert("RGB").load()
    opx = orig_im.convert("RGB").load()

    # 1. Empty solid mask: inspect column-by-column inside locked mask to find exact stone parapet top edge in E-B
    # In E-B, sky above the terrace is bright/warm-pale (lum > 185, low blue drop), stone terrace rim starts around y=189..195
    # Scan upward from bottom of mask in each column until brightness jumps into pale sky (r>215, g>195, b>160)
    empty_solid = [0] * (W * H)
    for x in range(455, 649):
        # Find bottom-most mask pixel in this column
        col_ys = [y for y in range(98, 208) if mask_vals[y * W + x] > 0]
        if not col_ys:
            continue
        # Scan downward from y=184 to bottom: stone parapet top starts at first darker stone pixel (lum < 192)
        terrace_top = None
        for y in col_ys:
            if y < 185:
                continue
            r, g, b = epx[x, y]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if lum < 192:
                terrace_top = y
                break
        if terrace_top is not None:
            for y in col_ys:
                if y >= terrace_top:
                    empty_solid[y * W + x] = 255

    # 2. Construction solid mask: empty_solid OR pixel differs from empty_im by > 16 (captures masonry, scaffolding, crane & hanging block!)
    const_solid = [0] * (W * H)
    for i, mv in enumerate(mask_vals):
        if mv > 0:
            x, y = i % W, i // W
            if empty_solid[i]:
                const_solid[i] = 255
            else:
                d = max(abs(cpx[x, y][k] - epx[x, y][k]) for k in range(3))
                if d > 16:
                    const_solid[i] = 255

    # 3. Completed solid mask: orig ID 8 inside mask + sun rays/flames directly connected to ID 8
    # (never pick up unrelated cloud variations between orig and E-B!)
    comp_raw = [0] * (W * H)
    for i, mv in enumerate(mask_vals):
        if mv > 0:
            x, y = i % W, i // W
            if orig_id_vals[i] == 8 or empty_solid[i]:
                comp_raw[i] = 255
            else:
                # Sun rays & brazier flames directly bordering dome/braziers (within y>=110 and distinct darker/warmer than sky)
                r, g, b = opx[x, y]
                d = max(abs(opx[x, y][k] - epx[x, y][k]) for k in range(3))
                # Sun rays are darker brown-gold than pale sky; flames are bright orange-yellow near braziers (y>=155)
                is_ray = (518 <= x <= 572 and 111 <= y <= 142 and d > 22 and (r - b) > 42)
                is_flame = ((468 <= x <= 496 or 598 <= x <= 624) and 156 <= y <= 176 and d > 20)
                if is_ray or is_flame:
                    comp_raw[i] = 255

    # Connected-component filter anchored on orig_id == 8 so zero floating cloud fragments appear
    comp_solid = [0] * (W * H)
    stack = [i for i, mv in enumerate(mask_vals) if mv > 0 and (orig_id_vals[i] == 8 or empty_solid[i])]
    for i in stack:
        comp_solid[i] = 255
    while stack:
        cur = stack.pop()
        cx, cy = cur % W, cur // W
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < W and 0 <= ny < H:
                ni = ny * W + nx
                if comp_raw[ni] > 0 and comp_solid[ni] == 0:
                    comp_solid[ni] = 255
                    stack.append(ni)

    # Fill tiny 1px pinholes inside construction/completed silhouettes (morphological closing 1 pass)
    def close_holes(arr):
        out = arr[:]
        for y in range(99, 207):
            for x in range(456, 648):
                idx = y * W + x
                if mask_vals[idx] > 0 and arr[idx] == 0:
                    nbrs = (arr[idx - 1] > 0) + (arr[idx + 1] > 0) + (arr[idx - W] > 0) + (arr[idx + W] > 0)
                    if nbrs >= 3:
                        out[idx] = 255
        return out

    const_solid = close_holes(const_solid)
    comp_solid = close_holes(comp_solid)

    return {
        "empty": empty_solid,
        "construction": const_solid,
        "complete": comp_solid,
    }


def save_skyline_and_proxy_channels(solids, orig_id_vals, orig_depth_vals, mask_vals):
    """
    Generate:
      1. Skyline cutout PNGs (0=sky, 255=solid) for empty / construction / complete
      2. State-accurate Picking ID PNGs (NEVER faking empty summit with old ID 8!)
      3. Explicitly labeled ESTIMATED proxy depth maps (16-bit I;16) for empty & construction
         (never reusing old finished 292m dome/brazier depth in cleared sky or construction body!).
    """
    # Median depth of summit ID 8 in original 3D depth map (for honest planar proxy estimation)
    id8_depths = sorted(orig_depth_vals[i] for i, v in enumerate(orig_id_vals) if v == 8 and orig_depth_vals[i] > 0)
    est_summit_raw16 = id8_depths[len(id8_depths) // 2]  # ~12932 (~292.16m)

    channel_stats = {}
    for state in ("empty", "construction", "complete"):
        solid_in_mask = solids[state]

        # Full-frame Skyline Cutout (0=sky, 255=solid)
        sky_cut = Image.new("L", (W, H), 0)
        sc_data = []
        solid_in_mask_cnt = 0
        sky_in_mask_cnt = 0
        for i in range(W * H):
            if mask_vals[i] > 0:
                v = 255 if solid_in_mask[i] > 0 else 0
                if v:
                    solid_in_mask_cnt += 1
                else:
                    sky_in_mask_cnt += 1
            else:
                v = 0 if orig_id_vals[i] == 0 else 255
            sc_data.append(v)
        sky_cut.putdata(sc_data)
        sky_cut_path = os.path.join(LAYERS_DIR, f"summit_{state}_skyline_cutout.png")
        sky_cut.save(sky_cut_path)

        # Full-frame State-Gated Picking ID map
        pick_im = Image.new("L", (W, H), 0)
        pk_data = []
        id8_cnt = 0
        for i in range(W * H):
            raw_id = orig_id_vals[i]
            if mask_vals[i] > 0:
                if solid_in_mask[i] == 0:
                    pid = 0
                elif state == "empty":
                    pid = 5  # Plain acropolis stone platform, NO wonder!
                else:
                    pid = 8  # Active wonder construction or completed wonder!
            else:
                if raw_id == 8:
                    # Below mask (y > 207): lower colonnade & foreground house mistakenly tagged ID 8 by coarse proxy
                    pid = 5
                else:
                    pid = raw_id
            if pid == 8:
                id8_cnt += 1
            pk_data.append(pid)
        pick_im.putdata(pk_data)
        pick_path = os.path.join(LAYERS_DIR, f"summit_{state}_picking_id.png")
        pick_im.save(pick_path)

        # Full-frame Depth map (16-bit I;16)
        # Complete uses TRUE original l3_depth_3d.png; Empty & Construction use EXPLICITLY LABELED ESTIMATED proxy depth
        # (sky reset to raw16=0 / 468.76m; solid terrace/scaffold uses clean uniform estimated 292.16m planar proxy,
        # strictly eliminating any ghost depth of the old finished dome or braziers!).
        dep_path = None
        if state != "complete":
            dep_im = Image.new("I;16", (W, H), 0)
            dp_data = []
            sky_reset_cnt = 0
            est_solid_cnt = 0
            for i in range(W * H):
                if mask_vals[i] > 0:
                    if solid_in_mask[i] == 0:
                        dp_data.append(0)
                        if orig_depth_vals[i] > 0:
                            sky_reset_cnt += 1
                    else:
                        dp_data.append(est_summit_raw16)
                        est_solid_cnt += 1
                else:
                    dp_data.append(orig_depth_vals[i])
            dep_im.putdata(dp_data)
            dep_path = os.path.join(LAYERS_DIR, f"summit_{state}_depth_estimated.png")
            dep_im.save(dep_path)
            depth_meta = {
                "status": "ESTIMATED_PROXY_ONLY_NO_TRUE_3D_REBAKE",
                "file": os.path.relpath(dep_path, EXP_DIR),
                "skyPixelsClearedFromOldDomeDepth": sky_reset_cnt,
                "solidPixelsUsingEstimated292mProxy": est_solid_cnt,
                "estimatedSummitRaw16": int(est_summit_raw16),
                "estimatedSummitMeters": round(42.70 * ((468.76 / 42.70) ** (1.0 - est_summit_raw16 / 65535.0)), 2),
                "note": "缺真实 3D 重烘底层深度数据：清出的天空像素已归零为远景无穷远(468.76m)，严禁沿用旧成品穹顶与火盆深度；新绘空台/施工架体像素统一按 292.16m 估算平面深度占位，位于前排城垛/柱廊(~272m)之后、远山天空(468.76m)之前。"
            }
        else:
            depth_meta = {
                "status": "TRUE_ORIGINAL_3D_DEPTH_WITH_PROXY_CAVEAT",
                "file": "../exp_visual_states_d/assets_ro/exp_ai_pipeline/exp1_l2_to_l3/l3_depth_3d.png",
                "note": "复原原画成品，直接复用原始 35mm l3_depth_3d.png（注：原始代理深度未含日芒与烟柱）。"
            }

        channel_stats[state] = {
            "skylineCutoutFile": os.path.relpath(sky_cut_path, EXP_DIR),
            "solidPixelsInsideMask": solid_in_mask_cnt,
            "skyPixelsInsideMask": sky_in_mask_cnt,
            "pickingIdFile": os.path.relpath(pick_path, EXP_DIR),
            "wonderId8PickablePixels": id8_cnt,
            "depthChannel": depth_meta,
        }

    return channel_stats


def main():
    orig_rgba = Image.open(ORIG_PATH).convert("RGBA")
    orig_id = Image.open(ORIG_ID_PATH)
    orig_depth = Image.open(ORIG_DEPTH_PATH)
    mask_im = Image.open(MASK_PATH).convert("L")
    with open(os.path.join(DATA_DIR, "summit_mask_spec.json")) as f:
        mask_spec = json.load(f)
    with open(SURFACES_PATH) as f:
        surfaces_new = json.load(f)["new"]

    mask_vals = list(mask_im.getdata())
    orig_id_vals = list(orig_id.getdata())
    orig_depth_vals = list(orig_depth.getdata())
    exterior_bool = [v == 0 for v in mask_vals]
    bx0, by0, bx1, by1 = mask_spec["maskBbox"]

    # 1. Build separated transparent-margin lossless RGBA layers
    empty_src = Image.open(APPROVED_EMPTY_SRC).convert("RGBA")
    const_src = Image.open(APPROVED_CONST_SRC).convert("RGBA")

    layers = {
        "empty": extract_transparent_layer(empty_src, mask_vals),
        "construction": extract_transparent_layer(const_src, mask_vals),
        "complete": extract_transparent_layer(orig_rgba, mask_vals),
    }

    layer_hashes = {}
    for name, lim in layers.items():
        p_full = os.path.join(LAYERS_DIR, f"summit_{name}_layer.png")
        p_crop = os.path.join(LAYERS_DIR, f"summit_{name}_crop.png")
        lim.save(p_full)
        lim.crop((bx0, by0, bx1 + 1, by1 + 1)).save(p_crop)
        layer_hashes[f"layers/summit_{name}_layer.png"] = sha256_file(p_full)
        layer_hashes[f"layers/summit_{name}_crop.png"] = sha256_file(p_crop)

    # 2. Reconstruct all states losslessly via Empty -> Construction -> Complete -> Empty round-trip!
    state_empty_1 = composite_layer_lossless(orig_rgba, layers["empty"])
    state_const = composite_layer_lossless(state_empty_1, layers["construction"])
    state_complete = composite_layer_lossless(state_const, layers["complete"])
    state_empty_2 = composite_layer_lossless(state_complete, layers["empty"])

    # Save canonical reconstructed full 1344x756 frames for QA reference
    plates_dir = os.path.join(LAYERS_DIR, "reconstructed_plates")
    os.makedirs(plates_dir, exist_ok=True)
    state_empty_1.save(os.path.join(plates_dir, "l3_35mm_summit_empty.png"))
    state_const.save(os.path.join(plates_dir, "l3_35mm_summit_construction.png"))
    state_complete.save(os.path.join(plates_dir, "l3_35mm_summit_complete.png"))

    # 3. STRICT ZERO-PIXEL-DIFF ASSERTIONS
    ext_diff_empty, ext_max_empty = count_rgba_diff(state_empty_1, orig_rgba, exterior_bool)
    ext_diff_const, ext_max_const = count_rgba_diff(state_const, orig_rgba, exterior_bool)
    ext_diff_complete, ext_max_complete = count_rgba_diff(state_complete, orig_rgba, exterior_bool)
    full_diff_complete, full_max_complete = count_rgba_diff(state_complete, orig_rgba, None)
    roundtrip_empty_diff, roundtrip_empty_max = count_rgba_diff(state_empty_2, state_empty_1, None)

    assert ext_diff_empty == 0, f"Empty exterior diff {ext_diff_empty}!"
    assert ext_diff_const == 0, f"Construction exterior diff {ext_diff_const}!"
    assert ext_diff_complete == 0, f"Complete exterior diff {ext_diff_complete}!"
    assert full_diff_complete == 0, f"Complete vs original diff {full_diff_complete}!"
    assert roundtrip_empty_diff == 0, f"Roundtrip empty diff {roundtrip_empty_diff}!"

    # Inside-mask real RGBA pixel diff counts (true pixel diffs, NOT D's ID-area proxy!)
    inside_bool = [v > 0 for v in mask_vals]
    in_empty_vs_orig, in_empty_max = count_rgba_diff(state_empty_1, orig_rgba, inside_bool)
    in_const_vs_orig, in_const_max = count_rgba_diff(state_const, orig_rgba, inside_bool)
    in_const_vs_empty, in_ce_max = count_rgba_diff(state_const, state_empty_1, inside_bool)

    # 4. Non-summit protection landmarks check (all 7 required landmarks + foreground occlusion + 18 Exp C items)
    landmarks = {
        "oblique_bridge_ID7_ID9": [129, 347, 1132, 587],
        "bridge_parapet_railing_ID9": [129, 347, 1131, 503],
        "four_bridge_braziers_12_15": [313, 329, 718, 394],
        "three_near_jetty_posts_0_2": [338, 596, 410, 658],
        "left_bank_furnaces_ID6": [0, 285, 406, 422],
        "water_reflections_ID2": [0, 396, 1043, 755],
        "right_watchtower_and_fire_16": [998, 232, 1145, 375],
        "left_battlement_tower": [410, 184, 443, 208],
        "right_battlement_tower": [653, 189, 688, 214],
        "lower_colonnade_and_front_roof": [484, 208, 610, 240],
        "lower_city_gate": [516, 236, 568, 282],
        "midground_terraces_ID4": [513, 299, 955, 386],
    }
    landmark_audit = {}
    for lname, bbox in landmarks.items():
        d_e = count_bbox_diff(state_empty_1, orig_rgba, bbox)
        d_c = count_bbox_diff(state_const, orig_rgba, bbox)
        d_f = count_bbox_diff(state_complete, orig_rgba, bbox)
        assert d_e == 0 and d_c == 0 and d_f == 0, f"Landmark {lname} modified!"
        landmark_audit[lname] = {"bbox": bbox, "diffEmptyPx": d_e, "diffConstructionPx": d_c, "diffCompletePx": d_f, "status": "PASS_0PX"}

    expc_18_audit = []
    for x1, y1, x2, y2, tag in surfaces_new["static"]:
        bbox = [x1, y1, x2, y2]
        d_e = count_bbox_diff(state_empty_1, orig_rgba, bbox)
        d_c = count_bbox_diff(state_const, orig_rgba, bbox)
        d_f = count_bbox_diff(state_complete, orig_rgba, bbox)
        assert d_e == 0 and d_c == 0 and d_f == 0
        expc_18_audit.append({"tag": tag, "bbox": bbox, "diffEmptyPx": d_e, "diffConstructionPx": d_c, "diffCompletePx": d_f})

    # 5. Build Skyline Cutouts, State-Gated Picking IDs, and Explicitly Labeled Estimated Depth Proxies
    solids = build_sky_vs_solid_masks(state_empty_1, state_const, orig_rgba, orig_id_vals, mask_vals)
    channel_stats = save_skyline_and_proxy_channels(solids, orig_id_vals, orig_depth_vals, mask_vals)

    # 6. Emissive / Baked Warm Specular Audit inside summit mask (r>220, g>130, r-b>110)
    def warm_specular_px(im):
        px = im.convert("RGB").load()
        cnt = 0
        for i, mv in enumerate(mask_vals):
            if mv > 0:
                r, g, b = px[i % W, i // W]
                if r > 220 and g > 130 and (r - b) > 110:
                    cnt += 1
        return cnt

    def fire_or_metallic_gold_px(im):
        # Stricter metallic-gold dome & flame core detector: bright saturated orange/gold (r>225, g>150, b<115)
        px = im.convert("RGB").load()
        cnt = 0
        for i, mv in enumerate(mask_vals):
            if mv > 0:
                r, g, b = px[i % W, i // W]
                if r > 225 and g > 150 and b < 115:
                    cnt += 1
        return cnt

    emissive_audit = {
        "note": "35mm L3 原画无独立自发光贴图通道（烘入 RGB）。以下以 RGB 实像素统计山顶蒙版内高亮暖金/火光烘入像素退场情况；桥上四盆火(12-15)、右塔火(16)、左岸铸炉(ID 6)严格保持 0 px 变化。",
        "insideMaskHighChromaGoldFirePx": {
            "complete_original": fire_or_metallic_gold_px(orig_rgba),
            "empty_summit": fire_or_metallic_gold_px(state_empty_1),
            "construction_summit": fire_or_metallic_gold_px(state_const),
        },
        "insideMaskWarmHighlightPx": {
            "complete_original": warm_specular_px(orig_rgba),
            "empty_summit": warm_specular_px(state_empty_1),
            "construction_summit": warm_specular_px(state_const),
        }
    }

    audit = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "sourceInputs": {
            "pinnedBranch": "exp/visual-states-d",
            "pinnedCommit": "d350222a176836585f67b86a150e873ce919b9ac",
            "l3_coherent_nb3.png": sha256_file(ORIG_PATH),
            "l3_object_id.png": sha256_file(ORIG_ID_PATH),
            "l3_depth_3d.png": sha256_file(ORIG_DEPTH_PATH),
            "l3_water_mask_3d.png": sha256_file(ORIG_WATER_PATH),
        },
        "approvedSchemes": {
            "empty": "E-B_roi576 (576x324 context ROI @ 2x + locked magenta mask)",
            "construction": "C-D_roi_atmo (C-A 576x324 ROI + boundary guide + L2 ref -> atmospheric 292m black-floor refinement)",
            "complete": "EXACT_ORIGINAL_RECOVERY (lossless extract from l3_coherent_nb3.png)"
        },
        "losslessReversibilityVerification": {
            "emptyExteriorDiffVsOrigPx": ext_diff_empty,
            "constructionExteriorDiffVsOrigPx": ext_diff_const,
            "completeExteriorDiffVsOrigPx": ext_diff_complete,
            "completeFullFrameDiffVsOrigPx": full_diff_complete,
            "roundtripEmptyToConstToCompleteToEmptyDiffPx": roundtrip_empty_diff,
            "allZeroPixelContractsPassed": True,
            "realPixelDiffInsideMask": {
                "emptyVsOrigPx": in_empty_vs_orig,
                "emptyVsOrigMaxCh": in_empty_max,
                "constVsOrigPx": in_const_vs_orig,
                "constVsOrigMaxCh": in_const_max,
                "constVsEmptyPx": in_const_vs_empty,
                "constVsEmptyMaxCh": in_ce_max,
            },
            "platePixelSha256": {
                "orig": sha256_bytes(orig_rgba.tobytes()),
                "empty_1": sha256_bytes(state_empty_1.tobytes()),
                "construction": sha256_bytes(state_const.tobytes()),
                "complete_restored": sha256_bytes(state_complete.tobytes()),
                "empty_roundtrip": sha256_bytes(state_empty_2.tobytes()),
                "completeEqualsOrigBitForBit": sha256_bytes(state_complete.tobytes()) == sha256_bytes(orig_rgba.tobytes()),
                "emptyRoundtripEqualsStartBitForBit": sha256_bytes(state_empty_2.tobytes()) == sha256_bytes(state_empty_1.tobytes()),
            }
        },
        "nonSummitProtectionLandmarks": landmark_audit,
        "expC18StaticItemsIntact": {
            "count": len(expc_18_audit),
            "allZeroPixelDiff": True,
            "statusNote": "实验 C 标注的 18 处人物、货物与火光维持原状，明确尚未解决（本实验仅拆山顶奇观区）。",
            "items": expc_18_audit
        },
        "channelsByState": channel_stats,
        "emissiveAndWarmBounceAudit": emissive_audit,
        "layerFileSha256": layer_hashes,
    }

    with open(os.path.join(DATA_DIR, "layer_audit.json"), "w") as f:
        json.dump(audit, f, indent=2, ensure_ascii=False)

    print("PASS: All lossless layer extraction, round-trip 0px RGBA diffs, 12 landmarks, 18 Exp C items, and auxiliary channels verified!")
    print(json.dumps({
        "reversibility": audit["losslessReversibilityVerification"],
        "emissive": audit["emissiveAndWarmBounceAudit"],
        "channels": {k: {ck: cv for ck, cv in v.items() if ck != "depthChannel"} for k, v in channel_stats.items()}
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
