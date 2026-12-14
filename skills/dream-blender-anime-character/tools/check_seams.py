"""Measure matched open edges on evaluated garment panels. Background Blender only."""
import argparse
import json
import math
import sys

import bpy
import numpy as np
from mathutils.kdtree import KDTree


def boundary(mesh):
    """Map each open edge to the two corner indices in vertex-index order."""
    pending = {}
    for face in mesh.polygons:
        loops = list(face.loop_indices)
        for i, j in zip(loops, loops[1:] + loops[:1]):
            a, b = mesh.loops[i].vertex_index, mesh.loops[j].vertex_index
            key, pair = ((a, b), (i, j)) if a < b else ((b, a), (j, i))
            pending[key] = None if key in pending else pair
    return {key: pair for key, pair in pending.items() if pair is not None}


def sample(name, deps, mm):
    obj = bpy.context.view_layer.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise ValueError(f"Mesh missing from view layer: {name}")
    ev = obj.evaluated_get(deps)
    mesh = ev.data

    def read(items, prop, size=1, dtype=np.int32):
        out = np.empty(len(items) * size, dtype=dtype)
        items.foreach_get(prop, out)
        return out.reshape(-1, size)

    ids = read(mesh.loops, "vertex_index").ravel()
    topology = (len(mesh.vertices), ids.tobytes(), read(mesh.polygons, "loop_total").tobytes())
    world = np.asarray(ev.matrix_world, dtype=float)
    coords = read(mesh.vertices, "co", 3, np.float32)
    points = (coords @ world[:3, :3].T + world[:3, 3]) * mm
    vectors = read(mesh.corner_normals, "vector", 3, np.float32)
    normals = vectors @ np.linalg.inv(world[:3, :3])
    lengths = np.linalg.norm(normals, axis=1)
    if not (np.isfinite(points).all() and np.isfinite(lengths).all()) or np.any(lengths < 1.e-12):
        raise ValueError(f"Invalid geometry or normals: {name}")
    return mesh, topology, ids, points, normals / lengths[:, None]


def match(a, b, radius):
    # A close point alone is not a seam. Both endpoints must match one edge.
    ea, eb = boundary(a[0]), boundary(b[0])
    vertices = {v for edge in eb for v in edge}
    if not ea or not eb:
        raise ValueError("No open boundary. Inspect the base meshes before solidifying.")
    tree = KDTree(len(vertices))
    for v in vertices:
        tree.insert(b[3][v], v)
    tree.balance()
    mapping = {}
    for v in {i for edge in ea for i in edge}:
        hits = tree.find_range(a[3][v], radius)
        if len(hits) > 1:
            raise ValueError("Ambiguous boundary. Narrow the matching radius or use explicit IDs.")
        if hits:
            mapping[v] = hits[0][1]
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Non-unique pairing. Check duplicate vertices or matching radius.")
    pairs = []
    for (x, y), corners in ea.items():
        if x not in mapping or y not in mapping:
            continue
        u, v = mapping[x], mapping[y]
        other = eb.get((min(u, v), max(u, v)))
        if other:
            pairs.extend(zip(corners, other if u < v else other[::-1]))
    if not pairs:
        raise ValueError("No matched edges at the first sample. Check object names, pose and units.")
    return np.asarray(pairs, dtype=int).T


def measure(options):
    scene = bpy.context.scene
    original = scene.frame_current, scene.frame_subframe
    first, last = options.frames or (original[0], original[0])
    if first > last or options.match_mm <= 0:
        raise ValueError("Expected an increasing frame range and a positive matching radius.")
    names = {name for pair in options.pair for name in pair}
    topology, links, reports = {}, [], []
    mm = 1000.0 * scene.unit_settings.scale_length
    try:
        for frame in range(first, last + 1):
            scene.frame_set(frame)
            deps = bpy.context.evaluated_depsgraph_get()
            current = {n: sample(n, deps, mm) for n in names}
            if frame == first:
                topology = {n: data[1] for n, data in current.items()}
                for x, y in options.pair:
                    if x == y:
                        raise ValueError("Provide two different mesh objects.")
                    links.append(match(current[x], current[y], options.match_mm))
                    count = len(links[-1][0]) // 2
                    if options.expect_edges is not None and count != options.expect_edges:
                        raise ValueError(f"{x} / {y}: matched {count}, expected {options.expect_edges} edges")
                    reports.append(dict(objects=[x, y], matched_edges=count))
            for name, data in current.items():
                if data[1] != topology[name]:
                    raise ValueError(f"Topology changed at {frame}: {name}")
            for report, (i, j) in zip(reports, links):
                a, b = (current[n] for n in report["objects"])
                v, w = a[2][i], b[2][j]
                delta = np.linalg.norm(a[3][v] - b[3][w], axis=1)
                na, nb = a[4][i], b[4][j]
                angle = np.degrees(np.arctan2(np.linalg.norm(np.cross(na, nb), axis=1),
                                             np.sum(na * nb, axis=1)))
                for key, values in (("gap_mm", delta), ("angle_deg", angle)):
                    k = int(values.argmax())
                    if key not in report or values[k] > report[key]["max"]:
                        report[key] = dict(max=float(values[k]), frame=frame, vertices=[int(v[k]), int(w[k])])
    finally:
        scene.frame_set(original[0], subframe=original[1])
    print("SEAM_REPORT " + json.dumps(dict(frames=[first, last], mm_per_unit=mm, pairs=reports),
                                      ensure_ascii=False), flush=True)
    for key, limit in (("gap_mm", options.max_gap_mm), ("angle_deg", options.max_angle_deg)):
        if limit is not None and any(r[key]["max"] > limit for r in reports):
            raise RuntimeError(f"{key} exceeded {limit}. See SEAM_REPORT.")


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Use an isolated background process, not a live editing window.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=2, action="append", required=True, metavar=("A", "B"))
    parser.add_argument("--frames", nargs=2, type=int, metavar=("FIRST", "LAST"))
    parser.add_argument("--match-mm", type=float, default=0.02)
    parser.add_argument("--expect-edges", type=int)
    parser.add_argument("--max-gap-mm", type=float)
    parser.add_argument("--max-angle-deg", type=float)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    for limit in (args.max_gap_mm, args.max_angle_deg, args.match_mm):
        if limit is not None and (not math.isfinite(limit) or limit < 0):
            parser.error("Tolerance must be finite and nonnegative.")
    measure(args)
