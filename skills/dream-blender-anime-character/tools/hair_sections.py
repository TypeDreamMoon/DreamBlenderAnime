"""Slice real face-labelled hair meshes in Blender. No network or model edits."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import subprocess
import sys


def main(args, binary):
    p = argparse.ArgumentParser(prog='dream.py hair-sections',description=__doc__)
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--mesh',required=True)
    p.add_argument('--flow',default='Hair.Flow')
    p.add_argument('--part',default='Tripo.PartID')
    p.add_argument('--axis',choices=('auto','X','Y','Z'),default='auto')
    p.add_argument('--cuts',type=int,default=9)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--blender')
    a = p.parse_args(args)
    if not a.input.is_file() or a.input.suffix.lower()!='.blend' or a.out.exists() or a.out.is_symlink():
        p.error('use a saved .blend and a fresh output directory')
    if not 3<=a.cuts<=100 or a.flow==a.part:
        p.error('use 3..100 cuts and separate face attributes')
    from inputs import digest
    src=a.input.resolve()
    opts=dict(source=digest(src),mesh=a.mesh,flow=a.flow,part=a.part,axis=a.axis,cuts=a.cuts)
    subprocess.run([binary(a.blender),'-b','--factory-startup','--disable-autoexec',str(src),
                    '--threads','4','--python-exit-code','9','-P',str(Path(__file__).resolve()),
                    '--',str(src),str(a.out.resolve()),json.dumps(opts)],check=True)
    if not (a.out/'sections.json').is_file():
        raise RuntimeError('missing section report')


def cut(points, axis, level):
    """Use a half-open edge rule at vertices. Never stitch gaps across different layers."""
    hits=[]
    for a,b in zip(points,points[1:]+points[:1]):
        if (a[axis]<=level) != (b[axis]<=level):
            t=(level-a[axis])/(b[axis]-a[axis])
            hits.append([x+(y-x)*t for x,y in zip(a,b)])
    if len(hits)==2 and math.dist(*hits)>1e-8:
        return hits


def sample(xyz, triangles, options):
    # Each triangle retains its source polygon and cloud part. Count edge-connected
    # components independently of coincident coordinates or group names.
    groups=defaultdict(list)
    for ids,face,part,flow in triangles:
        if min(part,flow)<0:
            raise ValueError(f'unassigned source or flow at face {face}')
        groups[flow].append((ids,face,part))
    if not groups:
        raise ValueError('no triangulated faces')
    result={}
    for flow,group in sorted(groups.items()):
        parent=list(range(len(group)))
        def find(i):
            while parent[i]!=i:
                parent[i]=parent[parent[i]]
                i=parent[i]
            return i
        edges={}
        for i,(ids,_,_) in enumerate(group):
            for u,v in zip(ids,ids[1:]+ids[:1]):
                other=edges.setdefault((min(u,v),max(u,v)),i)
                parent[find(other)]=find(i)
        components=len({find(i) for i in range(len(group))})
        points=[xyz[i] for i in {k for ids,_,_ in group for k in ids}]
        spans=[(min(v),max(v)) for v in zip(*points)]
        axis=(max(range(3),key=lambda k:spans[k][1]-spans[k][0])
              if options['axis']=='auto' else 'XYZ'.index(options['axis']))
        lo,hi=spans[axis]
        if hi-lo<=1e-8:
            raise ValueError(f'flow {flow}: choose a non-flat axis')
        rows=[]
        for j in range(1,options['cuts']+1):
            level=lo+(hi-lo)*j/(options['cuts']+1)
            segments=[]
            for ids,face,part in group:
                pair=cut([xyz[i] for i in ids],axis,level)
                if pair:
                    segments.append([face,part,*pair])
            rows.append(dict(level_mm=level,segments=segments))
        result[str(flow)]=dict(axis='XYZ'[axis],components=components,
                               parts=sorted({p for _,_,p in group}),rows=rows)
    return result


def worker(source, out, options):
    import bpy
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from inputs import digest
    if Path(bpy.data.filepath).resolve()!=source or bpy.data.version[:2]>bpy.app.version[:2]:
        raise ValueError('wrong model or incompatible Blender')
    obj=bpy.context.scene.objects[options['mesh']]
    if obj.type!='MESH' or obj.mode!='OBJECT':
        raise ValueError('select the continuous mesh in object mode')
    mesh=obj.data
    def labels(key):
        a=mesh.attributes[options[key]]
        if a.domain!='FACE' or a.data_type!='INT':
            raise ValueError('use integer face labels on the control mesh')
        return [p.value for p in a.data]
    parts,flows=labels('part'),labels('flow')
    scale=1000*bpy.context.scene.unit_settings.scale_length
    xyz=[tuple((obj.matrix_world@v.co)*scale) for v in mesh.vertices]
    mesh.calc_loop_triangles()
    triangles=((tuple(t.vertices),i,parts[i],flows[i]) for t in mesh.loop_triangles for i in [t.polygon_index])
    sections=sample(xyz,triangles,options)
    if digest(source)!=options['source']:
        raise RuntimeError('input changed')
    report=dict(schema='dream-hair-sections/1',model_sha256=options.pop('source'),
                options=options,mm_per_unit=scale,flows=sections)
    out.mkdir(parents=True)
    with (out/'sections.json').open('x',encoding='utf8') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False)
    print(len(set(parts)),'parts,',len(sections),'flows, disconnected:',
          [k for k,v in sections.items() if v['components']!=1])


if __name__=='__main__':
    model,folder,config=sys.argv[sys.argv.index('--')+1:]
    worker(Path(model),Path(folder),json.loads(config))
