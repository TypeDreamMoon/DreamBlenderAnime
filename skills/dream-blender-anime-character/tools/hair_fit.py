"""Automatically fit editable HairMesh rails to H5 flow regions constrained by H1."""
import argparse
import json
import math
from pathlib import Path
import sys

from inputs import digest,unique_keys

DEFAULTS=dict(pitch_mm=1.8,capture_mm=4.,max_shift_mm=2.5,pull=.8,fair=.4,error_mm=.65,
              max_rails=12,max_rows=36,min_length_mm=2.5,overlap_mm=.45)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_keys)


def validate(opts):
    for k,v in opts.items():
        if k not in DEFAULTS or type(v) not in (int,float) or not math.isfinite(v):
            raise ValueError(f'unsupported setting {k}')
        if k in ('pull','fair'):
            if not 0<=v<=1:
                raise ValueError(f'{k} must be 0..1')
        elif k in ('max_rails','max_rows'):
            if type(v)!=int or not 3<=v<=256:
                raise ValueError(f'check {k} control budget')
        elif v<0 or (v==0 and k!='overlap_mm'):
            raise ValueError(f'invalid {k}')


def vec(v):
    a=np.asarray(v,dtype=float)
    if a.shape!=(3,) or not np.isfinite(a).all():
        raise ValueError('expected a finite 3-vector')
    return a


def spec_for(grids,report,step,offset):
    points={};panels=[]
    for name,grid in grids.items():
        info=report['panels'][name]
        rows=[]
        for r,line in enumerate(grid+offset):
            row=[]
            for c,pt in enumerate(line):
                key=f'{name}.{r}.{c}'
                points[key]=pt.tolist()
                row.append(key)
            rows.append(row)
        panels.append(dict(name=name,group=info['group'],rows=rows,flip=info['flip']))
    return dict(points_mm=points,panels=panels,step_mm=step)


def run(args):
    from hair_strips import Reference,fit,load,norm
    opts={k:getattr(args,k) for k in DEFAULTS}
    validate(opts)
    offset=vec(args.offset_mm)
    if not 0<args.step_mm<math.inf:
        raise ValueError('step_mm must be positive')
    hashes=dict(cage=digest(args.cage),high=digest(args.high))
    xyz,t,faces,flow,part=load(args.cage,True)
    hi,tri=load(args.high)
    full=set(map(int,np.unique(flow)))
    wanted=full if not args.only else set(args.only)
    overrides=read(args.hints) if args.hints else {}
    if not wanted<=full or not isinstance(overrides,dict) or not set(overrides)<=set(map(str,full)):
        raise ValueError('unknown flow in --only or --hints')
    origin=vec(args.origin_mm) if args.origin_mm else (xyz.min(0)+xyz.max(0))/2
    high=Reference(hi,tri)
    d=high.tree.query(xyz)[0]
    if np.median(d)>max(2*opts['capture_mm'],.06*norm(np.ptp(xyz,axis=0))):
        raise ValueError('H1 and H5 appear misregistered. Check units, pivot and rotation')
    report=dict(schema='dream-hair-fit/1',sources=hashes,options=opts,hints=overrides,
                origin_mm=origin.tolist(),offset_mm=offset.tolist(),step_mm=args.step_mm,
                flows={},panels={},frozen=[],unresolved=[])
    grids={};mapping={}
    if args.freeze:
        old=read(args.freeze/'fit.json')
        if old['sources']!=hashes or old['offset_mm']!=offset.tolist() or old['step_mm']!=args.step_mm:
            raise ValueError('frozen source, frame or native step changed')
        if digest(args.freeze/'panels.npz')!=old['grid_sha256']:
            raise ValueError('frozen controls changed')
        keep=old['flows'].keys() if args.keep is None else map(str,args.keep)
        with np.load(args.freeze/'panels.npz',allow_pickle=False) as saved:
            for key in keep:
                if key not in old['flows'] or int(key) not in wanted or key in overrides:
                    raise ValueError(f'check frozen flow or conflicting hint: {key}')
                info=old['flows'][key]
                if not info['names']:
                    raise ValueError('cannot freeze an empty flow')
                report['flows'][key]=info
                report['frozen'].append(key)
                mapping[key]=info['names']
                for name in info['names']:
                    grids[name]=saved[name]
                    report['panels'][name]=old['panels'][name]
    for key in sorted(wanted):
        tag=str(key)
        if tag in mapping:
            continue
        hint=overrides.get(tag,{})
        if not isinstance(hint,dict) or set(hint)-{'root','tip','axis','group','options'}:
            raise ValueError(f'invalid flow hint: {tag}')
        for k in ('root','tip','axis'):
            if k in hint:
                vec(hint[k])
        group=hint.get('group','Flow '+tag)
        if not isinstance(group,str) or not group.strip():
            raise ValueError('name the group')
        options={**opts,**hint.get('options',{})}
        validate(options)
        sel=np.flatnonzero(flow==key)
        ids,local=np.unique(t[sel],return_inverse=True)
        items,discarded=fit(xyz[ids],local.reshape(-1,3),origin,hint,high,options)
        names=[]
        for index,(grid,info,traced) in enumerate(items):
            name=f'Flow{key:03d}_{index:02d}'
            if not np.isfinite(grid).all() or any(norm(np.diff(grid,axis=ax)).min()<1.e-7 for ax in (0,1)):
                raise ValueError(f'{name}: degenerate grid. Adjust axis or sample pitch')
            info.update(flow=key,group=group,shape=list(grid.shape[:2]),
                        source_faces=np.unique(faces[sel[traced]]).tolist(),
                        parts=np.unique(part[sel[traced]]).tolist())
            grids[name]=grid
            report['panels'][name]=info
            names.append(name)
        if not names:
            report['unresolved'].append(tag)
        else:
            mapping[tag]=names
        report['flows'][tag]=dict(names=names,short_runs=discarded,
            faces=len(np.unique(faces[sel])),parts=np.unique(part[sel]).tolist())
    if not grids:
        raise ValueError('no valid strips. Check scale, flow direction and minimum length')
    if hashes!=dict(cage=digest(args.cage),high=digest(args.high)):
        raise RuntimeError('inputs changed during fitting')
    spec=spec_for(grids,report,args.step_mm,offset)
    out=args.out
    out.mkdir(parents=True)
    np.savez(out/'panels.npz',**grids)
    report['grid_sha256']=digest(out/'panels.npz')
    def write(name,obj):
        with (out/name).open('x',encoding='utf8') as f:
            json.dump(obj,f,ensure_ascii=False,allow_nan=False)
    write('spec.json',spec)
    write('panels-map.json',mapping)
    if args.addon:
        from build_panels import build
        dest=out/'Hair.hairmesh'
        build(spec,dest,args.addon.resolve())
        report['native_sha256']=digest(dest)
    write('fit.json',report)
    print(len(mapping),'of',len(wanted),'flows,',len(grids),'panels,',len(spec['points_mm']),
          'anchors. Review split ends, seam coverage, occlusion and source distances.')
    if report['unresolved']:
        print('unresolved:',report['unresolved'])
        raise SystemExit(3)


def main(args):
    p=argparse.ArgumentParser(prog='dream.py hair-fit',description=__doc__)
    p.add_argument('--cage',type=Path,required=True,help='H5 xyz, idx, degree, flow, part arrays in mm')
    p.add_argument('--high',type=Path,required=True,help='registered H1 xyz and tri arrays in mm')
    p.add_argument('--out',type=Path,required=True,help='new output folder')
    p.add_argument('--addon',type=Path,help='trusted installed HairMesh package to write native curves too')
    p.add_argument('--origin-mm',nargs=3,type=float,help='head centre for inside seam orientation')
    p.add_argument('--offset-mm',nargs=3,type=float,default=(0,0,0),help='add to world coordinates only in spec/native')
    p.add_argument('--step-mm',type=float,default=4.)
    p.add_argument('--only',nargs='+',type=int,help='fit these flow IDs only')
    p.add_argument('--hints',type=Path,help='per-flow axis, root, tip, group or local settings')
    p.add_argument('--freeze',type=Path,help='reuse control grids of a previous trial')
    p.add_argument('--keep',nargs='+',type=int,help='freeze only these flow IDs')
    for key,v in DEFAULTS.items():
        p.add_argument('--'+key.replace('_','-'),type=type(v),default=v,help=f'default {v}')
    a=p.parse_args(args)
    if a.out.exists() or a.out.is_symlink() or (a.keep and not a.freeze):
        p.error('choose a new directory and use --keep only with --freeze')
    global np
    try:
        import numpy as np
        run(a)
    except (OSError,TypeError,ValueError,KeyError,RuntimeError,IndexError,ImportError) as exc:
        p.error(str(exc))
