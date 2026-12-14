"""Inspect armature use and changes of evaluated vertex positions at explicit frames."""
import bpy,sys,json,argparse,numpy as np
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--frames',type=int,nargs='+',required=True)
p.add_argument('--limit',type=int,default=4)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
if not bpy.app.background or a.output.exists() or a.limit<1:raise ValueError('use background mode with new output and positive limit')
s=bpy.context.scene
objects=[o for o in bpy.context.visible_objects if o.type=='MESH']
report={}
for o in objects:
    arm=o.find_armature()
    record={'armature':arm.name if arm else None,'frames':{}}
    report[o.name]=record
    if not arm:continue
    bones={b.name for b in arm.data.bones if b.use_deform}
    groups={g.index for g in o.vertex_groups if g.name in bones}
    weights=[[g.weight for g in v.groups if g.group in groups and g.weight>1e-6] for v in o.data.vertices]
    record.update(unassigned=sum(not x for x in weights),over_limit=sum(len(x)>a.limit for x in weights),
                  non_unit=sum(abs(sum(x)-1)>.001 for x in weights if x))
def sample(obj,graph):
    ev=obj.evaluated_get(graph)
    coords=np.empty(3*len(ev.data.vertices),np.float32)
    ev.data.vertices.foreach_get('co',coords)
    mat=np.array(ev.matrix_world)
    return coords.reshape((-1,3))@mat[:3,:3].T+mat[:3,3]
ref={}
old=s.frame_current
try:
    for f in a.frames:
        s.frame_set(f)
        graph=bpy.context.evaluated_depsgraph_get()
        for o in objects:
            x=sample(o,graph)
            first=ref.setdefault(o.name,x)
            delta=float(np.linalg.norm(x-first,axis=1).max()) if x.shape==first.shape and len(x) else None
            report[o.name]['frames'][str(f)]={'vertices':len(x),'max_world_displacement':delta}
finally:s.frame_set(old)
with a.output.open('x',encoding='utf-8') as file:
    json.dump(report,file,indent=2,ensure_ascii=False,allow_nan=False)
print('Reported',len(report),'meshes. Inspect rigid parenting, topology changes and zero-motion samples separately.')
