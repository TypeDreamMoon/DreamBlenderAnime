"""Reopen both reference assets in Blender background mode. Do not save."""
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion


def coords(obj):
    bpy.context.view_layer.update()
    data = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    points = np.empty(len(data.vertices)*3, dtype='f')
    data.vertices.foreach_get('co', points)
    assert np.isfinite(points).all()
    return points


def check(folder, kind):
    file = folder / ('Rin_' + kind + '.blend')
    bpy.ops.wm.open_mainfile(filepath=str(file), load_ui=False, use_scripts=False)
    data = bpy.data
    assert Path(data.filepath).resolve() == file.resolve()
    assert not (data.images or data.textures or data.actions or data.texts or data.libraries)
    assert not any(bpy.utils.blend_paths(packed=True))
    assert not any(n.type.startswith('TEX_') for m in data.materials if m.node_tree
                   for n in m.node_tree.nodes)
    owners = [*data.objects, *data.shape_keys, *data.armatures, *data.meshes, *data.scenes]
    anim = [o.animation_data for o in owners if o.animation_data]
    assert not any(a.action or a.nla_tracks for a in anim)
    rig = data.objects['RinRig']
    assert len(rig.data.bones) == 248
    face = kind == 'Face'
    mesh = data.objects['Rin.Head' if face else 'Rin.Body.V17']
    assert len(mesh.data.vertices) == (3094 if face else 10039)
    assert len(mesh.data.shape_keys.key_blocks) == (93 if face else 324)
    assert mesh.data.uv_layers and any(g.weight > 0 for v in mesh.data.vertices for g in v.groups
                                      if mesh.vertex_groups[g.group].name in rig.data.bones)
    assert any(m.type == 'ARMATURE' and m.object == rig for m in mesh.modifiers)
    rest = coords(mesh)
    assert all(f.driver.is_valid for a in anim for f in a.drivers)
    if face:
        assert len(data.objects['Rin.HeadBack'].data.shape_keys.key_blocks) == 33
        assert not data.objects['.Fit12.NeckRim'].visible_get()
        ctrl = data.objects['RinFace']
        for key in ('eyeBlinkLeft','eyeBlinkRight','jawOpen','mouthSmileLeft'):
            old = ctrl[key]
            ctrl[key] = .7
            ctrl.update_tag()
            assert np.max(abs(coords(mesh)-rest)) > .0001, key
            ctrl[key] = old
            ctrl.update_tag()
            assert np.max(abs(coords(mesh)-rest)) < 1e-6, key
    else:
        joint = rig.pose.bones['lowerarm_l']
        old = joint.rotation_quaternion.copy()
        joint.rotation_quaternion = old @ Quaternion((1,0,0), .4)
        assert np.max(abs(coords(mesh)-rest)) > .001
        joint.rotation_quaternion = old
        assert np.max(abs(coords(mesh)-rest)) < 1e-6
    print('Base passed:', kind)


if __name__ == '__main__':
    if not bpy.app.background or not __debug__:
        raise RuntimeError('Run in background with assertions enabled')
    root = (Path(sys.argv[sys.argv.index('--')+1]).resolve() if '--' in sys.argv
            else Path(__file__).resolve().parents[1] / 'skills')
    check(root / 'dream-blender-anime-body' / 'assets', 'Body')
    check(root / 'dream-blender-anime-head' / 'assets', 'Face')
