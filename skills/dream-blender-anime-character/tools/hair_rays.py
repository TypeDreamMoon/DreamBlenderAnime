"""Blender background worker. Sample registered static hair only, in world millimetres."""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inputs import digest,relative_file


def imports(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    suffix=path.suffix.lower()
    opts=dict(filepath=str(path))
    if suffix=='.fbx':
        bpy.ops.import_scene.fbx(**opts,use_anim=False,use_image_search=False)
    elif suffix in ('.glb','.gltf'):
        bpy.ops.import_scene.gltf(**opts)
    elif suffix=='.npz':
        with np.load(path,allow_pickle=False) as data:
            xyz,t=data['xyz'],data['tri']
        if (xyz.ndim!=2 or xyz.shape[1]!=3 or not np.isfinite(xyz).all() or t.ndim!=2
                or t.shape[1]!=3 or not len(t) or t.dtype.kind not in 'iu'
                or t.min()<0 or t.max()>=len(xyz)):
            raise ValueError('expected finite xyz vertices and valid triangle indices')
        m=bpy.data.meshes.new('Sample')
        m.vertices.add(len(xyz))
        m.vertices.foreach_set('co',np.ascontiguousarray(xyz,dtype='f').ravel())
        m.loops.add(t.size)
        m.loops.foreach_set('vertex_index',np.ascontiguousarray(t,dtype='i').ravel())
        m.polygons.add(len(t))
        m.polygons.foreach_set('loop_start',np.arange(0,t.size,3,dtype='i'))
        m.update(calc_edges=True)
        obj=bpy.data.objects.new('Sample',m)
        bpy.context.scene.collection.objects.link(obj)
    elif suffix=='.obj':
        bpy.ops.wm.obj_import(**opts)
    elif suffix in ('.usd','.usdz'):
        bpy.ops.wm.usd_import(**opts)
    else:
        raise ValueError('use static hair FBX, GLB, OBJ, USD or triangulated NPZ')
    meshes=sorted((o for o in bpy.context.scene.objects if o.type=='MESH' and len(o.data.polygons)),key=lambda o:o.name)
    if not meshes or any(o.type=='ARMATURE' for o in bpy.context.scene.objects):
        raise ValueError('provide pure, static hair geometry')
    return meshes


def load_mesh(path,model,count):
    """Flatten object transforms before joining. Work only in an empty temporary scene."""
    objects=imports(path)
    rot=np.array(model.get('rotation',np.eye(3)),float)
    offset=np.array(model.get('offset_mm',[0,0,0]),float)
    scale=float(model['mm_per_unit'])
    if (rot.shape!=(3,3) or offset.shape!=(3,) or not np.isfinite(offset).all()
            or not 0<scale<math.inf or not np.allclose(rot.T@rot,np.eye(3),atol=1e-5)
            or not np.isclose(np.linalg.det(rot),1)):
        raise ValueError('expected positive uniform scale, proper rotation and 3D offset')
    bpy.context.view_layer.update()
    mats=[np.array(o.matrix_world) for o in objects]
    bpy.ops.object.select_all(action='DESELECT')
    for obj,mat in zip(objects,mats):
        if obj.modifiers or obj.data.shape_keys:
            raise ValueError('bake static geometry before checking')
        if obj.data.users>1:
            obj.data=obj.data.copy()
        data=np.empty((len(obj.data.vertices),3),'f')
        obj.data.vertices.foreach_get('co',data.ravel())
        data=(data@mat[:3,:3].T+mat[:3,3])@rot.T*scale+offset
        if not np.isfinite(data).all():
            raise ValueError('non-finite coordinates')
        obj.parent=None
        obj.matrix_world=np.eye(4).tolist()
        obj.data.vertices.foreach_set('co',data.astype('f').ravel())
        obj.data.update()
        obj.select_set(True)
    obj=objects[0]
    bpy.context.view_layer.objects.active=obj
    if len(objects)>1 and bpy.ops.object.join()!={'FINISHED'}:
        raise RuntimeError('could not join hair meshes')
    bpy.context.view_layer.update()
    mesh=obj.data
    mesh.calc_loop_triangles()
    xyz=np.empty((len(mesh.vertices),3),'f')
    faces=np.empty((len(mesh.loop_triangles),3),'i')
    mesh.vertices.foreach_get('co',xyz.ravel())
    mesh.loop_triangles.foreach_get('vertices',faces.ravel())
    if count is None:
        return xyz,faces
    # Sample barycentric coordinates uniformly by triangle area, not vertex density.
    area=np.empty(len(faces),'d')
    for j in range(0,len(faces),65536):
        tri=xyz[faces[j:j+65536]].astype(float)
        area[j:j+len(tri)]=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)*.5
    acc=np.cumsum(area)
    if not len(acc) or not 0<acc[-1]<math.inf:
        raise ValueError('empty mesh or zero area')
    rng=np.random.default_rng(173)
    tris=xyz[faces[np.searchsorted(acc,rng.random(count)*acc[-1],side='right')]]
    uv=rng.random((count,2))
    uv[uv.sum(axis=1)>1]=1-uv[uv.sum(axis=1)>1]
    samples=tris[:,0]+uv[:,0:1]*(tris[:,1]-tris[:,0])+uv[:,1:2]*(tris[:,2]-tris[:,0])
    info=dict(triangles=len(faces),area_mm2=float(acc[-1]),objects=len(objects),
              bounds_mm=[xyz.min(axis=0).tolist(),xyz.max(axis=0).tolist()])
    tree=BVHTree.FromObject(obj,bpy.context.evaluated_depsgraph_get(),deform=False,cage=False)
    return tree,samples,info


def depths(tree,azimuth,center,span,n):
    angle=math.radians(azimuth)
    c,s=math.cos(angle),math.sin(angle)
    dx,dy=-s,c
    start=center+np.array([s,-c,0])*span
    coords=((np.arange(n)+.5)/n-.5)*span
    columns=[(float(start[0]+c*x),float(start[1]+s*x)) for x in coords]
    cast=tree.ray_cast
    image=np.full((n,n),np.nan,'f')
    for i,h in enumerate(coords):
        z=float(start[2]-h)
        for j,(x,y) in enumerate(columns):
            distance=cast((x,y,z),(dx,dy,0),2*span)[3]
            if distance is not None:
                image[i,j]=span-distance
    if not np.isfinite(image).any() or np.isfinite(image[[0,-1]]).any() or np.isfinite(image[:,[0,-1]]).any():
        raise ValueError('empty or clipped view, check registration or widen span_mm')
    return image


def run(root,folder):
    job=json.loads((folder/'job.json').read_text(encoding='utf8'))
    profile=job['profile']
    loaded={}
    for name,model in profile['models'].items():
        path=relative_file(root,model['path'])
        if digest(path)!=job['hashes'][name]:
            raise RuntimeError('source changed during analysis')
        loaded[name]=load_mesh(path,model,profile['samples'])
    bounds=np.array([item[2]['bounds_mm'] for item in loaded.values()])
    lo,hi=bounds[:,0].min(axis=0),bounds[:,1].max(axis=0)
    center=np.array(profile.get('center_mm',(lo+hi)/2),float)
    span=float(profile.get('span_mm',np.linalg.norm(hi-lo)*1.06))
    if center.shape!=(3,) or not np.isfinite(center).all() or not 0<span<math.inf:
        raise ValueError('check camera settings')
    arrays={}
    for name,(tree,samples,_) in loaded.items():
        for view,angle in job['views'].items():
            arrays[name+'_'+view]=depths(tree,angle,center,span,profile['resolution'])
    if job.get('scalp'):
        path=Path(job['scalp'])
        if digest(path)!=job['scalp_hash']:
            raise ValueError('head changed during measurement')
        tree,_,_=load_mesh(path,dict(mm_per_unit=1),profile['samples'])
        for view,angle in job['views'].items():
            arrays['scalp_'+view]=depths(tree,angle,center,span,profile['resolution'])
    for a,b in job['pairs']:
        for src,dst in ((a,b),(b,a)):
            nearest=loaded[dst][0].find_nearest
            arrays[src+'_to_'+dst]=np.array([nearest(p)[3] for p in loaded[src][1].tolist()],float)
    np.savez(folder/'depths.npz',**arrays)
    info=dict(center_mm=center.tolist(),span_mm=span,blender=bpy.app.version_string,
              geometry={name:data[2] for name,data in loaded.items()})
    (folder/'meta.json').write_text(json.dumps(info,allow_nan=False),encoding='utf8')


if __name__=='__main__':
    run(*map(Path,sys.argv[sys.argv.index('--')+1:]))
