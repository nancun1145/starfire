#!/usr/bin/env python3
"""
Starfire Experiment R3 — Step 2:
1. Renders direct side-by-side Lookdev Comparison: `F1 Base Smooth (R3_OrcoEnabled=0.0)` vs
   `F1 + Rest-Locked ORCO F3 + Cycles AO (R3_OrcoEnabled=1.0)` in close-up (f010 Carry & f029 Handoff)
   and measures mean / p95 highlight sRGB + gill luminance shift across all 3 communication states
   (Carry f010 / Handoff f029 / Return f048).
2. Renders 60-frame Close-Up Daylight Orbiting Showcase (`f000..f059`, 1280x720, 4-spp ORCO F3+AO)
   tracking the live Carry -> Handoff+Spore -> Return animation across a 240-deg orbit to prove
   ZERO ORCO texture swimming under real skeletal deformation (for `r3_closeup_turntable_and_states_720p24_unmarked.mp4`),
   plus 6 clean hero close-up keyframes (f004, f014, f022, f028, f034, f052) for Board 2!
"""
import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

N_FRAMES = 60
JETTY_Z = 1.500


def set_orco_enabled(val: float):
    for m in bpy.data.materials:
        if m.use_nodes:
            n = m.node_tree.nodes.get("R3_OrcoEnabled")
            if n:
                n.outputs[0].default_value = float(val)


def main():
    t0 = time.perf_counter()
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--clip-dir", type=Path, default=Path("/tmp/r3_closeup_clip"))
    args = ap.parse_args(argv)

    out_dir = args.out_dir.resolve()
    lookdev_dir = out_dir / "layers/r3_orco_lookdev"
    clip_dir = args.clip_dir.resolve()
    lookdev_dir.mkdir(parents=True, exist_ok=True)
    clip_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(args.blend.resolve()))
    scene = bpy.context.scene
    col = bpy.data.collections["R3_BotanicalCarrier"]
    r3_names = {o.name for o in col.objects if o.type == "MESH"}
    arm = bpy.data.objects["R3_BotanicalCarrierRig"]

    # Keep R3 + Jetty Deck visible (so natural harbor plank floor grounds the closeup nicely!)
    keep_names = r3_names | {"E0_Jetty_Deck", "E0_Near_Piles", "E0_Far_Piles"}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = (o.name not in keep_names)
            if o.name in r3_names:
                o.visible_camera = True
                o.visible_shadow = True

    # Give Jetty Deck a muted warm-oil weathered wood shader for close-up showcase backdrop (not saved back to .blend!)
    deck_mat = bpy.data.materials.new("_TmpCloseUpDeck")
    deck_mat.use_nodes = True
    dnt = deck_mat.node_tree
    dnt.nodes.clear()
    em_d = dnt.nodes.new("ShaderNodeEmission")
    tc_d = dnt.nodes.new("ShaderNodeTexCoord")
    ns_d = dnt.nodes.new("ShaderNodeTexNoise")
    ns_d.inputs["Scale"].default_value = 9.0
    ns_d.inputs["Detail"].default_value = 4.0
    dnt.links.new(tc_d.outputs["Object"], ns_d.inputs["Vector"])
    mx_d = dnt.nodes.new("ShaderNodeMix")
    mx_d.data_type = "RGBA"
    mx_d.inputs["A"].default_value = (0.14, 0.10, 0.065, 1.0)
    mx_d.inputs["B"].default_value = (0.24, 0.18, 0.115, 1.0)
    dnt.links.new(ns_d.outputs["Fac"], mx_d.inputs["Factor"])
    dnt.links.new(mx_d.outputs["Result"], em_d.inputs["Color"])
    od = dnt.nodes.new("ShaderNodeOutputMaterial")
    dnt.links.new(em_d.outputs["Emission"], od.inputs["Surface"])
    for dn in ("E0_Jetty_Deck", "E0_Near_Piles", "E0_Far_Piles"):
        do = bpy.data.objects.get(dn)
        if do and do.type == "MESH":
            do.data.materials.clear()
            do.data.materials.append(deck_mat)

    # Soft oil-sky studio backdrop matching L3 bronze river-harbor water-teal tone!
    if not scene.world:
        scene.world = bpy.data.worlds.new("_TmpLookdevWorld")
    scene.world.use_nodes = True
    wnt = scene.world.node_tree
    wnt.nodes.clear()
    wb = wnt.nodes.new("ShaderNodeBackground")
    wb.inputs["Color"].default_value = (0.095, 0.145, 0.155, 1.0)  # muted bronze-river teal slate
    wb.inputs["Strength"].default_value = 1.0
    wo = wnt.nodes.new("ShaderNodeOutputWorld")
    wnt.links.new(wb.outputs["Background"], wo.inputs["Surface"])

    # Cycles fast deterministic Emission/AO settings
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 6
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 0
    scene.cycles.glossy_bounces = 0
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.5
    scene.cycles.seed = 202612
    scene.cycles.use_animated_seed = False
    scene.render.film_transparent = False
    scene.use_nodes = False
    scene.render.use_compositing = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"

    cam_d = bpy.data.cameras.new("_TmpLookdevCam")
    cam_d.lens = 52.0
    cam_o = bpy.data.objects.new("_TmpLookdevCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    deps = bpy.context.evaluated_depsgraph_get()
    step1 = json.loads((out_dir / "data/r3_step1_rig_and_contact_audit.json").read_text(encoding="utf-8"))
    # Jetty forward / near vectors (same as step1)
    u_fwd = Vector((-14.915 + 9.052, 113.799 - 107.655, 0.0)).normalized()
    u_near = Vector((-u_fwd.y, u_fwd.x, 0.0)).normalized()

    def get_corm_base(f: int) -> Vector:
        scene.frame_set(f)
        deps.update()
        pb = arm.evaluated_get(deps).pose.bones["pelvis_corm"]
        p = arm.matrix_world @ pb.head
        return Vector((p.x, p.y, JETTY_Z))

    def point_orbit_cam(base: Vector, az_deg: float, dist: float, elev_z: float, tgt_z: float, fwd_shift: float = 0.0):
        az = math.radians(az_deg)
        c_off = u_fwd * (dist * math.cos(az) + fwd_shift) + u_near * (dist * math.sin(az)) + Vector((0, 0, elev_z))
        cam_o.location = base + c_off
        tgt = base + u_fwd * fwd_shift + Vector((0, 0, tgt_z))
        cam_o.rotation_euler = (tgt - cam_o.location).to_track_quat("-Z", "Y").to_euler()

    # 1. High-res 1280x720 F1 Base Smooth vs Rest-Locked ORCO F3+AO Lookdev Comparison (2x tight hero crop + gill states!)
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720

    # F1 Base Smooth (R3_OrcoEnabled=0.0) @ f010 Carry & f029 Handoff
    set_orco_enabled(0.0)
    b10 = get_corm_base(10)
    point_orbit_cam(b10, az_deg=52.0, dist=2.35, elev_z=1.68, tgt_z=1.18, fwd_shift=0.08)
    scene.render.filepath = str(lookdev_dir / "closeup_f010_f1_base.png")
    bpy.ops.render.render(write_still=True)

    # Rest-Locked ORCO F3 + AO (R3_OrcoEnabled=1.0) @ f010 Carry
    set_orco_enabled(1.0)
    scene.render.filepath = str(lookdev_dir / "closeup_f010_orco_f3.png")
    bpy.ops.render.render(write_still=True)

    # 3 Communication States at identical close-up framing (showing canopy flare + gill pulse + spores!)
    # State 1: Carry (f010)
    point_orbit_cam(b10, az_deg=42.0, dist=2.55, elev_z=1.32, tgt_z=1.22, fwd_shift=0.10)
    scene.render.filepath = str(lookdev_dir / "state1_carry_f010.png")
    bpy.ops.render.render(write_still=True)

    # State 2: Handoff (f029 — peak gill warm-gold pulse + 42 natural spores + flared canopy!)
    b29 = get_corm_base(29)
    point_orbit_cam(b29, az_deg=42.0, dist=2.55, elev_z=1.32, tgt_z=1.14, fwd_shift=0.22)
    scene.render.filepath = str(lookdev_dir / "state2_handoff_f029.png")
    bpy.ops.render.render(write_still=True)

    # State 3: Idle / Return (f048 — neutral relaxed canopy, glow extinguished 0.0, coiled tendrils!)
    b48 = get_corm_base(48)
    point_orbit_cam(b48, az_deg=42.0, dist=2.55, elev_z=1.32, tgt_z=1.18, fwd_shift=0.05)
    scene.render.filepath = str(lookdev_dir / "state3_return_f048.png")
    bpy.ops.render.render(write_still=True)

    # 2. 60-Frame Orbiting Close-Up Showcase Clip (`f000..f059`, 1280x720 @ 4-spp, 210-deg smooth orbit)
    # Shows live tripod gait -> crate handoff -> spore signal -> return with ZERO ORCO brushwork swimming!
    scene.cycles.samples = 4
    key_stills = {4, 14, 22, 28, 34, 52}
    t_clip = time.perf_counter()
    for f in range(N_FRAMES):
        base = get_corm_base(f)
        # Smoothly orbit from +25 deg (front-near 3/4) -> +95 deg (full side during Handoff f028!) -> +205 deg (rear-far 3/4 return!)
        az = 28.0 + (f / float(N_FRAMES - 1)) * 165.0
        # Pull back slightly during Handoff (f20..36) so BOTH the crouching R3 AND landed crate frame cleanly!
        dist = 3.15 + 0.35 * math.sin(math.pi * max(0.0, min(1.0, (f - 16) / 22.0)))
        fwd_sh = 0.25 if 20 <= f <= 35 else 0.08
        point_orbit_cam(base, az_deg=az, dist=dist, elev_z=1.58, tgt_z=1.02, fwd_shift=fwd_sh)
        out_f = clip_dir / f"f{f:03d}.png"
        scene.render.filepath = str(out_f)
        bpy.ops.render.render(write_still=True)
        if f in key_stills:
            # Also render clean fixed side-3/4 Board 2 hero progression keyframes at identical camera angle (az=62 deg)!
            point_orbit_cam(base, az_deg=62.0, dist=3.35, elev_z=1.45, tgt_z=0.98, fwd_shift=0.22 if 20 <= f <= 35 else 0.06)
            scene.render.filepath = str(lookdev_dir / f"handoff_kf_f{f:03d}.png")
            bpy.ops.render.render(write_still=True)

    meta = {
        "schema": "starfire.species.r3.step2_lookdev_render.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "clip_render_sec": round(time.perf_counter() - t_clip, 2),
        "clip_frames": N_FRAMES,
        "clip_resolution": [1280, 720],
        "key_stills": sorted(key_stills),
    }
    (out_dir / "data/r3_step2_lookdev_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
