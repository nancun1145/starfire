#!/usr/bin/env python3
"""
H8b Step 2b: Render High-Quality Tier B Stills (Shot 1 720p & 1080p, Shot 2 720p),
Geometry Lock Masks (for Controlled Local F2 Tier C), and the Frozen 0-LSB
Star+Corona+Cosmic-Oil Background Plate for the 96f Shot 2 Orbit.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import bpy


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--hero-frame", type=int, default=42)
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--ao-samples", type=int, default=4)
    return ap.parse_args(argv)


def set_ao_samples(n):
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree:
            for nd in mat.node_tree.nodes:
                if nd.type == "AMBIENT_OCCLUSION":
                    nd.samples = n


def set_collection_render(name, visible):
    if name in bpy.data.collections:
        col = bpy.data.collections[name]
        col.hide_render = not visible
        for obj in col.objects:
            obj.hide_render = not visible


def render_still(scene, cam_name, w, h, filepath, transparent=False, samples=16):
    scene.camera = bpy.data.objects[cam_name]
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.cycles.samples = samples
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.cycles.use_denoising = False
    scene.cycles.filter_width = 1.50
    scene.render.filepath = str(Path(filepath).resolve())
    t0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    return round(time.perf_counter() - t0, 2)


def main():
    t_all = time.perf_counter()
    args = parse_args()
    out_dir = Path(args.out_dir)
    stills_dir = out_dir / "dyson_stills"
    orbit_dir = out_dir / "dyson_orbit_96f"
    masks_dir = out_dir / "scratch" / "tierc_masks"
    for d in (stills_dir, orbit_dir, masks_dir):
        d.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(Path(args.blend).resolve()))
    scene = bpy.context.scene
    scene.frame_set(args.hero_frame)
    scene.cycles.use_persistent_data = True
    set_ao_samples(args.ao_samples)

    timings = {}

    # 1. Full Tier B Stills (All collections visible, opaque RGB)
    set_collection_render("01_Star_And_Corona", True)
    set_collection_render("02_Dyson_Swarm_Bands", True)
    set_collection_render("03_Hero_Sector_Truss_Detail", True)

    timings["shot1_tierB_720p"] = render_still(
        scene, "Cam_H8b_Shot1_SystemEstablishing", 1280, 720,
        stills_dir / "h8b_shot1_tierB_720p.png", transparent=False, samples=args.samples
    )
    timings["shot1_tierB_1080p"] = render_still(
        scene, "Cam_H8b_Shot1_SystemEstablishing", 1920, 1080,
        stills_dir / "h8b_shot1_tierB_1080p.png", transparent=False, samples=args.samples
    )
    timings["shot2_tierB_720p"] = render_still(
        scene, "Cam_H8b_Shot2_HeroSectorCloseUp", 1280, 720,
        stills_dir / "h8b_shot2_tierB_720p.png", transparent=False, samples=args.samples
    )

    # 2. Frozen Static Star + Corona + Deep-Space Oil Plate for Shot 2 96f Orbit (0 LSB static separation!)
    set_collection_render("01_Star_And_Corona", True)
    set_collection_render("02_Dyson_Swarm_Bands", False)
    set_collection_render("03_Hero_Sector_Truss_Detail", False)
    timings["shot2_static_star_space_plate_720p"] = render_still(
        scene, "Cam_H8b_Shot2_HeroSectorCloseUp", 1280, 720,
        orbit_dir / "h8b_shot2_star_space_plate_720p.png", transparent=False, samples=args.samples
    )
    # Also render Shot 1 star+space alone (for clean geometry-locked Tier C star protection!)
    timings["shot1_star_space_only_720p"] = render_still(
        scene, "Cam_H8b_Shot1_SystemEstablishing", 1280, 720,
        masks_dir / "shot1_star_space_only_720p.png", transparent=False, samples=8
    )

    # 3. Transparent Dyson Swarm RGBA Silhouettes (for exact geometry-locked Tier C F2 masking!)
    set_collection_render("01_Star_And_Corona", False)
    set_collection_render("02_Dyson_Swarm_Bands", True)
    set_collection_render("03_Hero_Sector_Truss_Detail", True)
    timings["shot1_swarm_rgba_720p"] = render_still(
        scene, "Cam_H8b_Shot1_SystemEstablishing", 1280, 720,
        masks_dir / "shot1_swarm_rgba_720p.png", transparent=True, samples=8
    )
    timings["shot1_swarm_rgba_1080p"] = render_still(
        scene, "Cam_H8b_Shot1_SystemEstablishing", 1920, 1080,
        masks_dir / "shot1_swarm_rgba_1080p.png", transparent=True, samples=8
    )
    timings["shot2_swarm_rgba_720p"] = render_still(
        scene, "Cam_H8b_Shot2_HeroSectorCloseUp", 1280, 720,
        masks_dir / "shot2_swarm_rgba_720p.png", transparent=True, samples=8
    )

    audit = {
        "schema": "starfire.h8b.step2b_tierB_stills_audit.v1",
        "elapsed_sec": round(time.perf_counter() - t_all, 2),
        "hero_frame": args.hero_frame,
        "samples": args.samples,
        "ao_samples": args.ao_samples,
        "timings_sec": timings,
    }
    (out_dir / "data" / "h8b_step2b_tierB_stills_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print("=== H8B STEP 2B TIER B STILLS COMPLETE ===")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
