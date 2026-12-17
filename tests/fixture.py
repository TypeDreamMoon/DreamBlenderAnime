"""Synthetic tests only. Run in a fresh Blender background process."""
import bpy,sys
from pathlib import Path
args=sys.argv[sys.argv.index('--')+1:]
assert bpy.app.background
if args[0]!='pose':
    bpy.ops.wm.read_factory_settings(use_empty=True)
if args[0]=='pose':
    sys.dont_write_bytecode=True
    sys.path.insert(0,args[1])
    import numpy as np
    from pose_targets import positions,solve_pose,compare_fixed
    ob=bpy.context.scene.objects['Left']
    ob.shape_key_add(name='Basis')
    ob.scale=(2.,3.,.5)
    ref=positions(ob)
    ids=[0,1]
    goals=ref[ids]+[.08,.09,.05]
    d,err=solve_pose(ob,ids,goals,limit=.2,tolerance=1.e-5)
    assert err<=1.e-5 and np.allclose(d,[[.04,.03,.1]]*2,atol=1.e-5)
    try:solve_pose(ob,ids,goals,limit=.01,tolerance=1.e-5)
    except ValueError as ex:assert 'exceeds limit' in str(ex)
    else:raise AssertionError('oversize offsets allowed')
    assert len(ob.data.shape_keys.key_blocks)==1
    assert compare_fixed(ref,positions(ob),range(4),0)['passed']
    ob.modifiers.new('Change order','NODES')
    try:solve_pose(ob,ids,goals,limit=.2,tolerance=1.e-5)
    except ValueError as ex:assert 'non-armature' in str(ex)
    else:raise AssertionError('node stack allowed')
elif args[0]=='load':
    path=args[1]
    if path.endswith('.glb'):bpy.ops.import_scene.gltf(filepath=path)
    else:bpy.ops.import_scene.fbx(filepath=path)
    meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
    assert len(meshes)>10 and any('Bodice' in o.name for o in meshes)
    assert not any('Head' in o.name or 'Fit.Body' in o.name for o in meshes)
    print('round trip',len(meshes))
else:
    for i,name in enumerate(['Left','Right','Stacked','Partial']):
        v=[(i,0,0),(i+1,0,0),(i+1,0,1),(i,0,1)]
        f=[(0,1,2,3)]
        if i>=2:
            v+=[(x,1,z) for x,y,z in v]
            f.append((4,5,6,7))
        m=bpy.data.meshes.new(name)
        m.from_pydata(v,[],f)
        m.update()
        ob=bpy.data.objects.new(name,m)
        bpy.context.scene.collection.objects.link(ob)
        u=m.uv_layers.new()
        for j,point in enumerate(u.data):
            x,y=[(0,0),(1,0),(1,1),(0,1)][j%4]
            point.uv=(x*.7+(.25 if i==3 and j>3 else 0),y)
        ob.keyframe_insert(data_path='location',frame=1)
        ob.location.z=1
        ob.keyframe_insert(data_path='location',frame=2)
        if name=='Right':
            ob.location.x=.003
            ob.keyframe_insert(data_path='location',frame=3)
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=args[0])
