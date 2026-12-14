"""Blender background audit of an explicit mesh set and optional open eye sockets.

Use --help after Blender's -- separator. Coordinates use a Z-up world frame.
No object is saved or exported. Only an explicitly named new JSON file is written.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np


def args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--head", required=True, help="Exact mesh name of the face")
    p.add_argument("--part", action="append", default=[], help="Extra mesh in totals, repeatable")
    p.add_argument("--prefix", help="Also count current-view-layer meshes with this name prefix")
    p.add_argument("--eye", nargs="+", action="append", default=[],
                   help="Repeat: side-label evaluated-rim-vertex sclera [iris ...]")
    p.add_argument("--blink-key", help="Writable relative face shape key. Omit for current pose")
    p.add_argument("--blinks", type=float, nargs="+", default=[0., .5, .9])
    p.add_argument("--yaw", type=float, nargs="+", default=[0, 34, -34, 42, -42, 52, -52])
    p.add_argument("--pitch", type=float, nargs="+", default=[0, 35, -12])
    p.add_argument("--heading", type=float, default=0., help="Azimuth offset. 0 faces -Y, 90 faces +X")
    p.add_argument("--grid", type=int, nargs=2, default=(72, 36))
    p.add_argument("--output", type=Path, required=True, help="New JSON, in an existing directory")
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if a.output.exists() or not a.output.parent.is_dir() or a.output.suffix.lower() != '.json':
        p.error("Choose a new .json inside an existing directory")
    if min(a.grid) < 2 or not all(math.isfinite(f) for f in a.yaw + a.pitch + a.blinks + [a.heading]):
        p.error("Use finite angles and poses and a grid of at least 2 by 2")
    if max(map(abs, a.pitch)) >= 90:
        p.error("Use pitches strictly between -90 and 90")
    if not a.eye and a.blink_key:
        p.error("--blink-key is used only for an eye sweep")
    return a


def field(collection, prop, size, dtype=np.float32):
    result = np.empty(len(collection) * size, dtype=dtype)
    collection.foreach_get(prop, result)
    return result.reshape(-1, size)


def mesh_data(obj, deps):
    evaluated = obj.evaluated_get(deps)
    me = evaluated.data
    matrix = np.array(evaluated.matrix_world)
    xyz = field(me.vertices, 'co', 3).astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
    tri = field(me.loop_triangles, 'vertices', 3, np.int32)
    if not len(tri) or not np.isfinite(xyz).all():
        raise ValueError(f"Empty or invalid evaluated mesh: {obj.name}")
    # Keep outward winding even for an object mirrored by negative object scale.
    if np.linalg.det(matrix[:3, :3]) < 0:
        tri = tri[:, ::-1]
    return me, xyz, tri


def inspect(obj, deps):
    me, xyz, tri = mesh_data(obj, deps)
    a, b, c = xyz[tri].transpose(1, 0, 2)
    area2 = np.linalg.norm(np.cross(b-a, c-a), axis=1)
    loops = field(me.loop_triangles, 'loops', 3, np.int32)
    uv = {}
    for layer in me.uv_layers:
        q = field(layer.data, 'uv', 2).astype(float)
        if not np.isfinite(q).all():
            raise ValueError(f"Invalid UV: {obj.name}, {layer.name}")
        u, v, w = q[loops].transpose(1, 0, 2)
        t, r = v-u, w-u
        det = t[:, 0]*r[:, 1] - t[:, 1]*r[:, 0]
        uv[layer.name] = dict(negative=int((det < -1e-14).sum()),
                              flat=int((np.abs(det) <= 1e-14).sum()),
                              outside_01_loops=int(np.any((q < 0) | (q > 1), axis=1).sum()))
    keys = obj.data.shape_keys
    anim = keys.animation_data if keys else None
    return dict(name=obj.name, base_triangles=len(obj.data.loop_triangles),
                evaluated_triangles=len(tri), vertices=len(xyz),
                quads=sum(len(face.vertices) == 4 for face in me.polygons),
                polygons=len(me.polygons), zero_area=int(np.count_nonzero(area2 == 0)),
                uv=uv, shape_keys=len(keys.key_blocks) if keys else 0,
                invalid_key_drivers=[d.data_path for d in anim.drivers if not d.driver.is_valid] if anim else [],
                subdivision=[dict(view=m.levels, render=m.render_levels,
                                  viewport_on=m.show_viewport, render_on=m.show_render)
                             for m in obj.modifiers if m.type == 'SUBSURF'])


def boundaries(tri):
    edges = np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    counts = Counter(map(tuple, edges.tolist()))
    graph = defaultdict(set)
    for (i, j), count in counts.items():
        if count == 1:
            graph[i].add(j)
            graph[j].add(i)
    remaining = set(graph)
    rings, irregular = [], []
    while remaining:
        seed = min(remaining)
        stack, group = [seed], set()
        while stack:
            i = stack.pop()
            if i in group:
                continue
            group.add(i)
            stack.extend(graph[i] - group)
        remaining -= group
        if len(group) < 3 or any(len(graph[i]) != 2 for i in group):
            irregular.append(dict(seed=seed, size=len(group)))
            continue
        ring = [seed, min(graph[seed])]
        while len(ring) < len(group):
            ring.append(next(iter(graph[ring[-1]] - {ring[-2]})))
        rings.append(ring)
    return rings, irregular, sum(n > 2 for n in counts.values())


def tree(v, t):
    return BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True)


def probe(rim, face, eyes, yaw, pitch, grid):
    """Odd-even fill of projected opening, then first surface intersections."""
    a, p = np.radians([yaw, pitch])
    d = np.array([np.sin(a)*np.cos(p), -np.cos(a)*np.cos(p), np.sin(p)])
    right = np.array([np.cos(a), np.sin(a), 0.])
    up = np.cross(d, right)
    center = rim.mean(0)
    q = (rim-center) @ np.column_stack((right, up))
    x, y = np.meshgrid(*[u.min() + (np.arange(n)+.5)*np.ptp(u)/n for u, n in zip(q.T, grid)])
    inside = np.zeros(x.shape, bool)
    for (x1, y1), (x2, y2) in zip(q, np.roll(q, -1, axis=0)):
        if abs(y2-y1) > 1e-10:
            inside ^= ((y1 > y) != (y2 > y)) & (x < x1 + (y-y1)*(x2-x1)/(y2-y1))
    points = center + x[inside, None]*right + y[inside, None]*up
    visible = misses = 0
    for pt in points:
        origin = pt + d*3
        hit, normal, _, dist = face.ray_cast(origin, -d, 6.)
        if hit is not None and np.dot(normal, d) > 0:
            continue
        visible += 1
        limit = dist + 1e-6 if hit is not None else 6.
        if not any(bvh.ray_cast(origin, -d, limit)[0] is not None for bvh in eyes):
            misses += 1
    return dict(projected=len(points), visible=visible, uncovered=misses)


def main():
    if not bpy.app.background:
        raise RuntimeError('Use a separate background Blender process')
    a = args()
    ctx = bpy.context
    ctx.preferences.use_preferences_save = False
    objs = ctx.view_layer.objects
    def obj(name):
        ob = objs.get(name)
        if ob is None or ob.type != 'MESH':
            raise ValueError(f"Missing mesh in active view layer: {name}")
        return ob
    head = obj(a.head)
    names = {head.name, *a.part}
    if a.prefix:
        names.update(o.name for o in objs if o.type == 'MESH' and o.name.startswith(a.prefix))
    ctx.view_layer.update()
    deps = ctx.evaluated_depsgraph_get()
    _, v, t = mesh_data(head, deps)
    loops, irregular, many = boundaries(t)
    rims = [dict(seed=r[0], size=len(r), center_world=v[r].mean(0).tolist(),
                 extent_world=np.ptp(v[r], axis=0).tolist()) for r in loops]
    for r in rims:
        print('RIM', r['seed'], r['size'], np.round(r['center_world'], 5), np.round(r['extent_world'], 5))
    eyes = {}
    for entry in a.eye:
        if len(entry) < 3:
            raise ValueError("--eye needs a side label, rim seed and at least one optical mesh")
        label, seed, *parts = entry
        ring = next((r for r in loops if int(seed) in r), None)
        if not ring or label in eyes or head.name in parts or any(r == ring for r, _ in eyes.values()):
            raise ValueError(f"Use a unique closed boundary, label and separate optics for {entry}")
        eyes[label] = (ring, [obj(n) for n in parts])
        names.update(parts)
    meshes = [inspect(obj(n), deps) for n in sorted(names)]
    totals = {k: sum(v[k] for v in meshes) for k in ('base_triangles', 'evaluated_triangles', 'polygons', 'zero_area')}
    print("HEAD", len(names), totals)
    report = dict(file=Path(bpy.data.filepath).name, head=head.name, meshes=meshes, totals=totals,
                  closed_boundaries=rims, other_boundaries=irregular, multi_face_edges=many,
                  heading=a.heading, grid=a.grid, blink_key=a.blink_key, samples=[],
                  eye_inputs={e[0]: dict(rim_vertex=int(e[1]), optics=e[2:]) for e in a.eye})
    key = None
    if a.blink_key:
        data = head.data.shape_keys
        key = data.key_blocks.get(a.blink_key) if data else None
        if key is None or not data.use_relative or key == data.reference_key or key.mute:
            raise ValueError("Select an active, writable relative shape key")
        if data.animation_data and data.animation_data.drivers.find(key.path_from_id('value')):
            raise ValueError("Choose the writable master shape key instead of its driven target")
        if any(not key.slider_min <= f <= key.slider_max for f in a.blinks):
            raise ValueError("Blink sample exceeds the slider range")
        original = key.value
    poses = a.blinks if key is not None else [None]
    try:
        for f in (poses if eyes else []):
            if f is not None:
                key.value = f
                ctx.view_layer.update()
                if abs(key.value - f) > 1e-5:
                    raise ValueError("Blink key is constrained or driven")
            _, vv, tt = mesh_data(head, deps)
            if len(vv) != len(v) or boundaries(tt)[0] != loops:
                raise ValueError("Rim indices changed during deformation")
            # Common normalization makes BVH tolerances relative to head size.
            center = vv.mean(0)
            scale = np.linalg.norm(np.ptp(vv, axis=0))
            if scale == 0:
                raise ValueError("Collapsed head")
            vv = (vv-center)/scale
            shell = tree(vv, tt)
            for label, (ring, optics) in eyes.items():
                surfaces = []
                for ob in optics:
                    _, vertices, triangles = mesh_data(ob, deps)
                    surfaces.append(tree((vertices-center)/scale, triangles))
                for yaw in a.yaw:
                    for pitch in a.pitch:
                        fields = probe(vv[ring], shell, surfaces, yaw+a.heading, pitch, a.grid)
                        report['samples'].append(dict(side=label, blink=f, yaw=yaw, pitch=pitch, **fields))
    finally:
        if key is not None:
            key.value = original
            ctx.view_layer.update()
    for label in eyes:
        rows = [s for s in report['samples'] if s['side'] == label]
        visible = sum(s['visible'] for s in rows)
        missing = sum(s['uncovered'] for s in rows)
        print("EYE", label, "visible", visible, "uncovered", missing,
              "no usable samples" if not visible else "geometry only")
    with a.output.open('x', encoding='utf-8') as out:
        json.dump(report, out, indent=2, ensure_ascii=False, allow_nan=False)


if __name__ == '__main__':
    main()
