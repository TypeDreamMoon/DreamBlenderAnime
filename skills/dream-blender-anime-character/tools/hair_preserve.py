"""Measure depth and surface distances across repair, card fitting and conversion."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

from inputs import digest,relative_file,unique_keys

VIEWS={'front':0,'left':90,'back':180,'right':-90,'rear_left':135,'rear_right':-135}
PAIRS=(('H1','H2'),('H1','H3'),('H2','H3'),('H1','before'),('before','H3'))
LIMITS={'tolerance_mm','max_over_pct','max_silhouette_pct','surface_p95_mm'}


def read(file):
    return json.loads(file.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_keys)


def config(profile):
    p=read(profile)
    names=set(p['models'])
    fit_names={'H5','H6','H7','H8','H9'}
    if names&fit_names:
        if 'H1' not in names or names-{'H1','before'}-fit_names:
            raise ValueError('compare H1 with H5 through H9, optionally before')
    elif names not in ({'H1','H2'},{'H1','H2','H3'},{'H1','H2','H3','before'}):
        raise ValueError('specify H1 and H2, optionally H3 and its previous version before')
    limits=p['limits']
    if (set(limits)!=LIMITS or any(type(x) not in (int,float) or not 0<x<math.inf
                                  for x in limits.values())
            or max(limits['max_over_pct'],limits['max_silhouette_pct'])>=100):
        raise ValueError('specify positive mm and percentage budgets below 100 percent')
    for key,default,low,high in [('resolution',320,64,1024),('samples',20000,1000,200000)]:
        value=p.setdefault(key,default)
        if type(value)!=int or not low<=value<=high:
            raise ValueError(f'{key} must be in {low}..{high}')
    if ('center_mm' in p)!=('span_mm' in p):
        raise ValueError('set both center_mm and span_mm, or neither')
    for name,model in p['models'].items():
        if set(model)-{'path','mm_per_unit','offset_mm','rotation'} or not 0<model['mm_per_unit']<math.inf:
            raise ValueError(f'{name}: check units and supported model options')
    seen=set()
    for r in p['regions']:
        name=r['name']
        x,y,u,v=r['box']
        if (r['view'] not in VIEWS or not isinstance(name,str) or not name.strip()
                or name in seen or not (0<=x<u<=1 and 0<=y<v<=1)
                or min(u-x,v-y)*p['resolution']<8):
            raise ValueError('name a unique region and give its normalized left,top,right,bottom box')
        seen.add(name)
    if not seen:
        raise ValueError('preselect at least one local region to protect')
    return p


def pairs(p):
    names=p['models']
    stages=[k for k in ('H5','H6','H7','H8','H9') if k in names]
    if stages:
        result=[('H1',k) for k in stages]+list(zip(stages,stages[1:]))
        if 'before' in names:
            result.extend([('H1','before'),('before',stages[-1])])
        return result
    return [(a,b) for a,b in PAIRS if {a,b}<=p['models'].keys()]


def stats(values):
    if not values.size or not np.isfinite(values).all():
        raise ValueError('empty or invalid measurement')
    return dict(p50_mm=float(np.median(values)),p95_mm=float(np.percentile(values,95)),
                max_mm=float(values.max()))


def measure(ref,cand,box,step,tol):
    x,y,r,b=box
    a,c=ref[y:b,x:r],cand[y:b,x:r]
    aa,cc=np.isfinite(a),np.isfinite(c)
    valid=aa&cc
    count=int(valid.sum())
    if count<16:
        raise ValueError(f'insufficient overlapping hair in {box}, verify registration and region')
    diff=c-a
    values=diff[valid]
    # First visible surface, so layer swaps count but are not point displacements.
    loss,gain=np.maximum(-values,0),np.maximum(values,0)
    miss,extra=int((aa&~cc).sum()),int((cc&~aa).sum())
    worst=np.unravel_index(np.nanargmax(abs(diff)),a.shape)
    jumps=[]
    for axis in (0,1):
        j=np.abs(np.diff(c,axis=axis))-np.abs(np.diff(a,axis=axis))
        jumps.extend(np.maximum(0,j[np.isfinite(j)]))
    return dict(box_px=box,shared=count,missing=miss,extra=extra,
                silhouette_pct=100*(miss+extra)/int((aa|cc).sum()),
                lost_pct=float(100*np.mean(loss>tol)),bulge_pct=float(100*np.mean(gain>tol)),
                lost_mm3=float(loss.sum(dtype=float)*step**2),bulge_mm3=float(gain.sum(dtype=float)*step**2),
                worst_xy=[x+int(worst[1]),y+int(worst[0])],worst_signed_mm=float(diff[worst]),
                jump_growth_mm=float(max(jumps,default=0)),**stats(abs(values)))


def hotspot(a,b,tol):
    """Scan overlapping squares to flag off-ROI losses without letting single pixels dominate."""
    n=len(a)
    side=max(8,n//8)
    valid=np.isfinite(a)&np.isfinite(b)
    def squares(mask):
        s=np.pad(mask,((1,0),(1,0))).cumsum(0).cumsum(1)
        return s[side:,side:]+s[:-side,:-side]-s[side:,:-side]-s[:-side,side:]
    counts=squares(valid&(abs(a-b)>tol))
    y,x=np.unravel_index(counts.argmax(),counts.shape)
    return dict(box_px=[int(x),int(y),int(x)+side,int(y)+side],over_pixels=int(counts[y,x]))


def heatmap(a,b,tol,output):
    from PIL import Image
    aa,bb=np.isfinite(a),np.isfinite(b)
    arr=np.empty((*a.shape,3),dtype='uint8')
    arr[:]=[241,244,248]
    arr[aa&~bb]=[112,64,175]
    arr[bb&~aa]=[22,154,120]
    valid=aa&bb
    delta=b[valid]-a[valid]
    t=np.minimum(1,np.abs(delta)/(2*tol))[:,None]**.7
    arr[valid]=(1-t)*[216,221,228]+t*np.where(delta[:,None]<0,[205,45,36],[8,93,189])
    Image.fromarray(arr).save(output)


def continuity(a,b,scalp,tolerance):
    """Image-space diagnostics. A visible depth jump need not be a broken seam."""
    ref=np.isfinite(a)
    # Exclude locations within four pixels of an empty reference pixel.
    near=np.pad(~ref,3,constant_values=True)
    y,x=np.mgrid[-3:4,-3:4]
    interior=ref.copy()
    for i,j in zip(*np.where(x*x+y*y<16)):
        interior&=~near[i:i+len(a),j:j+a.shape[1]]
    candidate=np.abs(np.diff(b,axis=0))
    expected=np.nan_to_num(np.abs(np.diff(a,axis=0)),nan=np.inf)
    window=np.lib.stride_tricks.sliding_window_view(np.pad(expected,2,mode='edge'),(5,5))
    risk=interior[1:]&interior[:-1]&(candidate>=tolerance)&(window.max(axis=(2,3))<tolerance)
    streak=risk[:,:-2]&risk[:,1:-1]&risk[:,2:]
    mask=np.zeros_like(risk)
    for i in range(3):
        mask[:,i:i+streak.shape[1]]|=streak
    result=dict(crosswise_px=int(mask.sum()))
    if scalp is not None:
        exposed=ref&np.isfinite(scalp)&(a>scalp+1.)
        lost=exposed&(~np.isfinite(b)|(b<scalp))
        result.update(exposed_px=int(lost.sum()),covered_px=int(exposed.sum()),
                      exposure_pct=100*float(lost.sum())/exposed.sum() if exposed.any() else None)
    return result


def analyze(profile,job,meta,arrays,out):
    n=profile['resolution']
    tol=profile['limits']['tolerance_mm']
    step=meta['span_mm']/n
    report=dict(schema='dream-hair-preserve/1',profile_sha256=job['profile_sha256'],
                models=job['hashes'],limits=profile['limits'],resolution=n,mm_per_pixel=step,
                samples=profile['samples'],comparisons={},**meta)
    if job.get('scalp_hash'):
        report['scalp_sha256']=job['scalp_hash']
    for a,b in pairs(profile):
        key=a+'-'+b
        row=report['comparisons'][key]=dict(views={},regions={},surface={})
        for x,y in ((a,b),(b,a)):
            d=x+'_to_'+y
            row['surface'][d]=stats(arrays[d])
        for view in VIEWS:
            left,right=arrays[a+'_'+view],arrays[b+'_'+view]
            values=row['views'][view]=measure(left,right,[0,0,n,n],step,tol)
            values['hotspot']=hotspot(left,right,tol)
            scalp=arrays['scalp_'+view] if job.get('scalp_hash') else None
            values.update(continuity(left,right,scalp,tol))
            path=out/(key+'-'+view+'.png')
            heatmap(left,right,tol,path)
            values.update(map=path.name,sha256=digest(path))
            for r in profile['regions']:
                if r['view']==view:
                    box=[round(n*t) for t in r['box']]
                    row['regions'][r['name']]=dict(view=view,**measure(left,right,box,step,tol))
    report['failures']=failures(profile,report)
    return report


def failures(profile,report):
    """Recompute limits from stored measurements; a previous defect may be repaired."""
    limits=profile['limits']
    target=max(k for k in profile['models'] if k!='before')
    bad=[]
    for a,b in pairs(profile):
        key=a+'-'+b
        row=report['comparisons'][key]
        if (set(row['views'])!=set(VIEWS)
                or set(row['regions'])!={r['name'] for r in profile['regions']}):
            raise ValueError('incomplete views or protected regions')
        for region in profile['regions']:
            value=row['regions'][region['name']]
            if (value['view']!=region['view'] or
                    value['box_px']!=[round(t*profile['resolution']) for t in region['box']]):
                raise ValueError('protected region does not match its source box')
        for x,y in ((a,b),(b,a)):
            d=x+'_to_'+y
            p95=row['surface'][d]['p95_mm']
            if not 0<=p95<math.inf:
                raise ValueError('invalid surface distance')
            if a=='H1' and b==target and p95>limits['surface_p95_mm']:
                bad.append(d+' surface P95')
        for group in ('views','regions'):
            for name,m in row[group].items():
                over=m['lost_pct']+m['bulge_pct']
                if (not 0<=over<=100.000001 or not 0<=m['silhouette_pct']<=100
                        or min(m['lost_pct'],m['bulge_pct'])<0
                        or not 0<=m['p95_mm']<math.inf or m['shared']<16):
                    raise ValueError('invalid depth metrics')
                if a=='H1' and b==target:
                    if over>limits['max_over_pct']:
                        bad.append(key+' '+name+' depth')
                    if m['silhouette_pct']>limits['max_silhouette_pct']:
                        bad.append(key+' '+name+' silhouette')
    return bad


def verify(root,item,files,read_record):
    """Offline gate, also used before H4. Needs only the standard library."""
    cfg=relative_file(root,item['保形配置'])
    path=relative_file(root,item['保形报告'])
    p=config(cfg)
    r=read_record(path)
    if (r.get('schema')!='dream-hair-preserve/1' or r['profile_sha256']!=digest(cfg)
            or set(r['models'])!=set(p['models']) or 'H3' not in p['models']
            or r['limits']!=p['limits'] or r['resolution']!=p['resolution'] or r['samples']!=p['samples']):
        raise ValueError('保形报告或配置版本不符，重新执行 hair-preserve')
    if set(r['comparisons'])!={a+'-'+b for a,b in pairs(p)}:
        raise ValueError('保形对照版本不完整')
    for tag,sha in r['models'].items():
        if digest(relative_file(root,p['models'][tag]['path']))!=sha:
            raise ValueError(f'{tag} 保形输入已变化')
        if tag!='before' and files[tag]!=sha:
            raise ValueError(f'{tag} 模型与保形报告不一致')
    bad=failures(p,r)
    if bad or r['failures']:
        raise ValueError('保形超限，先做 H3.1 局部返修再考虑拆件。'+'、'.join(bad))
    for a,b in pairs(p):
        for name,val in r['comparisons'][a+'-'+b]['views'].items():
            if (val['map']!=f'{a}-{b}-{name}.png'
                    or digest(relative_file(path.parent,val['map']))!=val['sha256']):
                raise ValueError('保形热力图已变化')
    if digest(relative_file(path.parent,'index.html'))!=r['viewer_sha256']:
        raise ValueError('保形复查页已变化')
    files['保形报告']=digest(path)


def main(args,binary):
    p=argparse.ArgumentParser(prog='dream.py hair-preserve',description=__doc__)
    p.add_argument('--profile',required=True,type=Path)
    p.add_argument('--root',type=Path,help='model root, defaults to the profile directory')
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--scalp',type=Path,help='optional registered local-mm head NPZ (xyz and tri), only for visibility diagnostics')
    p.add_argument('--blender')
    a=p.parse_args(args)
    global np
    try:
        import numpy as np
        from PIL import Image
        from hair_depth_page import page
    except ImportError as exc:
        p.error(f'{exc}. Check the environment for NumPy and Pillow before installing anything.')
    try:
        root=(a.root or a.profile.parent).resolve(strict=True)
        if a.out.exists() or a.out.is_symlink():
            raise ValueError('choose a new output directory')
        signature=digest(a.profile)
        spec=config(a.profile)
        paths={k:relative_file(root,v['path']) for k,v in spec['models'].items()}
        hashes={k:digest(v) for k,v in paths.items()}
        job=dict(profile=spec,profile_sha256=signature,views=VIEWS,pairs=pairs(spec),hashes=hashes)
        if a.scalp:
            if a.scalp.suffix.lower()!='.npz':
                raise ValueError('supply a registered .npz with head coordinates in millimetres')
            job.update(scalp=str(a.scalp.resolve(strict=True)),scalp_hash=digest(a.scalp))
        exe=binary(a.blender)
        a.out.mkdir(parents=True)
        with tempfile.TemporaryDirectory(dir=a.out) as tmp:
            folder=Path(tmp)
            (folder/'job.json').write_text(json.dumps(job,allow_nan=False),encoding='utf8')
            subprocess.run([exe,'-b','--factory-startup','--disable-autoexec','--threads','4',
                            '--python-exit-code','9','-P',str(Path(__file__).with_name('hair_rays.py').resolve()),
                            '--',str(root),str(folder.resolve())],check=True)
            if digest(a.profile)!=signature or any(digest(v)!=hashes[k] for k,v in paths.items()):
                raise ValueError('model or profile changed during measurement')
            if a.scalp and digest(a.scalp)!=job['scalp_hash']:
                raise ValueError('scalp changed during measurement')
            with np.load(folder/'depths.npz',allow_pickle=False) as arrays:
                report=analyze(spec,job,read(folder/'meta.json'),arrays,a.out)
                page(report,arrays,a.out)
            report['viewer_sha256']=digest(a.out/'index.html')
            with (a.out/'preserve.json').open('x',encoding='utf8') as f:
                json.dump(report,f,indent=2,ensure_ascii=False,allow_nan=False)
        for key,row in report['comparisons'].items():
            surface=' | '.join(f"{side} {v['p95_mm']:.3f} mm" for side,v in row['surface'].items())
            print(f'{key} surface P95 | {surface}')
            for name,r in row['regions'].items():
                print(f"{key} {name} P95 {r['p95_mm']:.2f} mm | inward {r['lost_pct']:.2f}% | outward {r['bulge_pct']:.2f}%")
        print(a.out/'index.html')
        if report['failures']:
            print('REWORK · '+', '.join(report['failures']))
            raise SystemExit(3)
        target=max(k for k in spec['models'] if k!='before')
        print(f'H1-{target} within configured limits. Check the other pairs, layers and reference art separately.')
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError,subprocess.CalledProcessError) as e:
        p.error(str(e))
