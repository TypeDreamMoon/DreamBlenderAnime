"""Known widths, an animated bend, and two non-equivalent facial responses."""
import sys
import bpy
from mathutils import Quaternion


def create():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    def link(name, data=None):
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        return obj

    bpy.ops.object.armature_add(enter_editmode=True)
    rig = bpy.context.object
    rig.name = 'Rig'
    bones = rig.data.edit_bones
    root = bones[0]
    root.name, root.head, root.tail = 'root', (0, -1, 0), (0, 0, 0)
    joint = bones.new('joint')
    joint.head, joint.tail, joint.parent = (0, 0, 0), (0, 2, 0), root
    outside = bones.new('outside')
    outside.head, outside.tail = (4, 0, 0), (4, 2, 0)
    bpy.ops.object.mode_set(mode='OBJECT')
    joint = rig.pose.bones['joint']
    bpy.ops.mesh.primitive_cube_add()
    body = bpy.context.object
    body.name = 'Body'
    for v in body.data.vertices:
        v.co.y += 1
    body.scale = (2, 1, .5)
    body.vertex_groups.new(name='joint').add(list(range(8)), 1, 'REPLACE')
    body.modifiers.new('Skin', 'ARMATURE').object = rig
    body.shape_key_add(name='Basis')
    compress = body.shape_key_add(name='Compress')
    for v in compress.data:
        v.co.z *= .6
    pivot = link('Pivot')
    rig.parent = body.parent = pivot
    pivot.rotation_euler = (.2, -.1, .4)
    pivot.location = (1, -2, .2)
    control = link('Control')
    control['Still'] = .2
    for frame, strength in enumerate([0., .5, 1., .5, 0.], 1):
        joint.rotation_quaternion = Quaternion((1, 0, 0), .8*strength)
        joint.keyframe_insert(data_path='rotation_quaternion', frame=frame)
        compress.value = strength
        compress.keyframe_insert(data_path='value', frame=frame)
        control['Smile'] = strength
        control['Blink'] = -1. if frame == 4 else 0.
        for name in ('Smile', 'Blink'):
            control.keyframe_insert(data_path='["'+name+'"]', frame=frame)
    for name, expression in [('Face', 'v*v'), ('Linear', 'v')]:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(0, 0, 0), (2, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        obj = link(name, mesh)
        obj.parent = pivot
        obj.shape_key_add(name='Basis')
        key = obj.shape_key_add(name='Smile')
        key.data[1].co.x += 1
        driver = key.driver_add('value').driver
        var = driver.variables.new()
        var.name = 'v'
        var.targets[0].id = control
        var.targets[0].data_path = '["Smile"]'
        driver.expression = expression
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])


if __name__ == '__main__':
    create()
