"""Sample evaluated facial controls, paired timing and optional mesh landmarks."""
import argparse
import json
import math
from pathlib import Path
import sys


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('--object', required=True, help='control object or shape key owner')
    p.add_argument('--source', choices=('props', 'keys'), default='keys')
    p.add_argument('--channels', nargs='+', required=True)
    p.add_argument('--pair', nargs=2, action='append', default=[], metavar=('A', 'B'))
    p.add_argument('--mesh', help='evaluated measurement mesh, default control object')
    p.add_argument('--distance', nargs=3, action='append', default=[], metavar=('LABEL', 'I', 'J'))
    p.add_argument('--compare', help='aligned mesh with matching evaluated point order')
    p.add_argument('--range', type=int, nargs=2, required=True, metavar=('FIRST', 'LAST'))
    p.add_argument('--out', required=True, type=Path, help='new directory')
    return p


def timing(samples, name):
    values = [row['values'][name] for row in samples]
    offset = [abs(v-values[0]) for v in values]
    amplitude = max(offset)
    moving = amplitude > 1e-7
    peak = offset.index(amplitude)
    return dict(first=values[0], last=values[-1], minimum=min(values), maximum=max(values),
                peak_frame=samples[peak]['frame'] if moving else None, excursion=amplitude,
                peak_value=values[peak] if moving else None,
                half_frames=[s['frame'] for s, d in zip(samples, offset) if moving and d >= amplitude*.5])


def values(obj, source, names):
    if source == 'keys':
        keys = getattr(obj.data, 'shape_keys', None)
        if not keys or not keys.use_relative:
            raise ValueError('need relative shape keys on '+obj.name)
        result = {k: keys.key_blocks[k].value for k in names}
    else:
        result = {k: obj[k] for k in names}
    for k, v in result.items():
        if not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError('expected finite scalar '+k)
    return result


def compare(a, b):
    import numpy as np

    def world(obj):
        raw = np.empty(len(obj.data.vertices)*3, dtype=np.float32)
        obj.data.vertices.foreach_get('co', raw)
        matrix = np.asarray(obj.matrix_world)
        return raw.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]

    delta = world(a)-world(b)
    error = np.linalg.norm(delta, axis=1)
    return dict(maximum=float(error.max()), rms=float(np.sqrt(np.mean(error**2))),
                worst_vertex=int(error.argmax()))


def main():
    import bpy
    if not bpy.app.background or not bpy.data.filepath:
        raise RuntimeError('use background Blender with a saved scene')
    p = parser()
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    lo, hi = a.range
    if not -1048574 <= lo <= hi <= 1048574:
        p.error('invalid range')
    if len(set(a.channels)) != len(a.channels):
        p.error('channels must be unique')
    for first, second in a.pair:
        if first == second or not {first, second} <= set(a.channels):
            p.error('pair must refer to two distinct selected channels')
    scene = bpy.context.scene
    objects = bpy.context.view_layer.objects
    obj = objects[a.object]
    mesh = objects[a.mesh or a.object] if a.distance or a.compare else None
    other = objects[a.compare] if a.compare else None
    if a.mesh and not mesh:
        p.error('--mesh needs --distance or --compare')
    if (mesh and mesh.type != 'MESH') or (other and (other.type != 'MESH' or other == mesh)):
        p.error('provide distinct measurement meshes')
    pairs = {label: (int(i), int(j)) for label, i, j in a.distance}
    if len(pairs) != len(a.distance) or any(i == j or min(i, j) < 0 for i, j in pairs.values()):
        p.error('use unique labels and distinct nonnegative vertex indices')
    a.out.mkdir(parents=True, exist_ok=False)
    samples, count = [], None
    for frame in range(lo, hi+1):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        row = dict(frame=frame, values=values(obj.evaluated_get(graph), a.source, a.channels))
        if mesh:
            evaluated = mesh.evaluated_get(graph)
            vertices = evaluated.data.vertices
            if count is None:
                count = len(vertices)
            if not count or len(vertices) != count or any(max(ij) >= count for ij in pairs.values()):
                raise ValueError('invalid vertex count or index at frame '+str(frame))
            linear = evaluated.matrix_world.to_3x3()
            row['distances'] = {k: (linear @ (vertices[i].co-vertices[j].co)).length
                                for k, (i, j) in pairs.items()}
            if other:
                target = other.evaluated_get(graph)
                if len(target.data.vertices) != count:
                    raise ValueError('comparison vertex count mismatch at frame '+str(frame))
                row['comparison'] = compare(evaluated, target)
        samples.append(row)
    channels = {name: timing(samples, name) for name in a.channels}
    combinations = []
    for first, second in a.pair:
        x, y = channels[first], channels[second]
        lag = None
        if x['peak_frame'] is not None and y['peak_frame'] is not None:
            lag = y['peak_frame']-x['peak_frame']
        overlap = sorted(set(x['half_frames']).intersection(y['half_frames']))
        combinations.append(dict(a=first, b=second, lag_frames=lag, overlap_frames=overlap))
    report = dict(object=a.object, source=a.source, range=a.range, fps=scene.render.fps/scene.render.fps_base,
                  channels=channels, pairs=combinations, samples=samples, vertices=count,
                  mesh=mesh.name if mesh else None, distances=pairs, compare=a.compare)
    target = a.out/'expression.json'
    with target.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
    print('Results:', target)


if __name__ == '__main__':
    main()
