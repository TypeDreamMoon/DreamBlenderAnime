"""Synthetic tests only. Run in a fresh Blender background process."""
import bpy,sys
from pathlib import Path
args=sys.argv[sys.argv.index('--')+1:]
assert bpy.app.background
bpy.ops.wm.read_factory_settings(use_empty=True)
if args[0]=='load':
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
