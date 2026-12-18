"""Build the Atlas 01 rig in Blender background mode."""
import sys
import math
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, Quaternion

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0, str(HERE))
from atlas_cage import Cage

SCENE = bpy.context.scene
PALETTE = (('Ceramic', 'C7D8DF'), ('Graphite', '273A51'), ('Amber', 'FFAB38'), ('Lagoon', '258F94'))
MARKS = {1:'Neutral', 9:'T pose', 17:'Reach', 33:'Flex', 49:'Release', 65:'Squat',
         81:'Stand', 97:'Stride L', 113:'Stride R', 129:'Neutral'}
BENDS = {'shin': 88, 'forearm': 102}


def rgb(code):
    return tuple((int(code[i:i+2],16)/255)**2.2 for i in (0,2,4))+(1,)


def mesh(cage):
    data = bpy.data.meshes.new('Atlas.Control')
    data.from_pydata([p/1000 for p in cage.points], [], cage.faces)
    assert not data.validate()
    obj = bpy.data.objects.new('Body',data)
    SCENE.collection.objects.link(obj)
    for name, code in PALETTE:
        m = bpy.data.materials.new(name)
        m.diffuse_color = rgb(code)
        data.materials.append(m)
    for face,panel in zip(data.polygons,cage.panels):
        face.material_index=panel
        face.use_smooth=True
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    assert all(e.is_manifold for e in bm.edges)
    assert all(v.is_manifold for v in bm.verts)
    if bm.calc_volume(signed=True)<0:
        bmesh.ops.reverse_faces(bm,faces=list(bm.faces))
    bm.to_mesh(data)
    bm.free()
    data.update()
    for name,ids in cage.groups.items():
        obj.vertex_groups.new(name=name).add(ids,1,'REPLACE')
    for n in cage.bones:
        if n!='root':
            obj.vertex_groups.new(name=n)
    for i,w in enumerate(cage.weights):
        w=w.copy()
        x,y,z=cage.points[i]
        if 75 < abs(x) < 290 and 1150 < z < 1400 and ('chest' in w or any(n.startswith('clavicle') for n in w)):
            k='.L' if x>0 else '.R'
            clav=min(1,max(0,(abs(x)-76)/77))*min(1,max(0,(z-1170)/120))
            arm=min(1,max(0,(abs(x)-130)/87))
            arm=arm*arm*(3-2*arm)
            w={'chest':(1-clav)*(1-arm),'clavicle'+k:clav*(1-arm),'arm'+k:arm}
        if 715 < z < 990 and abs(x) < 205:
            # Keep the shared saddle mobile without pinning it to either thigh.
            t=min(1,max(0,(963-z)/237))
            across=min(1,max(0,.5+x/86))
            w={'pelvis':1-t,'thigh.L':t*across,'thigh.R':t*(1-across)}
        for suffix in ('.L','.R'):
            for parent,child,helper in (('thigh','shin','patella'),('arm','forearm','elbow')):
                if w.get(parent+suffix,0)>0 and w.get(child+suffix,0)>0:
                    t=w[child+suffix]
                    share=1.25*t*(1-t)
                    w={parent+suffix:(1-t)*(1-share),child+suffix:t*(1-share),helper+suffix:share}
            if w.get('forearm'+suffix,0)>0:
                tip=cage.bones['forearm'+suffix][2]
                distance=(cage.points[i]-tip).length
                t=min(1,max(0,(203-distance)/178))
                share=w['forearm'+suffix]*t
                w['forearm'+suffix]-=share
                w['twist'+suffix]=share
        for n,weight in w.items():
            if weight>0:
                obj.vertex_groups[n].add([i],float(weight),'REPLACE')
    return obj


def skeleton(cage,body):
    arm=bpy.data.armatures.new('Atlas.Skeleton')
    rig=bpy.data.objects.new('Atlas',arm)
    SCENE.collection.objects.link(rig)
    rig.show_in_front=False
    arm.display_type='STICK'
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for name,(parent,head,tail,x) in cage.bones.items():
        b=arm.edit_bones.new(name)
        b.head,b.tail=head/1000,tail/1000
        b.use_deform=name!='root'
        if parent:
            b.parent=arm.edit_bones[parent]
        b.align_roll(x.cross((tail-head).normalized()))
    bpy.ops.object.mode_set(mode='OBJECT')
    for prop in ('Helpers','Twist'):
        rig[prop]=1.0
        rig.id_properties_ui(prop).update(min=0.0,max=1.0,description='Scale auxiliary rotation')
    for suffix in ('.L','.R'):
        for helper,target in (('patella','shin'),('elbow','forearm'),('twist','hand')):
            c=rig.pose.bones[helper+suffix].constraints.new('COPY_ROTATION')
            c.target=rig
            c.subtarget=target+suffix
            c.owner_space=c.target_space='LOCAL'
            c.use_x=helper!='twist'
            c.use_y=helper=='twist'
            c.use_z=False
            control='Twist' if helper=='twist' else 'Helpers'
            driver=c.driver_add('influence').driver
            variable=driver.variables.new()
            variable.name='amount'
            variable.type='SINGLE_PROP'
            variable.targets[0].id=rig
            variable.targets[0].data_path=f'["{control}"]'
            driver.expression='amount*0.5'
    body.parent=rig
    mod=body.modifiers.new('01   Skin','ARMATURE')
    mod.object=rig
    sub=body.modifiers.new('02   Surface','SUBSURF')
    sub.levels=1
    sub.render_levels=2
    sub.show_only_control_edges=True
    return rig


def correctives(cage,body,rig):
    rig['Support']=1.0
    rig.id_properties_ui('Support').update(min=0.0,max=1.0,description='Elbow and knee volume correction')
    body.shape_key_add(name='Basis')
    for bone,info in cage.joints.items():
        key=body.shape_key_add(name='Support.'+bone,from_mix=False)
        for index,shift in info['shift'].items():
            key.data[index].co += shift/1000
        driver=key.driver_add('value').driver
        v=driver.variables.new()
        v.name='bend'
        v.type='TRANSFORMS'
        tr=v.targets[0]
        tr.id=rig
        tr.bone_target=bone
        tr.transform_type='ROT_X'
        tr.transform_space='LOCAL_SPACE'
        tr.rotation_mode='SWING_TWIST_X'
        v=driver.variables.new()
        v.name='gain'
        v.type='SINGLE_PROP'
        v.targets[0].id=rig
        v.targets[0].data_path='["Support"]'
        maximum=math.radians(BENDS[bone.split('.')[0]])
        driver.expression=f'gain * min(1, max(0, {info["sign"]} * bend / {maximum:.8f}))**2'


def animate(rig,body):
    sc=SCENE
    sc.frame_start,sc.frame_end=1,129
    sc.render.fps=24
    for frame,label in MARKS.items():
        sc.timeline_markers.new(label,frame=frame)
        def rotate(name,axis,angle):
            bone=rig.pose.bones[name]
            local=bone.bone.matrix_local.to_quaternion().inverted() @ Vector(axis)
            bone.rotation_quaternion=Quaternion(local,math.radians(angle))
        for bone in rig.pose.bones:
            bone.rotation_mode='QUATERNION'
            bone.rotation_quaternion=(1,0,0,0)
            bone.location=(0,0,0)
        for sign,k in ((1,'.L'),(-1,'.R')):
            def hinge(n,angle):
                rig.pose.bones[n+k].rotation_quaternion=Quaternion((1,0,0),math.radians(angle))
            if frame==9:
                rotate('clavicle'+k,(0,1,0),-sign*9)
                rotate('arm'+k,(0,1,0),-sign*38.93)
            elif frame==17:
                rotate('clavicle'+k,(0,1,0),-sign*19)
                rotate('arm'+k,(0,1,0),-sign*51)
                hinge('forearm',-18)
                rotate('head',(0,0,1),25)
            elif frame==33:
                hinge('forearm',-102)
                hinge('arm',-12)
                rotate('hand'+k,(0,1,0),sign*12)
                rig.pose.bones['hand'+k].rotation_quaternion @= Quaternion((0,1,0),math.radians(sign*38))
                for name in ['index','middle','ring','little']:
                    rotate(name+k,(0,-1,0),sign*33)
                rotate('thumb'+k,(1,0,0),-12)
                rotate('neck',(1,0,0),14)
            elif frame==65:
                hinge('thigh',-60)
                hinge('shin',88)
                hinge('ankle',-28)
                hinge('arm',-55)
                hinge('forearm',-25)
                rotate('spine',(1,0,0),18)
                rotate('head',(1,0,0),-14)
            elif frame in (97,113):
                lead=(frame==97)==(sign==1)
                hinge('thigh',-52 if lead else 18)
                hinge('shin',52 if lead else 39)
                hinge('ankle',0 if lead else 10)
                hinge('arm',36 if lead else -31)
                hinge('forearm',-64)
                rotate('spine',(0,0,1),-10 if frame==97 else 10)
        if frame in (65,97,113):
            bpy.context.view_layer.update()
            delta=rig.data.bones['ankle.L'].head_local-rig.pose.bones['ankle.L'].head
            if frame!=65:
                pts=body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices
                delta=Vector((0,0,-min(v.co.z for v in pts)))
            rig.pose.bones['pelvis'].location=rig.data.bones['pelvis'].matrix_local.to_quaternion().inverted()@delta
        for bone in rig.pose.bones:
            if not bone.constraints:
                bone.keyframe_insert('rotation_quaternion',frame=frame,group=bone.name)
        rig.pose.bones['pelvis'].keyframe_insert('location',frame=frame,group='pelvis')
    rig.animation_data.action.name='Atlas · Joint study'
    rig.animation_data.action.use_fake_user=True
    sc.frame_set(1)


def build(path):
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError('Build only in a fresh background scene')
    if path.exists():
        raise FileExistsError(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    global SCENE
    SCENE=bpy.context.scene
    SCENE.name='Atlas 01'
    SCENE.unit_settings.system='METRIC'
    cage=Cage().trunk()
    body=mesh(cage)
    rig=skeleton(cage,body)
    correctives(cage,body,rig)
    animate(rig,body)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                space=area.spaces.active
                space.shading.color_type='MATERIAL'
                space.overlay.show_floor=False
                space.overlay.show_axis_x=False
                space.overlay.show_axis_y=False
                space.overlay.show_relationship_lines=False
                space.region_3d.view_location=(0,0,.84)
                space.region_3d.view_distance=2.55
                space.region_3d.view_perspective='ORTHO'
                space.region_3d.view_rotation=Quaternion((1,0,0),math.pi/2)
    bpy.data.texts.new('Atlas - Start').write(
        'Atlas 01  /  Control mesh + FK joint study\n'
        'Body: Tab for edit cage. LOOP_* = verified rings. RG_* = joint zones.\n'
        'Atlas: custom properties Twist / Helpers / Support (0 to 1). Alt-Z to see bones.\n'
        'Press Space to play. Study poses only, not a locomotion cycle.\n'
        'Detach the action at frame 1 on a copy for free poses.\n'
        + '\n'.join(f'F{frame:03d}   {name}' for frame,name in MARKS.items()))
    rig.select_set(False)
    body.select_set(True)
    bpy.context.view_layer.objects.active=body
    if bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True) != {'FINISHED'}:
        raise RuntimeError('Blender did not save the reference')

if __name__=='__main__':
    target = Path(sys.argv[sys.argv.index('--')+1]).resolve()
    build(target)
