"""Automatically fit editable HairMesh rails to H5 flow regions constrained by H1."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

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


def inputs(args,offset,binary):
    from hair_strips import load
    job={}
    src={'cage':args.cage.resolve(strict=True),'high':args.high.resolve(strict=True)}
    if src['cage'].suffix.lower()=='.blend':
        if not args.mesh or args.flow==args.part:
            raise ValueError('use --mesh and distinct --flow and --part integer attributes')
        job.update(mesh=args.mesh,flow=args.flow,part=args.part,offset_mm=offset.tolist())
        job['cage']=str(src['cage'])
    elif src['cage'].suffix.lower()!='.npz':
        raise ValueError('supply H5 as a .blend or .npz')
    if src['high'].suffix.lower()!='.npz':
        if not args.registration:
            raise ValueError('use --registration with H1 world-to-mm settings from the preserve profile')
        item=read(args.registration)['models']['H1']
        job['transform']={k:item[k] for k in ('mm_per_unit','rotation','offset_mm') if k in item}
        job['high']=str(src['high'])
    elif args.registration:
        raise ValueError('NPZ uses registered millimetres. Do not transform it twice')
    with tempfile.TemporaryDirectory(dir=args.out.parent) as d:
        folder=Path(d)
        if job:
            (folder/'job.json').write_text(json.dumps(job,allow_nan=False),encoding='utf8')
            if args.blender or 'cage' not in job:
                exe=binary(args.blender)
            else:
                from prepare import candidates
                import os
                import re
                def version(path):
                    nums=re.findall(r'\d+',path.parent.name)
                    return tuple(map(int,nums))
                found=[f for f in candidates(None) if f.is_file()]
                exe=binary(os.environ.get('BLENDER_BIN') or (str(max(found,key=version)) if found else None))
            subprocess.run([exe,'-b','--factory-startup','--disable-autoexec',
                            '--threads','4','--python-exit-code','9','-P',
                            str(Path(__file__).with_name('hair_fit_reader.py').resolve()),'--',str(folder)],check=True)
            for k in src:
                if k in job:
                    src[k]=folder/(k+'.npz')
        frame={k:v for k,v in job.items() if k not in ('cage','high')}
        return load(src['cage'],True),load(src['high']),frame


def export_mesh(path,samples,offset):
    """Keep the actual re-evaluated surface, with neutral OBJ axes for Blender reimport."""
    triangles=0
    index=1
    with path.open('x',encoding='utf8',newline='\n') as out:
        out.write('# HairMesh static curves, local millimetres, OBJ +Y up\n')
        for name,band in samples.items():
            xyz=np.asarray(band,dtype=float)[:,[0,2,1]]*[1,-1,1]-offset
            if len(xyz)<4 or len(xyz)%2 or not np.isfinite(xyz).all():
                raise ValueError('expected two finite vertices per wall row')
            out.write(f'g {name}\n')
            for x,y,z in xyz:
                out.write(f'v {x:.8f} {z:.8f} {-y:.8f}\n')
            for j in range(index,index+len(xyz)-2,2):
                out.write(f'f {j} {j+1} {j+3} {j+2}\n')
                triangles+=2
            index+=len(xyz)
    return triangles


def audit_walls(samples):
    """Both diagonals can be invalid even when the control rails look smooth."""
    import numpy as np
    result={}
    def bad(a,b,c,d):
        n=np.cross(b-a,c-a)
        m=np.cross(c-a,d-a)
        return np.einsum('ij,ij->i',n,m)<=0
    for name,band in samples.items():
        q=np.asarray(band,float).reshape(-1,2,3)
        a,b,c,d=q[:-1,0],q[:-1,1],q[1:,1],q[1:,0]
        first,second=bad(a,b,c,d),bad(b,c,d,a)
        wall=dict(cells=len(a),both=np.flatnonzero(first&second).tolist(),
                  either=np.flatnonzero(first|second).tolist())
        result[name]=wall
    return dict(cells=sum(w['cells'] for w in result.values()),
                both=sum(len(w['both']) for w in result.values()),
                either=sum(len(w['either']) for w in result.values()),
                flagged={k:v for k,v in result.items() if v['either']})


def run(args,binary):
    from hair_strips import Reference,fit,norm,load
    if args.mode in ('ribbons','guided'):
        from hair_ribbons import fit,join_sections,repair,neighbours
    opts={k:getattr(args,k) for k in DEFAULTS}
    validate(opts)
    offset=vec(args.offset_mm)
    if not 0<args.step_mm<math.inf:
        raise ValueError('step_mm must be positive')
    hashes=dict(cage=digest(args.cage),high=digest(args.high))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    (xyz,t,faces,flow,part),(hi,tri),frame=inputs(args,offset,binary)
    full=set(map(int,np.unique(flow)))
    wanted=full if not args.only else set(args.only)
    overrides=read(args.hints) if args.hints else {}
    if not wanted<=full or not isinstance(overrides,dict) or not set(overrides)<=set(map(str,full)):
        raise ValueError('unknown flow in --only or --hints')
    origin=vec(args.origin_mm) if args.origin_mm else (xyz.min(0)+xyz.max(0))/2
    high=Reference(hi,tri)
    from hair_strips import closest
    probe=xyz[::max(1,len(xyz)//1024)]
    ids=high.tree.query(probe,k=list(range(1,min(len(tri),12)+1)))[1]
    d=closest(probe,hi[tri[ids]])[1].min(axis=1)
    if np.median(d)>max(2*opts['capture_mm'],.06*norm(np.ptp(xyz,axis=0))):
        raise ValueError('H1 and H5 appear misregistered. Check units, pivot and rotation')
    report=dict(schema='dream-hair-fit/1',sources=hashes,frame=frame,options=opts,hints=overrides,
                mode=args.mode,joins_enabled=not args.no_join and args.mode=='ribbons',
                origin_mm=origin.tolist(),offset_mm=offset.tolist(),step_mm=args.step_mm,
                flows={},panels={},frozen=[],unresolved=[])
    grids={};mapping={}
    if args.guides:
        from hair_guides import design
        sha=digest(args.guides)
        grids,mapping=design(read(args.guides),origin,opts,high,Reference(xyz,t),flow,part,faces,report)
        if digest(args.guides)!=sha:
            raise RuntimeError('guides changed during fitting')
        report['guide_sha256']=sha
    if args.freeze:
        old=read(args.freeze/'fit.json')
        if old.get('mode','classic')!=args.mode:
            raise ValueError('use the same fitting mode as the frozen trial')
        if (old.get('frame',{})!=frame or old['sources']!=hashes
                or old['offset_mm']!=offset.tolist() or old['step_mm']!=args.step_mm):
            raise ValueError('frozen source, frame or native step changed')
        if digest(args.freeze/'panels.npz')!=old['grid_sha256']:
            raise ValueError('frozen controls changed')
        keep=set(old['flows']) if args.keep is None else set(map(str,args.keep))
        for panel in old['panels'].values():
            joined=set(map(str,panel.get('flows',[])))
            if joined&keep and not joined<=keep:
                raise ValueError('freeze all linked regions of a stitched ribbon together')
        keep=sorted(keep,key=int)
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
    trace_ids=() if args.guides else sorted(wanted)
    for key in trace_ids:
        tag=str(key)
        if tag in mapping:
            continue
        hint=overrides.get(tag,{})
        if not isinstance(hint,dict) or set(hint)-{'root','tip','axis','group','options'}:
            raise ValueError(f'invalid flow hint: {tag}')
        for k in ('root','tip','axis'):
            if k in hint:
                vec(hint[k])
        if 'axis' in hint and ('tip' in hint or 'root' in hint):
            raise ValueError('choose a fixed axis or root/tip guidance')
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
    if args.mode in ('ribbons','guided'):
        if report['joins_enabled']:
            join_sections(grids,report,mapping,neighbours(t,flow))
        if args.head:
            from hair_lining import lining
            if wanted!=full:
                raise ValueError('--head is for whole-head fitting, not a flow subset')
            skull_hash=digest(args.head)
            head,_=load(args.head)
            if len(head)<4 or digest(args.head)!=skull_hash:
                raise ValueError('invalid or changed head reference')
            report['head_sha256']=skull_hash
            report['lining_count']=args.lining_count
            report['coverage']=[]
            for i,g in lining(head,hi,origin,args.lining_count):
                if args.guides and i>=args.lining_count:
                    continue  # the artist owns every visible crest
                name=f'Inner{i:03d}'
                if name in grids:
                    raise ValueError('reserved inner layer name: '+name)
                grids[name]=g
                report['coverage'].append(name)
                report['panels'][name]=dict(group='Flow Lining',flip=False,shape=list(g.shape[:2]),
                    role='lining' if i<args.lining_count else 'crown')
            if not report['coverage']:
                raise ValueError('no supported scalp coverage: verify origin, units and H1 sampling')
        if args.addon:
            repair(grids,report,args.step_mm,offset,args.addon.resolve(),args.out.parent)
        if args.head and digest(args.head)!=report['head_sha256']:
            raise RuntimeError('head changed during fitting')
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
        samples={}
        build(spec,dest,args.addon.resolve(),sampled=samples)
        report['native_triangles']=export_mesh(out/'surface.obj',samples,offset)
        report['surface_sha256']=digest(out/'surface.obj')
        report['native_sha256']=digest(dest)
        audit=audit_walls(samples)
        report['wall_stats']={k:audit[k] for k in ('cells','both','either')}
        write('wall-audit.json',audit)
        print(f"Native quads {audit['cells']} | both diagonals suspect {audit['both']} | either {audit['either']}")
    report['status']=('rework' if report['unresolved'] or report.get('wall_stats',{}).get('both')
                      else 'inspect' if args.addon else 'controls-only')
    write('fit.json',report)
    print(len(mapping),'of',len(wanted),'source flows sampled,',len(grids),'panels,',len(spec['points_mm']),
          'anchors. Review split ends, seam coverage, occlusion and source distances.')
    if report['unresolved']:
        print('unresolved:',report['unresolved'])
    if report['status']=='rework':
        print('REWORK: inspect the marked branch rows and both diagonals before continuing.')
        raise SystemExit(3)


def main(args,binary):
    p=argparse.ArgumentParser(prog='dream.py hair-fit',description=__doc__)
    p.add_argument('--cage',type=Path,required=True,help='H5 labelled Blender control mesh or NPZ in mm')
    p.add_argument('--high',type=Path,required=True,help='H1 static export or registered NPZ in mm')
    p.add_argument('--blender')
    p.add_argument('--mesh',help='name of continuous H5 mesh inside .blend')
    p.add_argument('--flow',default='Hair.Flow')
    p.add_argument('--part',default='Tripo.PartID')
    p.add_argument('--registration',type=Path,help='hair-preserve profile for transforming the H1 export')
    p.add_argument('--out',type=Path,required=True,help='new output folder')
    p.add_argument('--addon',type=Path,help='trusted installed HairMesh package to write native curves too')
    p.add_argument('--origin-mm',nargs=3,type=float,help='head centre for inside seam orientation')
    p.add_argument('--offset-mm',nargs=3,type=float,default=(0,0,0),help='add to world coordinates only in spec/native')
    p.add_argument('--step-mm',type=float,default=4.)
    p.add_argument('--mode',choices=['ribbons','classic'],default='ribbons',
                   help='open continuous outer ribbons (default) or previous whole-section tracing')
    p.add_argument('--no-join',action='store_true',help='keep nearby wide ends separate')
    p.add_argument('--head',type=Path,help='registered closed scalp reference NPZ (xyz, tri), in local mm')
    p.add_argument('--lining-count',type=int,default=20,help='angular divisions for fitted inner and crown leaves')
    p.add_argument('--guides',type=Path,help='design full root-to-tip ribbons from measured cross sections (JSON)')
    p.add_argument('--only',nargs='+',type=int,help='fit these flow IDs only')
    p.add_argument('--hints',type=Path,help='per-flow axis, root, tip, group or local settings')
    p.add_argument('--freeze',type=Path,help='reuse control grids of a previous trial')
    p.add_argument('--keep',nargs='+',type=int,help='freeze only these flow IDs')
    for key,v in DEFAULTS.items():
        p.add_argument('--'+key.replace('_','-'),type=type(v),default=v,help=f'default {v}')
    a=p.parse_args(args)
    if a.guides:
        if a.mode!='ribbons' or a.only or a.freeze or a.hints or a.keep:
            p.error('supply the whole guide design separately from automatic tracing, freezing or hints')
        a.mode='guided'
    if a.head and (a.mode not in ('ribbons','guided') or not 6<=a.lining_count<=64):
        p.error('head coverage requires ribbons and 6..64 angular divisions')
    if a.out.exists() or a.out.is_symlink() or (a.keep and not a.freeze):
        p.error('choose a new directory and use --keep only with --freeze')
    global np
    try:
        import numpy as np
        run(a,binary)
    except (OSError,TypeError,ValueError,KeyError,RuntimeError,IndexError,ImportError,subprocess.CalledProcessError) as exc:
        p.error(str(exc))
