"""Two saved rigs with identical counts, different bind and body corner order."""
from pathlib import Path
import sys

import bpy

folder = Path(sys.argv[-1])
for dest in (False, True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.object.armature_add(enter_editmode=True)
    rig = bpy.context.object
    bones = rig.data.edit_bones
    root = bones[0]
    root.name = "root"
    root.roll = 0.025 if dest else 0.
    arm = bones.new('arm')
    arm.head, arm.tail, arm.parent = (0,0,1), (1,0,1), root
    cuff = bones.new('other' if dest else 'cuff')
    cuff.head, cuff.tail, cuff.parent = (1,0,1), (2,0,1), arm
    bpy.ops.object.mode_set(mode='OBJECT')

    def piece(name, coll, tri=False):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)], [],
                         [(0,1,2),(0,2,3)] if tri else [(0,1,2,3)])
        mesh.update()
        ob = bpy.data.objects.new(name, mesh)
        coll.objects.link(ob)
        ob.modifiers.new('Skin','ARMATURE').object = rig
        return ob

    body = piece('Next' if dest else 'Body',scene.collection,dest)
    if not dest:
        scene['outfit'] = 0
        dress = bpy.data.collections.new('Coat')
        scene.collection.children.link(dress)
        lining = bpy.data.collections.new('Lining')
        dress.children.link(lining)
        top = piece('Jacket',dress)
        top.data.uv_layers.new(name='cloth')
        top.vertex_groups.new(name='arm').add([0,1,2,3],1,'REPLACE')
        top.shape_key_add(name='Basis')
        bend = top.shape_key_add(name='Bend')
        bend.data[1].co.z += 0.125
        orphan = bend.driver_add('value').driver
        orphan.type = 'AVERAGE'
        var = orphan.variables.new()
        var.targets[0].id_type = 'KEY'
        var.targets[0].data_path = 'key_blocks["Lost"].value'
        driver = top.driver_add('hide_render').driver
        driver.type = 'AVERAGE'
        t = driver.variables.new().targets[0]
        t.id_type='SCENE'
        t.id=scene
        t.data_path='["outfit"]'
        sleeve=piece('Sleeve',lining)
        sleeve.vertex_groups.new(name='cuff').add([0,1,2],0.5,'REPLACE')
        sleeve.hide_viewport=True
        flap = piece('Flap',scene.collection)
        bevel = flap.modifiers.new('Edge','BEVEL')
        bevel.limit_method = 'NONE'
        bevel.affect = 'VERTICES'
        bevel.width = 0.1
        bevel.driver_add('segments').driver.expression = '1 if frame != 2 else 3'
        flap.modifiers.new('Detail','TRIANGULATE').show_render = False
        body.shape_key_add(name='Basis')
        key = body.shape_key_add(name='Lift')
        key.data[1].co.z += 0.1
        key.driver_add('value').driver.expression = '0.2 + (frame-1)*0.25'
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/('latest.blend' if dest else 'clothes.blend')))
