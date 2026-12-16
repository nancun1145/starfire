#!/usr/bin/env python3
"""
H8b Step 3: Render Shot 2 Dynamic 96-Frame (4.00 s @ 24 fps) Sector Orbit
for strictly co-sourced T9 Thin-Line Anti-Flicker comparison:
  - Variant O0: Ungoverned sub-pixel thin trusses (r_fine=0.00042) + sharp specular
                (spec_exp=180, spec_gain=3.2) + low sampling (2 spp, animated seed, filter 0.65)
  - Variant O1: Root-cause governed (r_fine=0.00145, clamped satin spec_exp=22/gain=0.68,
                deterministic seed=0, 8 spp, filter 1.50) + native 32-bit OPEN_EXR_MULTILAYER
                passes preserving ALL 4 Vector channels (backward X,Y + forward Z,W), Depth, and IndexOB!

Static/Dynamic Separation:
  - 01_Star_And_Corona is hidden during dynamic swarm rendering (film_transparent=True);
    dynamic RGBA is composited over the frozen 16-spp static star+space plate
    (`h8b_shot2_star_space_plate_720p.png`), guaranteeing 0 LSB static background drift!
"""

import argparse
import json
import sys
import time
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step2_build_dyson_swarm_scene import build_hero_fine_truss_mesh


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--variant", choices=["O0", "O1"], required=True)
    ap.add_argument("--frame-start", type=int, default=0)
    ap.add_argument("--frame-end", type=int, default=95)
    ap.add_argument("--samples-override", type=int, default=0)
    return ap.parse_args(argv)


def set_collection_render(name, visible):
    if name in bpy.data.collections:
        col = bpy.data.collections[name]
        col.hide_render = not visible
        for obj in col.objects:
            obj.hide_render = not visible


def set_shader_param(mat_name, node_name, value):
    mat = bpy.data.materials.get(mat_name)
    if mat and mat.use_nodes and mat.node_tree:
        nd = mat.node_tree.nodes.get(node_name)
        if nd and nd.outputs:
            nd.outputs[0].default_value = value


def set_ao_samples(n):
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree:
            for nd in mat.node_tree.nodes:
                if nd.type == "AMBIENT_OCCLUSION":
                    nd.samples = n


def configure_png_sidecar_compositor(scene, rgba_dir):
    """Output Filmic-graded 8-bit RGBA PNG alongside native 32-bit OPEN_EXR_MULTILAYER."""
    scene.use_nodes = True
    scene.render.use_compositing = True
    nt = scene.node_tree
    nt.nodes.clear()

    rl = nt.nodes.new("CompositorNodeRLayers")
    rl.location = (-300, 0)

    comp = nt.nodes.new("CompositorNodeComposite")
    comp.location = (220, 140)
    nt.links.new(rl.outputs["Image"], comp.inputs["Image"])

    fo = nt.nodes.new("CompositorNodeOutputFile")
    fo.location = (220, -100)
    fo.base_path = str(Path(rgba_dir).resolve()) + "/"
    fo.format.file_format = "PNG"
    fo.format.color_mode = "RGBA"
    fo.format.color_depth = "8"
    fo.file_slots[0].path = "f###"
    nt.links.new(rl.outputs["Image"], fo.inputs[0])


def main():
    t0 = time.perf_counter()
    args = parse_args()
    out_dir = Path(args.out_dir)
    orbit_dir = out_dir / "dyson_orbit_96f"

    bpy.ops.wm.open_mainfile(filepath=str(Path(args.blend).resolve()))
    scene = bpy.context.scene
    scene.camera = bpy.data.objects["Cam_H8b_Shot2_HeroSectorCloseUp"]

    set_collection_render("01_Star_And_Corona", False)
    set_collection_render("02_Dyson_Swarm_Bands", True)
    set_collection_render("03_Hero_Sector_Truss_Detail", True)

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.use_motion_blur = False  # REQUIRED for Cycles true 4-ch Vector pass!

    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_persistent_data = True
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.pixel_filter_type = "GAUSSIAN"

    vl = scene.view_layers[0]
    vl.use_pass_z = True
    vl.use_pass_object_index = True
    vl.use_pass_vector = True

    mat_truss = bpy.data.materials["Mat_Truss_Graphite"]
    mat_ceramic = bpy.data.materials["Mat_Ceramic_BoneWhite"]

    if args.variant == "O0":
        r_fine, r_chord = 0.00042, 0.0020
        build_hero_fine_truss_mesh("Mesh_Hero_Fine_Truss_Struts", 3.20, mat_truss, mat_ceramic, r_fine=r_fine, r_chord=r_chord)
        set_shader_param("Mat_Truss_Graphite", "Param_SpecExp", 180.0)
        set_shader_param("Mat_Truss_Graphite", "Param_SpecGain", 3.20)
        set_shader_param("Mat_OchreSail_Gold", "Param_SpecExp", 140.0)
        set_shader_param("Mat_OchreSail_Gold", "Param_SpecGain", 2.40)
        set_ao_samples(1)
        scene.cycles.samples = args.samples_override if args.samples_override > 0 else 2
        scene.cycles.seed = 0
        scene.cycles.use_animated_seed = True
        scene.cycles.filter_width = 0.65
        scene.use_nodes = False
        scene.render.use_compositing = False
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "8"
        rgba_dir = orbit_dir / "O0_rgba"
        rgba_dir.mkdir(parents=True, exist_ok=True)
        exr_dir = None
    else:
        r_fine, r_chord = 0.00145, 0.0038
        build_hero_fine_truss_mesh("Mesh_Hero_Fine_Truss_Struts", 3.20, mat_truss, mat_ceramic, r_fine=r_fine, r_chord=r_chord)
        set_shader_param("Mat_Truss_Graphite", "Param_SpecExp", 22.0)
        set_shader_param("Mat_Truss_Graphite", "Param_SpecGain", 0.68)
        set_shader_param("Mat_OchreSail_Gold", "Param_SpecExp", 28.0)
        set_shader_param("Mat_OchreSail_Gold", "Param_SpecGain", 0.78)
        # 8 spatial AA samples * 1 AO ray/sample = 8 stratified AO rays/px, deterministic seed=0, ~2x faster!
        set_ao_samples(1)
        scene.cycles.samples = args.samples_override if args.samples_override > 0 else 8
        scene.cycles.seed = 0
        scene.cycles.use_animated_seed = False
        scene.cycles.filter_width = 1.50

        # Native OPEN_EXR_MULTILAYER preserves ALL 4 Vector channels (X,Y,Z,W) + Depth + IndexOB!
        scene.render.image_settings.file_format = "OPEN_EXR_MULTILAYER"
        scene.render.image_settings.color_depth = "32"
        scene.render.image_settings.exr_codec = "ZIP"
        rgba_dir = orbit_dir / "O1_rgba"
        rgba_dir.mkdir(parents=True, exist_ok=True)
        exr_dir = orbit_dir / "raw_exr"
        exr_dir.mkdir(parents=True, exist_ok=True)
        configure_png_sidecar_compositor(scene, rgba_dir)

    frame_times = []
    for f in range(args.frame_start, args.frame_end + 1):
        tf = time.perf_counter()
        scene.frame_set(f)
        if exr_dir is not None:
            scene.render.filepath = str((exr_dir / f"f{f:03d}.exr").resolve())
        else:
            scene.render.filepath = str((rgba_dir / f"f{f:03d}.png").resolve())
        bpy.ops.render.render(write_still=True)
        dt = round(time.perf_counter() - tf, 2)
        frame_times.append(dt)
        if f in (args.frame_start, args.frame_end) or (f - args.frame_start) % 12 == 0:
            print(f"[{args.variant}] frame {f:03d}/{args.frame_end:03d} rendered in {dt:.2f}s (avg {sum(frame_times)/len(frame_times):.2f}s/f)", flush=True)

    elapsed = round(time.perf_counter() - t0, 2)
    audit = {
        "schema": f"starfire.h8b.step3_render_{args.variant}_audit.v1",
        "variant": args.variant,
        "frame_start": args.frame_start,
        "frame_end": args.frame_end,
        "frame_count": len(frame_times),
        "samples": scene.cycles.samples,
        "ao_samples_per_primary": 1,
        "use_animated_seed": scene.cycles.use_animated_seed,
        "seed": scene.cycles.seed,
        "filter_width": round(scene.cycles.filter_width, 3),
        "r_fine": r_fine,
        "r_chord": r_chord,
        "elapsed_sec": elapsed,
        "avg_sec_per_frame": round(sum(frame_times) / max(1, len(frame_times)), 2),
        "exr_passes_exported": exr_dir is not None,
    }
    audit_path = out_dir / "data" / f"h8b_step3_render_{args.variant}_audit.json"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(f"=== H8B STEP 3 ({args.variant}) RENDER COMPLETE ===")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
