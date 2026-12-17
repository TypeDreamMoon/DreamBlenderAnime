"""Check evaluated clothing topology and sample source shape channels before export."""
import argparse
import json
import math
from pathlib import Path
import sys


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('--mesh', action='append', required=True, help='exact active mesh name, repeatable')
    p.add_argument('--range', dest='frames', nargs=2, type=int, required=True, metavar=('FIRST', 'LAST'))
    p.add_argument('--reference', type=int, help='reference frame in the saved animation stack, defaults to FIRST')
    p.add_argument('--out', required=True, type=Path)
    return p


def sample(obj, graph, topology):
    ev = obj.evaluated_get(graph)
    info = topology(ev.data)
    info['render_hidden'] = bool(ev.hide_render)
    block = obj.data.shape_keys
    values = {}
    if block:
        keys = block.evaluated_get(graph)
        if keys.use_relative:
            for key in keys.key_blocks:
                if key != keys.reference_key and not key.mute:
                    values[key.name] = float(key.value)
        else:
            values['@eval_time'] = float(keys.eval_time)
    if not all(math.isfinite(x) for x in values.values()):
        raise ValueError('non-finite shape value on ' + obj.name)
    info['channels'] = values
    return info


def main():
    import bpy
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from wardrobe_check import topology, file_hash

    args = parser().parse_args(sys.argv[sys.argv.index('--') + 1:])
    first, last = args.frames
    ref = first if args.reference is None else args.reference
    ctx = bpy.context
    scene = ctx.scene
    if not bpy.app.background or not bpy.data.filepath or first > last or args.out.exists():
        raise ValueError('use a saved scene, ordered frames and a new output directory')
    objects = {}
    for name in args.mesh:
        obj = ctx.view_layer.objects.get(name)
        if not obj or obj.type != 'MESH' or name in objects:
            raise ValueError('expected unique mesh in active view layer: ' + name)
        objects[name] = obj

    def capture(frame):
        scene.frame_set(frame)
        if scene.frame_current != frame:
            raise ValueError('frame outside supported range')
        graph = ctx.evaluated_depsgraph_get()
        result = {}
        for name, obj in objects.items():
            if not obj.visible_get():
                raise ValueError(f'{name} not visible at {frame}, isolate the intended outfit')
            result[name] = sample(obj, graph, topology)
        return result

    old = scene.frame_current, scene.frame_subframe
    try:
        base = capture(ref)
        rows = {name: [] for name in objects}
        for frame in range(first, last + 1):
            for name, entry in capture(frame).items():
                rows[name].append(dict(frame=frame, **entry))
    finally:
        scene.frame_set(old[0], subframe=old[1])

    reports = {}
    for name, obj in objects.items():
        baseline, samples = base[name], rows[name]
        changed = [s['frame'] for s in samples if s['index_sha256'] != baseline['index_sha256']]
        empty = [s['frame'] for s in samples if not s['faces']]
        names = sorted(set(baseline['channels']).union(*(s['channels'] for s in samples)))
        varying = [n for n in names if any(
            abs(s['channels'].get(n, 0) - baseline['channels'].get(n, 0)) > 1e-6 for s in samples)]
        reports[name] = dict(reference=baseline, samples=samples, changing_channels=varying,
                             changed_frames=changed, empty_frames=empty,
                             index_check='review' if changed or empty or not baseline['faces'] else 'stable',
                             modifier_modes_differ=[m.name for m in obj.modifiers if m.show_viewport != m.show_render])
    report = dict(source_sha256=file_hash(Path(bpy.data.filepath)), scene=scene.name,
                  fps=scene.render.fps / scene.render.fps_base, reference_frame=ref, parts=reports,
                  scope='Viewport index structure and source channels only. No proof of vertex identity, exported morphs or engine playback.')
    payload = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out/'wardrobe-motion.json').open('x', encoding='utf-8') as f:
        f.write(payload)
    print('Review before indexed transfer:', [n for n, p in reports.items() if p['index_check'] == 'review'])


if __name__ == '__main__':
    main()
