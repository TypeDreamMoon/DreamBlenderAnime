"""Check the reopened Atlas rig. All view overrides stay in memory."""
from pathlib import Path
import sys
import json
import math

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from atlas import MARKS


def verify(dest):
    from mathutils.bvhtree import BVHTree
    body=bpy.data.objects['Body']
    rig=bpy.data.objects['Atlas']
    keys=body.data.shape_keys.key_blocks
    sc=bpy.context.scene
    deps=bpy.context.evaluated_depsgraph_get()
    def sample():
        geo=body.evaluated_get(deps).data
        pts=np.empty(len(geo.vertices)*3,dtype='f')
        geo.vertices.foreach_get('co',pts)
        return pts.reshape(-1,3).copy()
    def set_gain(prop,value):
        rig[prop]=float(value)
        rig.update_tag()
        bpy.context.view_layer.update()
    influences=[]
    for v in body.data.vertices:
        w=[g.weight for g in v.groups if body.vertex_groups[g.group].name in rig.data.bones]
        assert w and abs(sum(w)-1)<1e-5
        influences.append(len(w))
    assert all(len(p.vertices)==4 for p in body.data.polygons)
    assert all(x.is_valid for x in body.data.shape_keys.animation_data.drivers)
    sc.frame_set(1)
    sub=body.modifiers[-1]
    sub.show_viewport=False
    bpy.context.view_layer.update()
    rest=sample()
    def candidates(xyz):
        geo=body.evaluated_get(deps).data
        assert np.isfinite(xyz).all()
        geo.calc_loop_triangles()
        tri=np.empty(3*len(geo.loop_triangles),dtype=np.int32)
        geo.loop_triangles.foreach_get('vertices',tri)
        tri=tri.reshape(-1,3)
        tree=BVHTree.FromPolygons(xyz.tolist(),tri.tolist(),all_triangles=True)
        pairs=np.asarray(tree.overlap(tree),dtype=np.int32).reshape(-1,2)
        pairs=pairs[pairs[:,0]<pairs[:,1]]
        shared=(tri[pairs[:,0],:,None]==tri[pairs[:,1],None,:]).any(axis=(1,2))
        hits=pairs[~shared]
        return hits,tri
    problems={}
    peak={}
    effects={}
    assert len([v for v in body.vertex_groups if v.name.startswith('LOOP_')])==19
    assert max(influences)<=4
    assert all(abs(rig[name]-1)<1e-6 for name in ('Helpers','Twist','Support'))
    assert all(x.is_valid for x in rig.animation_data.drivers)
    for frame in range(1,130):
        sc.frame_set(frame)
        xyz=sample()
        hits,tri=candidates(xyz)
        if len(hits):
            idx=tri[hits[0,0],0]
            problems[frame]=[len(hits),int(idx),[round(1000*float(p),1) for p in rest[idx]]]
        if frame in (33,65):
            weights={key.name:round(key.value,4) for key in list(keys)[1:]}
            for prop in ('Helpers','Twist','Support'):
                if prop=='Twist' and frame!=33:
                    continue
                set_gain(prop,0)
                raw=sample()
                set_gain(prop,1)
                diff=float(np.linalg.norm(xyz-raw,axis=1).max())*1000
                assert diff>.1, (frame,prop,diff)
                assert np.max(abs(sample()-xyz))<1e-6
                effects[f'{frame}/{prop}']=round(diff,4)
            assert np.max(abs(sample()-xyz))<1e-6
            peak[frame]=dict(weights=weights,delta_mm=round(float(np.linalg.norm(xyz-raw,axis=1).max())*1000,4))
            assert peak[frame]['delta_mm']>1
    error=float(np.linalg.norm(sample()-rest,axis=1).max()*1000)
    assert error<.01
    sc.frame_set(1)
    sub.show_viewport=True
    bpy.context.view_layer.update()
    # Independently inspect evaluated level-one samples at the pose extremes.
    subd={}
    for frame in MARKS:
        sc.frame_set(frame)
        xyz=sample()
        assert len(xyz)>len(rest)
        subd[frame]=len(candidates(xyz)[0])
    sc.frame_set(1)
    result=dict(blender=bpy.app.version_string,vertices=len(rest),quads=len(body.data.polygons),
                max_influences=max(influences),bones=len(rig.data.bones),marks=MARKS,
                height_mm=round(float(np.ptp(rest[:,2]))*1000,2),frames=129,
                corrected=peak,reset_mm=error,control_candidates=problems,
                switches_mm=effects,subdivision_1_candidates=subd)
    with (dest/'audit.json').open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2)
    if problems or any(subd.values()):
        raise RuntimeError('Review non-adjacent triangle candidates in audit.json')


def preview(dest):
    from math import radians
    sc=bpy.context.scene
    body=bpy.data.objects['Body']
    camera=bpy.data.objects.new('Inspection',bpy.data.cameras.new('Orthographic'))
    sc.collection.objects.link(camera)
    sc.camera=camera
    cam=camera.data
    cam.type='ORTHO'
    cam.ortho_scale=1.84
    sc.render.engine='BLENDER_WORKBENCH'
    sc.display.render_aa='16'
    shader=sc.display.shading
    shader.light='STUDIO'
    shader.studio_light='paint.sl'
    shader.color_type='MATERIAL'
    shader.show_cavity=True
    shader.cavity_type='BOTH'
    shader.curvature_ridge_factor=.75
    shader.curvature_valley_factor=.8
    shader.show_specular_highlight=False
    sc.world=sc.world or bpy.data.worlds.new("Porcelain")
    sc.world.color=(.79,.83,.87)
    sc.view_settings.view_transform='Standard'
    sc.render.resolution_percentage=100
    sc.render.resolution_x,sc.render.resolution_y=1080,1260
    sc.render.image_settings.file_format='PNG'
    sc.render.image_settings.color_mode='RGB'
    for name,angle,frame in [('Front',0,1),('Side',90,1),('Back',180,1),
                             ('Quarter',32,1),('T',0,9),
                             ('Reach',24,17),('Flex',54,33),('Squat',75,65),('Stride',-32,97)]:
        sc.frame_set(frame)
        cam.ortho_scale=2.1 if frame==9 else 1.84
        camera.rotation_euler=(math.pi/2,0,radians(angle))
        camera.location=Vector((0,0,.84))+camera.rotation_euler.to_matrix() @ Vector((0,0,4))
        sc.render.filepath=str(dest/(name+'.png'))
        bpy.ops.render.render(write_still=True)
        if frame in (33,65):
            rig=bpy.data.objects['Atlas']
            rig['Support']=0.0
            rig.update_tag()
            bpy.context.view_layer.update()
            sc.render.filepath=str(dest/(name+'Raw.png'))
            bpy.ops.render.render(write_still=True)
            rig['Support']=1.0
            rig.update_tag()
            bpy.context.view_layer.update()
    sc.frame_set(1)
    cam.ortho_scale=1.84
    body.modifiers[-1].show_render=False
    body.modifiers[-1].show_viewport=False
    for face in body.data.polygons:
        face.material_index=0
        face.use_smooth=False
    lines=body.copy()
    lines.data=body.data.copy()
    sc.collection.objects.link(lines)
    for face in lines.data.polygons:
        face.material_index=1
    wire=lines.modifiers.new('Control edges','WIREFRAME')
    wire.use_even_offset=False
    wire.thickness=.00125
    wire.offset=1
    shader.show_cavity=False
    for name,angle,x,y,z,size in [('Wire',18,0,0,.84,1.84),('WireBack',156,0,0,.84,1.84),('Hip',-28,0,0,.885,.56),
                                   ('Shoulder',32,.155,0,1.285,.45),('Hand',68,.55,-.019,.87,.32),
                                   ('Knee',43,.092,-.008,.465,.34)]:
        cam.ortho_scale=size
        wire.thickness=.00125 if size>1 else .00068
        camera.rotation_euler=(math.pi/2,0,radians(angle))
        camera.location=Vector((x,y,z))+camera.rotation_euler.to_matrix() @ Vector((0,0,4))
        sc.render.filepath=str(dest/(name+'.png'))
        bpy.ops.render.render(write_still=True)


def free_pose(dest):
    rig=bpy.data.objects['Atlas']
    bpy.context.scene.frame_set(1)
    rig.animation_data.action=None
    rig.show_in_front=True
    bpy.context.scene.tool_settings.use_keyframe_insert_auto=False
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='POSE')
    rig.data.bones.active=rig.data.bones['forearm.L']
    rig.data.bones.active.select=True
    path=dest/'Atlas_Pose.blend'
    if path.exists():
        raise FileExistsError(path)
    if bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True,copy=True) != {'FINISHED'}:
        raise RuntimeError('Could not save the free pose copy')


def check_pose():
    from mathutils import Quaternion
    rig=bpy.data.objects['Atlas']
    assert rig.animation_data.action is None
    assert not bpy.context.scene.tool_settings.use_keyframe_insert_auto
    body=bpy.data.objects['Body']
    def read():
        bpy.context.view_layer.update()
        m=body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        return np.array([p.co[:] for p in m.vertices])
    rest=read()
    for name in ('forearm.L','forearm.R','shin.L','shin.R'):
        pb=rig.pose.bones[name]
        held=pb.rotation_quaternion.copy()
        pb.rotation_quaternion=Quaternion((1,0,0),-.81 if name.startswith('forearm') else .81)
        assert np.max(abs(read()-rest))>.05
        assert body.data.shape_keys.key_blocks['Support.'+name].value>.01
        pb.rotation_quaternion=held
        assert np.max(abs(read()-rest))<1e-6
    print('Atlas free pose passed')


if __name__=='__main__':
    if not bpy.app.background:
        raise RuntimeError('Use a separate background process')
    mode=sys.argv[sys.argv.index('--')+1]
    dest=Path(bpy.data.filepath).parent
    if mode=='pose':
        check_pose()
    elif mode in ('views','data'):
        verify(dest)
        free_pose(dest)
        if mode=='views':
            bpy.ops.wm.open_mainfile(filepath=str(dest/'Atlas.blend'),use_scripts=False)
            preview(dest)
    else:
        raise ValueError(mode)
