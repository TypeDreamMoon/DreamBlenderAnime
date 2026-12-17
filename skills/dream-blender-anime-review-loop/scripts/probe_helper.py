"""Measure the evaluated effect of one helper's driven local translation.
Run in an isolated Blender background process. Never saves a scene.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np


def require(test, message):
    if not test:
        raise ValueError(message)


def evaluated(obj):
    return obj.evaluated_get(bpy.context.evaluated_depsgraph_get())


def sample(obj, rig, chain, scale):
    bpy.context.view_layer.update()
    mesh, arm = evaluated(obj), evaluated(rig)
    vertices = mesh.data.vertices
    require(len(vertices) == len(obj.data.vertices), "Vertex count changed")
    xyz = np.empty(len(vertices) * 3, dtype=np.float32)
    vertices.foreach_get("co", xyz)
    mat = np.array(mesh.matrix_world, dtype=float)
    pts = (xyz.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]) * scale
    mats = np.array([arm.matrix_world @ arm.pose.bones[n].matrix for n in chain])
    require(np.isfinite(pts).all() and np.isfinite(mats).all(), "Non-finite pose")
    return pts, mats


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mesh", required=True)
    p.add_argument("--helper", required=True)
    p.add_argument("--chain", nargs=3, required=True, help="Three main bone heads, proximal to distal")
    p.add_argument("--frames", type=float, nargs="+", required=True)
    p.add_argument("--mm-per-bu", type=float, required=True, help="Project scale in mm per Blender unit")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    require(bpy.app.background, "Run in background on an isolated copy")
    require(not a.out.exists() and a.out.suffix.lower() == ".json", "Use a fresh .json output")
    require(math.isfinite(a.mm_per_bu) and a.mm_per_bu > 0, "Check units")
    mesh = bpy.context.scene.objects[a.mesh]
    mods = [m for m in mesh.modifiers if m.show_viewport]
    require(mesh.type == "MESH" and len(mods) == 1 and mods[0].type == "ARMATURE",
            "Need a stable control mesh with one active armature modifier")
    rig = mods[0].object
    bone = rig.pose.bones[a.helper]
    require(rig.data.pose_position == "POSE" and rig.animation_data, "Need an evaluated pose")
    require(len(set(a.chain)) == 3 and a.helper not in a.chain, "Separate helper and main chain")
    drivers = [d for d in rig.animation_data.drivers
               if d.data_path == bone.path_from_id("location") and not d.mute]
    require(drivers and len(drivers) == len({d.array_index for d in drivers}),
            "Need distinct driven translation channels")
    vg = mesh.vertex_groups.get(a.helper)
    weights = {v.index: g.weight for v in mesh.data.vertices for g in v.groups
               if vg and g.group == vg.index and g.weight > 0}
    scene = bpy.context.scene
    report = dict(mesh=mesh.name, helper=bone.name, rig=rig.name, chain=a.chain,
                  action=getattr(rig.animation_data.action, "name", None),
                  mm_per_bu=a.mm_per_bu, weighted_vertices=len(weights),
                  deform=bone.bone.use_deform, channels=[d.array_index for d in drivers],
                  method="Full minus driven local translation zeroed, including downstream effects",
                  samples=[])
    for f in a.frames:
        frame = math.floor(f)
        scene.frame_set(frame, subframe=f-frame)
        ref, lock = sample(mesh, rig, a.chain, a.mm_per_bu)
        require(all(d.is_valid and d.driver.is_valid for d in drivers), "Invalid driver")
        initial = bone.location.copy()
        try:
            for d in drivers:
                d.mute = True
                bone.location[d.array_index] = 0
            rig.update_tag()
            zero, fixed = sample(mesh, rig, a.chain, a.mm_per_bu)
            off = evaluated(rig).pose.bones[a.helper]
            require(all(abs(off.location[d.array_index]) < 1e-8 for d in drivers),
                    "Channel override failed")
            require(np.allclose(lock, fixed, rtol=0, atol=1e-6), "Main chain moved during isolation")
        finally:
            bone.location = initial
            for d in drivers:
                d.mute = False
            rig.update_tag()
            scene.frame_set(frame, subframe=f-frame)
        restored, back = sample(mesh, rig, a.chain, a.mm_per_bu)
        error = float(np.linalg.norm(restored-ref, axis=1).max())
        require(error < 0.001 and np.allclose(lock, back, rtol=0, atol=1e-6), "Restore failed")
        u, v = np.diff(lock[:, :3, 3], axis=0)
        norm = np.linalg.norm(u) * np.linalg.norm(v)
        require(norm > 0, "Coincident chain heads")
        angle = math.degrees(math.acos(np.clip(u @ v / norm, -1, 1)))
        delta = ref - zero
        lengths = np.linalg.norm(delta, axis=1)
        peak = int(lengths.argmax()) if lengths.max() else None
        report["samples"].append(dict(frame=f, bend_deg=angle, local_location_bu=list(initial),
            peak_mm=float(lengths.max()), vertex=peak, weight=weights.get(peak),
            world_delta_mm=delta[peak].tolist() if peak is not None else None,
            count_over_0_001mm=int((lengths > 0.001).sum()), restore_error_mm=error))
    with a.out.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, allow_nan=False, indent=2)
    print("Wrote", a.out)


if __name__ == "__main__":
    main()
