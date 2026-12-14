"""Isolated Blender worker. Do not run inside an interactive session."""
import sys,json,math
from pathlib import Path
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
assert bpy.app.background
job=json.loads(sys.argv[sys.argv.index('--')+1])
action=job['action']
if action=='doctor':
    print('Stock API:',bpy.app.version_string,'NumPy',np.__version__,'GLB',hasattr(bpy.ops.export_scene,'gltf'))
    if bpy.app.version<(4,5,0):raise RuntimeError('Use Blender 4.5 or later')
    print('Dream doctor OK')
    sys.exit(0)
out=Path(job['out'])
def dump(name,d):
    (out/name).write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def build():
    from forms import Draft
    import mannequin,wardrobe
    if action=='demo':
        bpy.ops.wm.read_factory_settings(use_empty=True)
        d=Draft(job['settings'])
        mannequin.base(d)
        mannequin.head(d)
        mannequin.hair(d)
        pts=np.array([v.co[:] for o in d.layers['Body'].objects for v in o.data.vertices])*1000
    else:
        d,pts=wardrobe.snapshot(job)
    fit=wardrobe.fit(d,pts)
    dump('pattern.json',fit)
    dump('settings.json',job['settings'])
    d.scene['DreamDraft']=action
    d.scene['DreamStyle']=job['settings']['style']
    d.scene['DreamUnit']=float(d.scale)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                space=area.spaces.active
                space.overlay.show_overlays=False
                space.shading.color_type='MATERIAL'
                space.region_3d.view_location=Vector(d.origin)+Vector((0,0,810*d.scale))
                space.region_3d.view_distance=2300*d.scale
                space.region_3d.view_rotation=Vector((0,1,0)).to_track_quat('-Z','Y')
                space.region_3d.view_perspective='ORTHO'
    bpy.context.view_layer.update()
    if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(out/'character.blend'),compress=True):
        raise RuntimeError('save failed')

def overlap(tris):
    # Coplanar candidate pairs. SAT excludes adjacent triangles touching only on an edge.
    if len(tris)>80000:return None
    # Highly stacked UVs can produce a quadratic candidate list. Skip pathological inputs.
    _,counts=np.unique(np.round(np.mean(tris,axis=1),7),axis=0,return_counts=True)
    if len(counts) and counts.max()>128:return None
    if not len(tris):return 0
    # Bucket in UV space. A 3D face-overlap query can miss coplanar islands.
    n=max(1,int(np.sqrt(len(tris)/3)))
    lo,hi=tris.min(1),tris.max(1)
    base=lo.min(0)
    scale=n/np.maximum(1e-9,hi.max(0)-base)
    start=np.floor((lo-base)*scale).astype(int)
    end=np.maximum(start,np.ceil((hi-base)*scale).astype(int)-1)
    if np.prod(end-start+1,axis=1).sum()>1500000:return None
    cells={}
    hits=[]
    visits=0
    for i,((x0,y0),(x1,y1)) in enumerate(zip(start.tolist(),end.tolist())):
        found=set()
        for x in range(x0,x1+1):
            for y in range(y0,y1+1):
                bucket=cells.setdefault((x,y),[])
                visits+=len(bucket)
                if visits>12000000:return None
                found.update(bucket)
                bucket.append(i)
        for j in found:
            if lo[i,0]<hi[j,0] and lo[j,0]<hi[i,0] and lo[i,1]<hi[j,1] and lo[j,1]<hi[i,1]:
                hits.append((i,j))
        if len(hits)>1000000:return None
    pairs=np.asarray(hits,dtype=int)
    if not len(pairs):return 0
    total=0
    for batch in np.array_split(pairs,1+len(pairs)//5000):
        a,b=tris[batch[:,0]],tris[batch[:,1]]
        edges=np.concatenate((np.roll(a,1,1)-a,np.roll(b,1,1)-b),1)
        axes=edges[:,:,[1,0]]*[-1,1]
        pa,pb=a@axes.transpose(0,2,1),b@axes.transpose(0,2,1)
        span=np.minimum(pa.max(1),pb.max(1))-np.maximum(pa.min(1),pb.min(1))
        total+=int(np.all(span>1e-11,axis=1).sum())
    return total

def uv_stats(me):
    layer=me.uv_layers.active
    if not layer or not me.loop_triangles:return {'uv':None}
    u=np.empty(len(me.loops)*2,dtype=np.float32)
    layer.data.foreach_get('uv',u)
    if not np.isfinite(u).all():return {'uv':layer.name,'invalid':True}
    uv=u.reshape(-1,2).astype(float)
    idx=np.empty(len(me.loop_triangles)*3,dtype=np.int32)
    me.loop_triangles.foreach_get('loops',idx)
    t=uv[idx.reshape(-1,3)]
    a,b=t[:,1]-t[:,0],t[:,2]-t[:,0]
    area=a[:,0]*b[:,1]-a[:,1]*b[:,0]
    s={'uv':layer.name,'outside_loops':int(((uv<-.00001)|(uv>1.00001)).any(1).sum()),
       'negative_triangles':int((area< -1e-12).sum()),'collapsed_triangles':int((abs(area)<=1e-12).sum())}
    if job['overlaps']:s['overlap_pairs']=overlap(t[abs(area)>1e-12])
    return s

def audit():
    scene=bpy.context.scene
    if job.get('expected') and not scene.get('DreamDraft'):raise RuntimeError('failed reload')
    obs=[o for o in bpy.context.visible_objects if o.type=='MESH']
    if not obs:raise RuntimeError('no visible meshes')
    deps=bpy.context.evaluated_depsgraph_get()
    report={'blender':bpy.app.version_string,'scope':'Visible meshes / active source UV per object / evaluated triangle totals / current pose',
            'meshes':{},'contact_pairs':[],'draft':scene.get('DreamDraft','external'),'missing_images':[]}
    for image in bpy.data.images:
        if image.source=='FILE' and image.filepath and not image.packed_file and not Path(bpy.path.abspath(image.filepath,library=image.library)).is_file():
            report['missing_images'].append(image.name)
    for o in obs:
        me=o.data
        ev=o.evaluated_get(deps).data
        report['meshes'][o.name]={'vertices':len(me.vertices),'triangles':len(me.loop_triangles),'evaluated_triangles':len(ev.loop_triangles),
                                  'material_slots':len(me.materials),'armature':bool(o.find_armature()),**uv_stats(me)}
    def tree(name):
        o=scene.objects[name].evaluated_get(deps)
        return (o,BVHTree.FromPolygons([o.matrix_world@v.co for v in o.data.vertices],[p.vertices[:] for p in o.data.polygons]))
    pairs=list(job['pair'])
    if scene.get('DreamDraft')=='outfit' and scene.objects.get('Fit.Body'):
        pairs+=[['Fit.Body',o.name] for o in obs if o.name!='Fit.Body' and ['Fit.Body',o.name] not in pairs]
    for a,b in pairs:
        _,ta=tree(a)
        ob,tb=tree(b)
        hits=ta.overlap(tb)
        record={'a':a,'b':b,'intersecting_face_pairs':len(hits)}
        if hits:
            pts=np.array([ob.matrix_world@ob.data.polygons[i].center for i in set(j for _,j in hits)])
            record['b_face_centers_world_bounds']=[pts.min(0).tolist(),pts.max(0).tolist()]
        report['contact_pairs'].append(record)
    data=report['meshes']
    report['summary']={'objects':len(data),'missing_uv':[n for n,r in data.items() if not r['uv']],
      'triangles':sum(r['evaluated_triangles'] for r in data.values()),
      'uv_review':[n for n,r in data.items() if r.get('invalid') or r.get('collapsed_triangles') or r.get('outside_loops') or r.get('overlap_pairs') or ('overlap_pairs' in r and r['overlap_pairs'] is None)]}
    dump('audit.json',report)
    print('Dream audit',report['summary'])
    return obs

def render(obs):
    scene=bpy.context.scene
    deps=bpy.context.evaluated_depsgraph_get()
    bounds=[]
    for ob in obs:
        ev=ob.evaluated_get(deps)
        bounds.extend([ev.matrix_world@Vector(c) for c in ev.bound_box])
    bb=np.array(bounds)
    center=Vector((bb.max(0)+bb.min(0))*.5)
    size=max(np.ptp(bb,axis=0))
    cam=bpy.data.objects.new('Preview',bpy.data.cameras.new('Preview'))
    scene.collection.objects.link(cam)
    scene.camera=cam
    cam.data.type='ORTHO'
    cam.data.ortho_scale=size*1.10
    cam.data.clip_start=size/1000
    cam.data.clip_end=size*10
    scene.render.engine='BLENDER_WORKBENCH'
    scene.render.resolution_x=scene.render.resolution_y=job['size']
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.render.film_transparent=False
    scene.render.use_compositing=False
    scene.render.use_sequencer=False
    scene.render.use_border=False
    scene.view_settings.view_transform='Standard'
    scene.world=bpy.data.worlds.new('Preview World')
    scene.world.color=(.78,.80,.85)
    scene.render.pixel_aspect_x=scene.render.pixel_aspect_y=1.
    scene.render.use_multiview=False
    scene.view_settings.look='None'
    scene.view_settings.exposure=0
    scene.view_settings.gamma=1
    sh=scene.display.shading
    sh.light='STUDIO'
    sh.color_type='MATERIAL'
    sh.background_type='WORLD'
    sh.show_specular_highlight=False
    sh.show_cavity=True
    sh.cavity_type='WORLD'
    sh.curvature_ridge_factor=.4
    sh.cavity_ridge_factor=.25
    sh.cavity_valley_factor=1.1
    scene.display.render_aa='16'
    for name,deg in [('front',0),('turn',36),('side',90),('back',180)]:
        r=math.radians(deg)
        direction=Vector((math.sin(r),-math.cos(r),0))
        cam.location=center+direction*size*3
        cam.rotation_euler=(-direction).to_track_quat('-Z','Y').to_euler()
        scene.render.filepath=str(out/(name+'.png'))
        if 'FINISHED' not in bpy.ops.render.render(write_still=True):raise RuntimeError('render failed')
        if job['views']=='front':break

if action in ('demo','outfit'):build()
else:
    objects=audit()
    if action=='export':
        if job['outfit_only']:
            if not bpy.context.scene.get('DreamDraft'):raise ValueError('expected a Dream fitting draft')
            bpy.ops.object.select_all(action='DESELECT')
            for ob in objects:
                if any(c.name in {'Dream.Outfit','Dream.Details','Dream.Footwear'} for c in ob.users_collection):ob.select_set(True)
            if not bpy.context.selected_objects:raise ValueError('no garments selected')
        if job['format']=='fbx':
            status=bpy.ops.export_scene.fbx(filepath=str(out/'character.fbx'),use_visible=True,use_selection=job['outfit_only'],add_leaf_bones=False,bake_anim=False,path_mode='AUTO',object_types={'ARMATURE','MESH'})
        else:
            status=bpy.ops.export_scene.gltf(filepath=str(out/'character.glb'),use_visible=True,use_selection=job['outfit_only'],export_animations=False)
        if 'FINISHED' not in status:raise RuntimeError('export failed')
    if job['views']!='none':
        if job['outfit_only']:
            for ob in objects:
                if not ob.select_get():ob.hide_render=True
            objects=[o for o in objects if o.select_get()]
        render(objects)
