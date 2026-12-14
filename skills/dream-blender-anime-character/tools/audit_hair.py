"""Headless Blender check of evaluated hair meshes. Never saves a .blend.

blender -b --disable-autoexec file.blend --python-exit-code 1 -P audit_hair.py --
    --hair "Hair.*" --against "Head" --poses poses.json --report new.json

Without --hair, list mesh names and numeric scene properties. A poses file is
a JSON object mapping labels to sets of numeric scene custom properties.
"""
import argparse
from fnmatch import fnmatchcase
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


def collect(data, field, width, dtype):
    values = np.empty(len(data) * width, dtype=dtype)
    if values.size:
        data.foreach_get(field, values)
    return values.reshape(-1, width)


def match(objects, patterns):
    found = {}
    for pattern in patterns:
        hits = [o for o in objects if fnmatchcase(o.name, pattern)]
        if not hits:
            raise ValueError(f"no mesh matches {pattern!r} in active view layer")
        found.update({o.name: o for o in hits})
    return list(found.values())


def check_quads(mesh, xyz, tris, parent, groups):
    size = collect(mesh.polygons, "loop_total", 1, np.int32).ravel()
    starts = collect(mesh.polygons, "loop_start", 1, np.int32).ravel()
    ids = np.flatnonzero(size == 4)
    out = {"count": int(len(ids))}
    if not len(ids):
        return out
    corners = collect(mesh.loops, "vertex_index", 1, np.int32).ravel()
    grid = xyz[corners[starts[ids, None] + np.arange(4)]]
    score = np.ones(len(ids))
    for i in (0, 1):
        a, b, c, d = np.roll(grid, -i, axis=1).transpose(1, 0, 2)
        left, right = np.cross(b-a, c-a), np.cross(c-a, d-a)
        n = np.linalg.norm(left, axis=1) * np.linalg.norm(right, axis=1)
        dot = np.divide((left*right).sum(axis=1), n, where=n > 0, out=np.full_like(n, -1.))
        score = np.minimum(score, dot)
    bad = ids[score <= 0]
    out.update(min_split_dot=float(score.min()), suspect_count=int(len(bad)),
               suspect_face_ids=bad[:8].tolist())
    # Report the split actually used by Blender, separately from the worst split.
    for index in bad[:8]:
        tri = tris[parent == index]
        a, b, c = xyz[tri].transpose(1, 0, 2)
        n0, n1 = np.cross(b-a, c-a)
        scale = np.linalg.norm(n0) * np.linalg.norm(n1)
        vertices = corners[starts[index] + np.arange(4)]
        names = sorted({groups[g.group].name for v in vertices for g in mesh.vertices[int(v)].groups
                        if g.weight > 0 and g.group < len(groups)})
        out.setdefault("suspect_examples", []).append(dict(
            face=int(index), actual_split_dot=float(n0 @ n1 / scale) if scale else None,
            world_center_bu=xyz[vertices].mean(axis=0).tolist(), vertex_groups=names))
    return out


def check_uv(mesh):
    layer = mesh.uv_layers.active
    if layer is None:
        return None
    uv = collect(layer.data, "uv", 2, np.float32).astype(float)
    if not np.isfinite(uv).all():
        raise ValueError(f"{mesh.name}: non-finite UV")
    ids = collect(mesh.loop_triangles, "loops", 3, np.int32)
    a, b, c = uv[ids].transpose(1, 0, 2)
    x, y = (b-a).T
    u, v = (c-a).T
    sign = x*v - y*u
    return dict(name=layer.name, collapsed_triangles=int((sign == 0).sum()),
                negative_triangles=int((sign < 0).sum()),
                outside_unit_loops=int(np.any((uv < 0) | (uv > 1), axis=1).sum()))


def sample(obj, graph, inspect):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        if not len(mesh.loop_triangles):
            raise ValueError(f"{obj.name}: no evaluated faces")
        matrix = np.array(evaluated.matrix_world, dtype=float)
        xyz = collect(mesh.vertices, "co", 3, np.float32) @ matrix[:3, :3].T + matrix[:3, 3]
        if not np.isfinite(xyz).all():
            raise ValueError(f"{obj.name}: non-finite position")
        tris = collect(mesh.loop_triangles, "vertices", 3, np.int32)
        parent = collect(mesh.loop_triangles, "polygon_index", 1, np.int32).ravel()
        info = {}
        if inspect:
            a, b, c = xyz[tris].transpose(1, 0, 2)
            zero = np.linalg.norm(np.cross(b-a, c-a), axis=1) == 0
            info = dict(vertices=len(xyz), faces=len(mesh.polygons), triangles=len(tris),
                        quads=check_quads(mesh, xyz, tris, parent, evaluated.vertex_groups),
                        zero_area_triangles=int(zero.sum()),
                        active_uv=check_uv(mesh))
        tree = BVHTree.FromPolygons(xyz.tolist(), tris.tolist(), all_triangles=True)
        return tree, tris, parent, xyz, info
    finally:
        evaluated.to_mesh_clear()


def overlaps(a, b):
    tree, tris, parents = a[:3]
    other, _, target = b[:3]
    examples, count = [], 0
    for i, j in tree.overlap(other):
        if a is b and (i >= j or parents[i] == parents[j] or not set(tris[i]).isdisjoint(tris[j])):
            continue
        count += 1
        if len(examples) < 5:
            examples.append([int(parents[i]), int(target[j])])
    return count, examples


def distinct(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError(f"duplicate key {k!r} in poses")
        result[k] = v
    return result


def load_poses(path, scene):
    spec = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=distinct) if path else {}
    if not isinstance(spec, dict) or "saved" in spec or (path and not spec):
        raise ValueError("expected named poses. 'saved' is reserved")
    originals = {}
    for name, values in spec.items():
        if not name.strip() or not isinstance(values, dict) or not values:
            raise ValueError("each named pose needs a non-empty property map")
        for k, v in values.items():
            if type(scene.get(k)) not in (int, float) or type(v) not in (int, float) or not math.isfinite(v):
                raise ValueError(f"{name}: unknown or non-numeric scene property {k!r} or value")
            opts = scene.id_properties_ui(k).as_dict()
            if not opts.get("min", -math.inf) <= v <= opts.get("max", math.inf):
                raise ValueError(f"{name}: {k!r} outside property range")
            if type(scene[k]) is int and int(v) != v:
                raise ValueError(f"{name}: {k!r} needs an integer")
            originals[k] = scene[k]
            values[k] = type(scene[k])(v)
    return {"saved": {}, **spec}, originals


def run(args):
    context = bpy.context
    scene = context.scene
    meshes = [o for o in context.view_layer.objects if o.type == 'MESH']
    props = {k: scene[k] for k in scene.keys() if type(scene[k]) in (int, float)}
    result = dict(file=bpy.data.filepath, blender=bpy.app.version_string,
                  scene=scene.name, frame=scene.frame_current)
    if not args.hair:
        if args.against or args.poses or args.strict:
            raise ValueError("pass --hair for geometry checks")
        return dict(result, meshes=[o.name for o in meshes], numeric_scene_properties=props)
    hair, targets = match(meshes, args.hair), match(meshes, args.against)
    if set(hair) & set(targets):
        raise ValueError("hair and collision targets overlap in selection")
    poses, defaults = load_poses(args.poses, scene)
    result.update(hair=[o.name for o in hair], against=[o.name for o in targets],
                  samples=[], flagged=[])
    baseline = {}

    def set_pose(changes):
        for k, v in changes.items():
            scene[k] = v
        if changes:
            scene.update_tag()
        context.view_layer.update()

    try:
        for name, changes in poses.items():
            set_pose({**defaults, **changes} if changes else {})
            graph = context.evaluated_depsgraph_get()
            samples = {o: sample(o, graph, o in hair) for o in hair + targets}
            checked, contacts = {}, []
            for index, o in enumerate(hair):
                _, _, _, xyz, info = samples[o]
                if name == "saved":
                    baseline[o] = xyz
                elif xyz.shape == baseline[o].shape:
                    info["max_vertex_delta_bu"] = float(np.linalg.norm(xyz-baseline[o], axis=1).max())
                checked[o.name] = info
                for other in hair[index:] + targets:
                    n, examples = overlaps(samples[o], samples[other])
                    if n:
                        contacts.append(dict(objects=[o.name, other.name], triangle_pairs=n,
                                             example_evaluated_faces=examples))
            flagged = bool(contacts) or any(
                m["quads"].get("suspect_count", 0) or m["zero_area_triangles"]
                or (m["active_uv"] or {}).get("collapsed_triangles", 0) for m in checked.values())
            if flagged:
                result["flagged"].append(name)
            result["samples"].append(dict(pose=name, controls={**defaults, **changes},
                                          meshes=checked, intersections=contacts))
    finally:
        set_pose(defaults)
    return result


def main():
    if not bpy.app.background:
        raise RuntimeError("use an isolated Blender -b process")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hair", action="append", default=[], help="mesh name glob, repeatable")
    parser.add_argument("--against", action="append", default=[], help="collision mesh glob, repeatable")
    parser.add_argument("--poses", type=Path)
    parser.add_argument("--report", type=Path, help="new JSON file, prints to stdout if omitted")
    parser.add_argument("--strict", action="store_true", help="raise after reporting flagged samples")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    if args.report and (args.report.suffix.lower() != ".json" or args.report.exists()):
        parser.error("report must be a new .json file")
    result = run(args)
    text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    if args.report:
        with args.report.open("x", encoding="utf-8") as f:
            f.write(text + "\n")
        print("Report", args.report, "flagged", result.get("flagged", "inventory"))
    else:
        print(text)
    if args.strict and result["flagged"]:
        raise RuntimeError("inspect flagged hair samples")


if __name__ == "__main__":
    main()
