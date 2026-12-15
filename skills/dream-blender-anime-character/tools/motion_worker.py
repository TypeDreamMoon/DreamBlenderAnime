"""Blender 4.5 background worker. All file operations are confined to the CLI job."""
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion


def active(obj):
    ad = obj.animation_data
    return ad.action if ad else None


def select_action(obj, name):
    action = bpy.data.actions[name]
    if len(action.slots) != 1 or action.slots[0].target_id_type != 'OBJECT':
        raise ValueError('expected single object slot '+name)
    ad = obj.animation_data_create()
    if ad.use_nla and any(not t.mute for t in ad.nla_tracks):
        raise ValueError('isolate NLA before replacing '+obj.name)
    if obj.type == 'ARMATURE':
        paths = [c.data_path for c in action.fcurves if c.data_path.startswith('pose.bones[')]
        for path in paths:
            obj.path_resolve(path)
    ad.action = action
    ad.action_slot = action.slots[0]


def interval(scene, rig, job):
    action = active(rig)
    if job['range']:
        lo, hi = job['range']
    elif action:
        lo, hi = map(float, action.frame_range)
        if not lo.is_integer() or not hi.is_integer():
            raise ValueError('subframe range, specify --range')
        lo, hi = int(lo), int(hi)
    else:
        raise ValueError('provide --range or active Action')
    if not -1048574 <= lo < hi <= 1048574:
        raise ValueError('invalid sample range')
    if job['root'] not in rig.pose.bones or rig.pose.bones[job['root']].parent:
        raise ValueError('root must be a top-level bone')
    for name, start, end in job.get('sole', []):
        if not lo <= int(start) < int(end) <= hi:
            raise ValueError('invalid sole window '+name)
    for name, start, end in job.get('contact', []):
        if name not in rig.pose.bones or not lo <= int(start) < int(end) <= hi:
            raise ValueError('invalid contact window '+name)
    return range(lo, hi+1)


def author(scene, rig, frames, job):
    """Delay a passive child relative to evaluated parent orientation."""
    action = active(rig)
    ad = rig.animation_data
    lag = job['lag']
    if lag >= len(frames) or not action or len(action.slots) != 1 or ad.nla_tracks or rig.library:
        raise ValueError('use short lag, local single slot Action, no NLA')
    bones = [rig.pose.bones[name] for name in job['track']]
    paths = [c.data_path for c in list(action.fcurves)+list(ad.drivers)]
    for b in bones:
        parent = b.parent
        if (not parent or b.constraints or b.rotation_mode != 'QUATERNION'
                or not b.bone.use_inherit_rotation or any(b.lock_rotation) or b.lock_rotation_w
                or any(p.startswith(b.path_from_id()+'.') for p in paths)):
            raise ValueError('expected passive unlocked quaternion child '+b.name)
        while parent:
            if parent.name in job['track']:
                raise ValueError('do not drive ancestor and child in one pass')
            parent = parent.parent
    rotations = {b.name: [] for b in bones}
    for f in frames:
        scene.frame_set(f)
        ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for b in bones:
            mat = ev.matrix_world @ ev.pose.bones[b.name].matrix
            rotations[b.name].append(mat.to_quaternion())
    action.use_fake_user = True
    ad.action = action.copy()
    ad.action.name = action.name+'.Follow'
    for b in bones:
        rest = b.rotation_quaternion.copy()
        last = rest.copy()
        samples = rotations[b.name]
        for i, frame in enumerate(frames):
            # Transform relative world rotation into the child's evaluated local axes.
            delta = samples[i].inverted() @ samples[max(0, i-lag)]
            q = rest @ Quaternion().slerp(delta, job['gain'])
            q.make_compatible(last)
            b.rotation_quaternion = q
            if not b.keyframe_insert(data_path='rotation_quaternion', frame=frame):
                raise RuntimeError('cannot insert '+b.name)
            last = q
        for curve in ad.action.fcurves:
            if curve.data_path == b.path_from_id('rotation_quaternion'):
                for key in curve.keyframe_points:
                    key.interpolation = 'LINEAR'


def transform(xyz, mat):
    return xyz @ mat[:3, :3].T + mat[:3, 3]


def positions(obj, graph):
    ev = obj.evaluated_get(graph)
    xyz = np.empty((len(ev.data.vertices), 3), dtype=np.float32)
    ev.data.vertices.foreach_get('co', xyz.ravel())
    return transform(xyz, np.asarray(ev.matrix_world))


def peak(values, first):
    i = int(np.argmax(values))
    return {'value': float(values[i]), 'frame': first+i}


def angles(q):
    # Quaternion signs do not encode a different orientation.
    return np.degrees(4*np.arcsin(np.clip(np.minimum(
        np.linalg.norm(q[1:]-q[:-1], axis=-1),
        np.linalg.norm(q[1:]+q[:-1], axis=-1))/2, 0, 1)))


def support(points, first, adjustment):
    # Track one fixed point, even as the lowest vertex switches during toe-off.
    delta = points - points[0]
    result = dict(drift_xy=peak(np.linalg.norm(delta, axis=1), first))
    if adjustment is not None:
        predicted = delta + np.arange(len(points))[:, None] * adjustment
        result['predicted_drift_xy'] = peak(np.linalg.norm(predicted, axis=1), first)
        result['predicted_step_xy'] = peak(np.linalg.norm(np.diff(predicted, axis=0), axis=1), first+1)
    return result


def sample(scene, rig, meshes, frames, job):
    names = [b.name for b in rig.pose.bones]
    root = names.index(job['root'])
    matrices, local = [], []
    reports = {o.name: [] for o in meshes}
    refs = {}
    soles = [dict(mesh=n, start=int(lo), end=int(hi), heights=[], samples=[])
             for n, lo, hi in job.get('sole', [])]
    for f in frames:
        scene.frame_set(f)
        graph = bpy.context.evaluated_depsgraph_get()
        ev = rig.evaluated_get(graph)
        world = [ev.matrix_world @ b.matrix for b in ev.pose.bones]
        matrices.append(np.asarray(world))
        local.append(np.array([tuple((b.parent.matrix.inverted() @ b.matrix
                                      if b.parent else b.matrix).to_quaternion().normalized())
                               for b in ev.pose.bones]))
        # Express root-compensated distances in the first frame's world units,
        # even if a legacy armature has a non-unit object scale.
        inv = matrices[0][root] @ np.linalg.inv(matrices[-1][root])
        for obj in meshes:
            x = positions(obj, graph)
            for sole in soles:
                if sole['mesh'] != obj.name or not sole['start'] <= f <= sole['end']:
                    continue
                if f == sole['start']:
                    sole['count'] = len(x)
                    if len(x):
                        sole['index'] = int(np.argmin(x[:, 2]))
                        sole['point'] = x[sole['index']].tolist()
                if not len(x) or len(x) != sole['count']:
                    sole['invalid'] = True
                    continue
                sole['heights'].append(float(x[:, 2].min()))
                sole['samples'].append(x[sole['index'], :2].copy())
            y = transform(x, inv)
            a, b = refs.setdefault(obj.name, (x, y))
            row = dict(frame=f, vertices=len(x), world=None, root_relative=None)
            if x.shape == a.shape and len(x):
                row.update(world=float(np.linalg.norm(x-a, axis=1).max()),
                           root_relative=float(np.linalg.norm(y-b, axis=1).max()))
            reports[obj.name].append(row)
    mats, q = np.array(matrices), np.array(local)
    if not np.isfinite(mats).all() or not np.isfinite(q).all():
        raise ValueError('non-finite pose')
    xyz = mats[:, :, :3, 3]
    path = xyz[:, root]
    steps = np.diff(path, axis=0)
    first = frames.start
    diff = angles(q)
    loop = angles(q[[0, -1]])[0]
    relative = mats[0, root] @ np.linalg.inv(mats[:, root])[:, None] @ mats
    gap = np.linalg.norm(relative[-1, :, :3, 3]-relative[0, :, :3, 3], axis=1)
    fps = scene.render.fps / scene.render.fps_base
    seconds = (frames[-1] - first) / fps
    velocity = (path[-1, :2] - path[0, :2]) / seconds
    # Replace only the mean root velocity. Keep sway and avoid counting root travel twice.
    target = job.get('speed_xy')
    adjustment = None if target is None else (np.asarray(target) - velocity) / fps
    playback = ([scene.frame_preview_start, scene.frame_preview_end] if scene.use_preview_range
                else [scene.frame_start, scene.frame_end])
    result = dict(range=[first, frames[-1]], fps=fps, duration_s=seconds,
                  playback_range=playback, root_velocity_xy=velocity.tolist(),
                  root_speed_xy=float(np.linalg.norm(velocity)), target_velocity_xy=target,
                  units='Blender units', root=names[root], root_path=path.tolist(),
                  root_delta=(path[-1]-path[0]).tolist(),
                  root_distance=float(np.linalg.norm(steps, axis=1).sum()),
                  root_step_seam=float(np.linalg.norm(steps[-1]-steps[0])),
                  peak_local_step_deg=peak(diff.max(axis=1), first+1),
                  peak_world_bone_displacement=float(np.linalg.norm(xyz-xyz[0], axis=2).max()),
                  loop=dict(local_deg=float(loop.max()), bone=names[int(loop.argmax())],
                            root_relative_gap=float(gap.max()), gap_bone=names[int(gap.argmax())]),
                  meshes=reports, contacts=[], secondary={})
    for name, start, end in job.get('contact', []):
        lo, hi = int(start), int(end)
        points = xyz[lo-first:hi-first+1, names.index(name)]
        result['contacts'].append(dict(bone=name, range=[lo, hi],
            **support(points[:, :2], lo, adjustment),
            travel_xy=float(np.linalg.norm(np.diff(points[:, :2], axis=0), axis=1).sum()),
            vertical_span=float(np.ptp(points[:, 2]))))
    result['soles'] = soles
    for sole in soles:
        samples = sole.pop('samples')
        heights = sole.pop('heights')
        if not sole.get('invalid'):
            sole.update(support(np.array(samples), sole['start'], adjustment))
            sole['height_range'] = [min(heights), max(heights)]
            if job['ground']:
                z, eps = job['ground']
                sole['ground'] = job['ground']
                sole['peak_ground_error'] = peak(np.abs(np.asarray(heights)-z), sole['start'])
                sole['contact_frames'] = [sole['start']+i for i, h in enumerate(heights) if abs(h-z) <= eps]
                sole['below_frames'] = [sole['start']+i for i, h in enumerate(heights) if h < z-eps]
    for name in job.get('track', []):
        i = names.index(name)
        swing = angles(np.stack([np.broadcast_to(q[0, i], q[:, i].shape), q[:, i]]))[0]
        result['secondary'][name] = dict(parent=rig.pose.bones[name].parent.name if rig.pose.bones[name].parent else None,
            swing_deg=peak(swing, first), step_deg=peak(diff[:, i], first+1),
            end_deg=float(swing[-1]), last_step_deg=float(diff[-1, i]), curve_deg=swing.tolist())
    return result, names, mats

def exchange(scene, rig, meshes, frames, job, report, names, mats, out, skin):
    path = out/'skeletal.fbx'
    report['hierarchy'] = {b.name: b.parent.name if b.parent else None for b in rig.data.bones}
    report['weights'] = {o.name: skin.inspect(o, rig, job['limit']) for o in meshes}
    rest = np.array([rig.data.bones[n].matrix_local for n in names])
    errors = report['failures']
    errors.extend('weights '+n for n in skin.issues(report['weights']))
    if sum(parent is None for parent in report['hierarchy'].values()) != 1:
        errors.append('expected one root')
    if job['task'] == 'readback':
        source = json.loads((out/'skeletal-fbx.json').read_text(encoding='utf-8'))
        if source['hierarchy'] != report['hierarchy']:
            errors.append('bone names or parents changed')
        if source['range'] != report['range'] or abs(source['fps']-report['fps']) > .001:
            errors.append('clip time changed')
        for key in source['weights']:
            if source['weights'][key]['vertices'] != report['weights'][key]['vertices']:
                errors.append('vertex count changed '+key)
        if not errors:
            with np.load(out/'source.npz') as data:
                order = [names.index(n) for n in data['bones']]
                compare = mats[:, order]
                report['max_rest_error'] = float(np.abs(data['rest']-rest[order]).max())
                if report['max_rest_error'] > 1e-4:
                    errors.append('rest transform mismatch')
                delta = np.abs(data['world']-compare)
                head = np.linalg.norm(delta[:, :, :3, 3], axis=2)
                report['max_head_error'] = float(head.max())
                report['max_basis_error'] = float(delta[:, :, :3, :3].max())
                if head.max() > 1e-4 or report['max_basis_error'] > 1e-4:
                    errors.append('bone transform mismatch')
        return
    if frames.start < 0:
        errors.append('negative FBX frame range')
    if any(not o.visible_get() or o.hide_select for o in [rig, *meshes]):
        errors.append('hidden or unselectable objects')
    if report['peak_world_bone_displacement'] < 1e-7 and report['peak_local_step_deg']['value'] < 1e-5:
        errors.append('static sample')
    if errors:
        return
    scene.frame_start = frames.start
    scene.frame_end = frames[-1]
    # A posed default transform can look correct until a clip is rebound to a
    # separately imported skeleton. Keep the extra rest frame outside the take.
    def rest_at_sentinel(current_scene, *_):
        rig.data.pose_position = 'REST' if current_scene.frame_current == frames.start-1 else 'POSE'

    bpy.app.handlers.frame_change_pre.append(rest_at_sentinel)
    scene.frame_set(frames.start-1)
    for obj in bpy.context.view_layer.objects:
        if obj.select_get():
            obj.select_set(False)
    for obj in [rig, *meshes]:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    if set(bpy.context.selected_objects) != set([rig, *meshes]):
        raise ValueError('selection mismatch')
    with (out/'source.npz').open('xb') as stream:
        np.savez_compressed(stream, bones=names, world=mats, rest=rest)
    status = bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True,
        object_types={'ARMATURE', 'MESH'}, axis_forward='-Y', axis_up='Z',
        use_mesh_modifiers=False, add_leaf_bones=False, use_armature_deform_only=False,
        bake_anim=True, bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
        bake_anim_use_all_actions=False, bake_anim_step=1, bake_anim_simplify_factor=0)
    bpy.app.handlers.frame_change_pre.remove(rest_at_sentinel)
    if 'FINISHED' not in status or not path.stat().st_size:
        raise RuntimeError('FBX export failed')


def apply():
    if not bpy.app.background:
        raise ValueError('background only')
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import skin
    job = json.loads(sys.argv[sys.argv.index('--')+1])
    out, task, mode = Path(job['out']), job['task'], job['mode']
    if task == 'readback':
        bpy.ops.wm.read_factory_settings(use_empty=True)
        status = bpy.ops.import_scene.fbx(filepath=str(out/'skeletal.fbx'),
                                          use_anim=True, anim_offset=0.0)
        if 'FINISHED' not in status:
            raise RuntimeError('FBX import failed')
        rig, = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE']
        if not active(rig):
            raise ValueError('missing imported Action')
        job['range'] = None
    else:
        rig = bpy.context.scene.objects[job['armature']]
    scene = bpy.context.scene
    if rig.type != 'ARMATURE' or rig.name not in bpy.context.view_layer.objects:
        raise ValueError('expected armature in view layer')
    targets = job['mesh']+[row[0] for row in job.get('sole', [])]
    meshes = [scene.objects[n] for n in dict.fromkeys(targets)]
    if any(o.type != 'MESH' or o.name not in bpy.context.view_layer.objects for o in meshes):
        raise ValueError('expected mesh in view layer')
    report = dict(blender=bpy.app.version_string, armature=rig.name, failures=[])
    if mode == 'weights':
        if not meshes:
            meshes = [o for o in bpy.context.visible_objects if o.type == 'MESH']
        if not meshes:
            raise ValueError('no meshes')
        normalize = job['normalize'] and task != 'reopened'
        report['limit'] = job['limit']
        report['meshes'] = {o.name: skin.inspect(o, rig, job['limit'], normalize) for o in meshes}
        report['review'] = skin.issues(report['meshes'])
        if not normalize:
            graph = bpy.context.evaluated_depsgraph_get()
            report['evaluated_frame'] = scene.frame_current
            report['evaluated'] = {o.name: skin.inspect(o.evaluated_get(graph), rig.evaluated_get(graph),
                                                       job['limit']) for o in meshes}
            report['evaluated_review'] = skin.issues(report['evaluated'])
        if normalize:
            report['copy'] = 'normalized.blend'
    else:
        if task == mode:
            if job['clip']:
                select_action(rig, job['clip'])
            for obj, clip in job['companion']:
                if obj == rig.name:
                    raise ValueError('use --clip for the armature')
                select_action(scene.objects[obj], clip)
        frames = interval(scene, rig, job)
        if mode == 'secondary' and job['lag'] and task == mode:
            author(scene, rig, frames, job)
            report['copy'] = 'follow.blend'
        report['action'] = active(rig).name if active(rig) else None
        report['action_range'] = list(active(rig).frame_range) if active(rig) else None
        report['actions'] = {}
        for o in scene.objects:
            for block in (o, getattr(o.data, 'shape_keys', None)):
                if block and block.animation_data:
                    ad = block.animation_data
                    tracks = [t.name for t in ad.nla_tracks if ad.use_nla and not t.mute]
                    if ad.action or tracks:
                        report['actions'][o.name+'/'+block.id_type] = dict(
                            action=ad.action.name if ad.action else None, nla=tracks)
        values, names, mats = sample(scene, rig, meshes, frames, job)
        report.update(values)
        if mode == 'skeletal-fbx':
            exchange(scene, rig, meshes, frames, job, report, names, mats, out, skin)
        if task == 'reopened':
            original = json.loads((out/'secondary.json').read_text(encoding='utf-8'))
            for name, item in report['secondary'].items():
                if not np.allclose(item['curve_deg'], original['secondary'][name]['curve_deg'], atol=.001):
                    report['failures'].append('changed local motion '+name)
    if report.get('copy'):
        if mode == 'secondary':
            scene.frame_set(frames.start)
        if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(out/report['copy']), copy=True):
            raise RuntimeError('save failed')
    with (out/(task+'.json')).open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)


if __name__ == '__main__':
    apply()
