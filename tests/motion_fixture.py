"""Synthetic rig with a planted foot, moving root, passive child and dirty weights."""
import sys
import bpy
from mathutils import Quaternion


def apply():
    assert bpy.app.background
    if sys.argv[-1] == 'check':
        o = bpy.context.scene.objects['Dirty']
        assert abs(o.vertex_groups['root'].weight(0)-.25) < 1e-6
        assert abs(o.vertex_groups['Mask'].weight(0)-.65) < 1e-6
        assert abs(o.vertex_groups['driver'].weight(0)-.75) < 1e-6
        assert abs(o.vertex_groups['root'].weight(2)-.4) < 1e-6
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    bpy.ops.object.armature_add(enter_editmode=True)
    rig = bpy.context.object
    rig.name = 'TestRig'
    bones = rig.data.edit_bones
    bones[0].name = 'root'
    for name, parent, z in [('driver', 'root', 1), ('strand', 'driver', 2), ('foot', 'root', 0)]:
        b = bones.new(name)
        b.parent = bones[parent]
        b.head = (0, 0, z)
        b.tail = (0, .1, z+1)
    bpy.ops.object.mode_set(mode='OBJECT')
    root, driver, foot = [rig.pose.bones[k] for k in ('root', 'driver', 'foot')]
    for frame in range(5, 14):
        t = (frame-5)*.1
        root.location.x = t
        foot.location.x = -t
        driver.rotation_quaternion = Quaternion((1, 0, 0), max(0, 3-abs(frame-8))*.2)
        root.keyframe_insert(data_path='location', frame=frame)
        foot.keyframe_insert(data_path='location', frame=frame)
        driver.keyframe_insert(data_path='rotation_quaternion', frame=frame)
    rig.animation_data.action.name = 'Step'
    stationary = rig.animation_data.action.copy()
    stationary.name = 'InPlace'
    stationary.use_fake_user = True
    for curve in list(stationary.fcurves):
        if curve.data_path == root.path_from_id('location'):
            stationary.fcurves.remove(curve)
    for name in ['Body', 'Dirty', 'Sole', 'Rigid']:
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 0, 2)], [], [(0, 1, 2)])
        o = bpy.data.objects.new(name, me)
        scene.collection.objects.link(o)
        o.modifiers.new('Skin', 'ARMATURE').object = rig
        groups = {n: o.vertex_groups.new(name=n) for n in ('root', 'driver', 'foot', 'Mask')}
        if name == 'Dirty':
            groups['root'].add([0], .25, 'REPLACE')
            groups['root'].add([2], .4, 'REPLACE')
            groups['driver'].add([0], .35, 'REPLACE')
            groups['foot'].add([0], .2, 'REPLACE')
            groups['Mask'].add([0, 1], .65, 'REPLACE')
            groups['root'].lock_weight = True
        elif name == 'Body':
            groups['root'].add([0, 1], 1, 'REPLACE')
            groups['driver'].add([2], 1, 'REPLACE')
        else:
            groups['foot' if name == 'Sole' else 'root'].add([0, 1, 2], 1, 'REPLACE')
    # A separate stationary, scaled rig and independently moving mesh.
    other = bpy.data.objects.new('Scaled', rig.data.copy())
    scene.collection.objects.link(other)
    other.scale = (.5, .75, 2)
    probe = bpy.data.objects.new('Probe', me.copy())
    scene.collection.objects.link(probe)
    probe.keyframe_insert(data_path='location', frame=5)
    probe.location.x = 1
    probe.keyframe_insert(data_path='location', frame=13)
    scene.frame_set(5)
    bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])


if __name__ == '__main__':
    apply()
