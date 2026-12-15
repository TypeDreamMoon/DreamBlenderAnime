"""Sample the evaluated mesh around moving bone axes in world units."""
import argparse
import json
import math
from pathlib import Path
import sys


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('--armature', required=True)
    p.add_argument('--mesh', required=True)
    p.add_argument('--section', nargs=2, action='append', required=True, metavar=('BONE', 'FRACTION'))
    p.add_argument('--range', type=int, nargs=2, required=True, metavar=('FIRST', 'LAST'))
    p.add_argument('--rays', type=int, default=32, help='multiple of four, 8..512')
    p.add_argument('--radius', type=float, help='maximum plausible distance to skin in world units')
    p.add_argument('--out', required=True, type=Path, help='new directory')
    return p


def section(rig, tree, inverse, name, fraction, rays, radius):
    b = rig.pose.bones[name]
    m = rig.matrix_world
    head, tail = m @ b.head, m @ b.tail
    center = head.lerp(tail, fraction)
    matrix = (m @ b.matrix).to_3x3()
    y = (tail-head).normalized()
    x = (matrix.col[0]-y*matrix.col[0].dot(y)).normalized()
    z = x.cross(y)
    if z.length < .99:
        raise ValueError('degenerate bone basis '+name)
    if z.dot(matrix.col[2]) < 0:
        z.negate()
    angle = None
    if b.parent:
        parent_axis = m.to_3x3() @ (b.parent.tail-b.parent.head)
        angle = math.degrees(y.angle(parent_axis))
    origin = inverse @ center
    linear = inverse.to_3x3()
    distances, faces = [], []
    issues = dict(missed=[], inward_or_grazing=[], at_origin=[], too_far=[], additional_hits=[])
    for i in range(rays):
        theta = math.tau*i/rays
        direction = linear @ (math.cos(theta)*x+math.sin(theta)*z)
        scale = direction.length
        direction.normalize()
        hit, normal, face, distance = tree.ray_cast(origin, direction)
        faces.append(face)
        if hit is None:
            issues['missed'].append(i)
            distances.append(None)
            continue
        d = distance/scale
        distances.append(d)
        if normal.dot(direction) <= 1e-5:
            issues['inward_or_grazing'].append(i)
        if d <= (tail-head).length*1e-6:
            issues['at_origin'].append(i)
        if radius is not None and d > radius:
            issues['too_far'].append(i)
        # Flag another surface along the ray, without replacing the nearest hit.
        step = max(distance, (tail-head).length*scale)*1e-5
        second = tree.ray_cast(hit+step*direction, direction)[3]
        if second is not None and (radius is None or (distance+step+second)/scale <= radius):
            issues['additional_hits'].append(i)
    invalid = set().union(*(v for k, v in issues.items() if k != 'additional_hits'))

    def diameter(i):
        j = i+rays//2
        return None if {i, j} & invalid else distances[i]+distances[j]

    area = None
    if not invalid:
        area = .5*math.sin(math.tau/rays)*sum(d*distances[i-1] for i, d in enumerate(distances))
    return dict(center=list(center), axis_x=list(x), axis_z=list(z), parent_axis_deg=angle,
                width_x=diameter(0), thickness_z=diameter(rays//4), area_estimate=area,
                radii=distances, faces=faces, issues={k: v for k, v in issues.items() if v})


def main():
    import bpy
    from mathutils.bvhtree import BVHTree
    if not bpy.app.background or not bpy.data.filepath:
        raise RuntimeError('use background Blender with a saved scene')
    p = parser()
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    lo, hi = a.range
    if not -1048574 <= lo <= hi <= 1048574 or not 8 <= a.rays <= 512 or a.rays % 4:
        p.error('invalid range or ray count')
    if a.radius is not None and not (0 < a.radius < math.inf):
        p.error('radius must be finite and positive')
    scene = bpy.context.scene
    rig, mesh = (bpy.context.view_layer.objects[n] for n in (a.armature, a.mesh))
    if rig.type != 'ARMATURE' or mesh.type != 'MESH':
        p.error('provide an armature and a mesh')
    probes = [(n, float(t)) for n, t in a.section]
    if len(set(probes)) != len(probes) or any(n not in rig.pose.bones or not 0 <= t <= 1 for n, t in probes):
        p.error('use unique existing bones and fractions in [0,1]')
    results = [dict(bone=n, fraction=t, samples=[], review_frames=[]) for n, t in probes]
    a.out.mkdir(parents=True, exist_ok=False)
    for frame in range(lo, hi+1):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        armature = rig.evaluated_get(graph)
        inverse = mesh.evaluated_get(graph).matrix_world.inverted()
        tree = BVHTree.FromObject(mesh, graph)
        for probe in results:
            data = section(armature, tree, inverse, probe['bone'], probe['fraction'], a.rays, a.radius)
            probe['samples'].append(dict(frame=frame, **data))
            if data['issues']:
                probe['review_frames'].append(frame)
    report = dict(armature=a.armature, mesh=a.mesh, range=a.range, rays=a.rays, radius=a.radius,
                  fps=scene.render.fps/scene.render.fps_base, sections=results)
    target = a.out/'correctives.json'
    with target.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
    print('Results:', target)


if __name__ == '__main__':
    main()
