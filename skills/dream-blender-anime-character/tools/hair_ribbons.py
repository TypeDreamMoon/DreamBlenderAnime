"""Fit a flow as open, ordered sheets. A longitudinal plane never wraps around a lock."""
from collections import defaultdict
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import linear_sum_assignment
from hair_strips import trace, norm, unit, reduce_rows


def smooth(x,sigma):
    return gaussian_filter1d(x,sigma,axis=0,mode='nearest')


def longitudinal(xyz,hint):
    """Use one monotone station coordinate per lock, including open/closed transitions."""
    if 'axis' in hint:
        v=np.array(hint['axis'],float)
    else:
        a=xyz-xyz.mean(0)
        v=np.linalg.eigh(a.T@a)[1][:,-1]
        if 'root' in hint and 'tip' in hint:
            v=np.array(hint['tip'],float)-hint['root']
        elif 'root' in hint:
            if np.dot(v,xyz.mean(0)-hint['root'])<0:v=-v
        elif 'tip' in hint:
            if np.dot(v,hint['tip']-xyz.mean(0))<0:v=-v
        elif v[2]>0:
            v=-v
    if not hint.keys() & {'axis','root','tip'} and abs(v[2])>.58:
        v=unit(v-.95*np.array([0.,0.,1.]))
    if norm(v)<1.e-8:
        raise ValueError('zero flow direction')
    return unit(v)


def tracks(lines,step):
    """Hungarian matching on shape and proximity. Bridge very short missing intervals."""
    paths=[]
    active=[]
    for level,section in enumerate(lines):
        runs=[]
        for p,ids,_,closed,_ in section:
            size=norm(np.ptp(p,axis=0))
            if size>1.e-4:
                runs.append((level,p,ids,(p.min(0)+p.max(0))*.5,size,closed))
        costs=np.full((len(active),len(runs)),1.e6)
        for j,k in enumerate(active):
            old=paths[k][-1]
            for i,new in enumerate(runs):
                gap=(level-old[0])*step
                width=min(old[4],new[4])
                dist=norm(new[3]-old[3])
                if dist>gap*3.8+.55*width:continue
                adjacent=bool(set(old[2]).intersection(new[2]))
                costs[j,i]=dist+.08*abs(old[4]-new[4])+gap*(.2 if adjacent else 1)
        assigned={i:active[j] for j,i in zip(*linear_sum_assignment(costs)) if costs[j,i]<1.e5}
        active=[k for k in active if level-paths[k][-1][0]<2]
        for i,new in enumerate(runs):
            if i in assigned:
                paths[assigned[i]].append(new)
            else:
                active.append(len(paths))
                paths.append([new])
    return sorted(paths,key=lambda path:-sum(r[4] for r in path))


def strip(track,axis,origin,reference,opts,face_normal):
    """Capture only the exterior profile, not both sides of a folded or tubular section."""
    p=np.concatenate([s[1] for s in track])
    centres=np.array([s[3] for s in track])
    mid=centres.mean(0)
    radial=mid-origin
    radial-=axis*(radial@axis)
    # For tangential slivers viewed edge on, choose the principal transverse direction.
    flat=p-mid
    flat-=(flat@axis)[:,None]*axis
    width=np.linalg.eigh(flat.T@flat)[1][:,-1]
    if norm(radial)>1.e-6:
        tangent=unit(np.cross(axis,radial))
        if tangent@width<0:width=-width
        ratio=norm(flat@tangent)/max(norm(flat@width),1.e-8)
        width=unit((.42*ratio)*tangent+(1-.42*ratio)*width)
    normal=unit(np.cross(width,axis))
    # On a nearly edge-on sheet the radial sign is unstable. Use H5 winding
    # if the area-weighted normals indicate one consistent side.
    facing=unit(radial)
    if abs(normal@facing)<.22 and abs(normal@face_normal)>.65:
        facing=face_normal
    if normal@facing<0:
        width=-width;normal=-normal
    u=np.linspace(-1,1,17)
    profiles=[]
    for _,ps,_,_,_,_ in track:
        x=(ps-mid)@width
        z=(ps-mid)@normal
        half=max((x.max()-x.min())*.5,.025)
        samples=(x.max()+x.min())*.5+.996*half*u
        dx=np.diff(x)
        f=(samples[:,None]-x[:-1])/np.where(abs(dx)<1.e-10,1.e-10,dx)
        elev=np.where((f>=0)&(f<=1),z[:-1]+np.diff(z)*f,-np.inf).max(1)
        elev=np.where(np.isfinite(elev),elev,z[abs(samples[:,None]-x).argmin(axis=1)])
        profiles.append(mid+(ps[0]-mid).dot(axis)*axis+samples[:,None]*width+elev[:,None]*normal)
    raw=np.array(profiles)
    # A bounded displacement along the local outward axis cannot reorder rails.
    q,d=reference.query(raw.reshape(-1,3),np.broadcast_to(normal,(raw.size//3,3)))
    radius=opts['capture_mm']
    support=(d<=radius*2)
    strength=opts['pull']*np.exp(-.5*(d/radius)**2)*support
    move=(((q-raw.reshape(-1,3))@normal)*strength).reshape(raw.shape[:2])
    limit=opts['max_shift_mm']
    target=raw+np.clip(move,-limit,limit)[:,:,None]*normal
    # Preserve the root-to-tip order while suppressing unstable changes of layer.
    sigma=.62+2.4*opts['fair']
    filtered=smooth(target,sigma)
    across=gaussian_filter1d(filtered,1.15,axis=1,mode='nearest')
    filtered+=((across-filtered)@normal)[:,:,None]*normal
    profile=filtered@normal
    half=((filtered[:,-1]-filtered[:,0])@width)*.5
    profile0=profile.mean(1)
    deviation=profile-profile0[:,None]
    height=np.ptp(profile,axis=1)
    deviation*=np.minimum(1,(half*1.25+.20)/np.maximum(height,1.e-5))[:,None]
    # Blend only noisy relief and keep the measured off-centre ridge.
    profile=profile0[:,None]+deviation
    grid=filtered+(profile-filtered@normal)[:,:,None]*normal
    length=(grid[-1].mean(0)-grid[0].mean(0))@axis
    # Grow free edges in the measured cross direction.
    edge=opts['overlap_mm']
    grid+=np.minimum(edge,half*.23)[:,None,None]*u[None,:,None]*width
    # Hide blunt joins by carrying both ends along the measured tangent,
    # narrowing and turning them toward the layer underneath.
    original=grid
    for i in (0,-1):
        j=min(5,len(original)//3)
        if i<0:j=-1-j
        tip=original[i];c=tip.mean(0);delta=c-original[j].mean(0)
        wide=half[i]
        ext=min(length*.31,edge*1.7+wide*.72,norm(delta)*1.18)
        bend=min(ext*.60,wide*.4)
        direction=unit(unit(delta)*.63+(-axis if i==0 else axis)*.37)
        if norm(direction)<.1 or ext<.1:continue
        rows=[c+ext*t*direction-bend*t*t*normal+(tip-c)*(1-.94*t**1.5) for t in (.47,1.)]
        if i==0:grid=np.concatenate([rows[::-1],grid])
        else:grid=np.concatenate([grid,rows])
    # Pull surfaces protruding outside the reference back in without sliding the edges.
    points=grid.reshape(-1,3)
    near,gap=reference.query(points,np.broadcast_to(normal,points.shape))
    retreat=((near-points)@normal).reshape(grid.shape[:2])
    retreat=np.where(gap.reshape(retreat.shape)<radius*2.,np.clip(retreat,-limit,0.),0.)
    grid+=opts['pull']*gaussian_filter1d(smooth(retreat,1.2),1,axis=1)[:,:,None]*normal
    rows,err_l=reduce_rows(grid,opts['error_mm'],opts['max_rows'])
    cols,err_w=reduce_rows(grid.transpose(1,0,2),opts['error_mm'],opts['max_rails'])
    g=grid[rows][:,cols]
    cross=np.cross(np.diff(g,axis=1)[:-1],np.diff(g,axis=0)[:,:-1])
    return g,dict(flip=False,supported_pct=round(float(100*support.mean()),3),
                  max_shift_mm=float(norm(target-raw).max()),along_mm=err_l,across_mm=err_w,
                  reversed_cells=int(((cross@normal)<=0).sum()),closed=False,
                  length_mm=float(length),stations=len(track),axis=axis.tolist())


def fit(a,t,origin,hint,reference,options):
    axis=longitudinal(a,hint)
    field=a@axis
    span=float(np.ptp(field))
    if span<1.e-5:
        raise ValueError('insufficient projected span')
    count=min(220,max(9,int(np.ceil(span/options['pitch_mm']))+1))
    levels=np.linspace(field.min()+span*.001,field.max()-span*.001,count)
    step=levels[1]-levels[0]
    paths=tracks(trace(a,t,field,levels),step)
    kept=[];discarded=0
    for track in paths:
        length=step*(track[-1][0]-track[0][0])
        if len(track)<3 or length<min(options['min_length_mm'],span*.15):
            discarded+=1
            continue
        ids=np.unique(np.concatenate([x[2] for x in track]))
        tri=a[t[ids]]
        face=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        face_normal=face.sum(0)/max(norm(face).sum(),1.e-8)
        g,info=strip(track,axis,origin,reference,options,face_normal)
        kept.append((g,info,ids))
    return kept,discarded


def condition(grid,amount):
    """Redistribute compressed stations and regularise only a reported bad panel."""
    d=np.r_[0,norm(np.diff(grid,axis=0)).mean(1).cumsum()]
    f=np.linspace(0,d[-1],len(grid))
    q=np.stack([np.interp(f,d,x) for x in grid.reshape(len(grid),-1).T],axis=1).reshape(grid.shape)
    q=smooth(q,.35+amount*.8)
    q[0]=grid[0];q[-1]=grid[-1]
    mid=q.mean(1)
    width=q[:,-1]-q[:,0]
    length=norm(width)
    # Retain each section's local relief. Dampen abrupt tip pinches and excessive skew.
    u=((q-mid[:,None])*unit(width)[:,None]).sum(2)/np.maximum(1e-8,length[:,None])
    axis=unit(np.gradient(mid,axis=0))
    across=unit(width)
    right=unit(across-(axis*across).sum(1)[:,None]*axis)
    relief=q-mid[:,None]-u[:,:,None]*width[:,None]
    w=np.maximum(length,smooth(length,1.)*amount*.6)
    ideal=mid[:,None]+(w[:,None]*u)[:,:,None]*right[:,None]
    return (1-amount)*q+amount*(ideal+(1-.55*amount)*relief)


def regularize(grid,factor):
    # Compress extreme station spacing and fair short turns along each rail.
    # Moving every column by the same row weights keeps rail order.
    s=np.r_[0,norm(np.diff(grid,axis=0)).mean(axis=1).cumsum()]
    u=np.linspace(0,s[-1],len(grid))
    g=np.stack([np.interp(u,s,x) for x in grid.reshape(len(grid),-1).T],axis=1).reshape(grid.shape)
    g=smooth(g,factor)
    g[0]=.8*grid[0]+.2*g[0]
    g[-1]=.8*grid[-1]+.2*g[-1]
    return g


def repair(grids,report,step,offset,addon,folder):
    """Fit with plugin feedback. Never change frozen flows or discard a failed bundle."""
    from hair_fit import audit_walls,spec_for
    from build_panels import build
    import tempfile
    from pathlib import Path
    from collections import Counter
    frozen=set(report['frozen'])
    target={k:g for k,g in grids.items() if str(report['panels'][k].get('flow')) not in frozen}
    def evaluate(patches):
        samples={}
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            build(spec_for(patches,report,step,offset),Path(tmp)/'probe.hairmesh',addon,sampled=samples)
        faults=Counter()
        for name,stats in audit_walls(samples)['flagged'].items():
            faults[name.rsplit('~',1)[0]]+=len(stats['either'])
        return faults
    if not target:return
    counts=evaluate(target)
    report['native_repairs']={}
    for strength in (-.6,-1.,-1.55,.25,.55,.8,1.,-2.2):
        if not counts:break
        fixes={name:(regularize(target[name],-strength) if strength<0 else condition(target[name],strength))
               for name in counts}
        after=evaluate(fixes)
        for name in list(counts):
            if after[name]>=counts[name]:continue
            info=report['native_repairs'].setdefault(name,dict(initial=counts[name]))
            travel=float(norm(fixes[name]-target[name]).max())
            info.update(remaining=after[name],strength=strength,control_change_mm=travel)
            grids[name]=fixes[name]
            if after[name]:counts[name]=after[name]
            else:del counts[name]


def neighbours(tri,flow):
    adjacent=defaultdict(set)
    owners={}
    for (a,b,c),f in zip(tri,flow):
        for i,j in ((a,b),(b,c),(c,a)):
            other=owners.setdefault((min(i,j),max(i,j)),f)
            if other!=f:
                adjacent[f].add(other)
                adjacent[other].add(f)
    return adjacent


def join_sections(grids,report,mapping,neighbours):
    """Join two wide, nearly tangent ends. Never sew distant, parallel fine hairs."""
    from scipy.interpolate import PchipInterpolator
    panels=report['panels']
    ends=[]
    for name,g in grids.items():
        p=panels[name]
        if 'flow' not in p or str(p['flow']) in report['frozen'] or len(g)<6:
            continue
        mid=g.mean(1);thick=norm(g[:,-1]-g[:,0])
        if not thick.max()>0:continue
        for side in (0,1):
            sl=slice(None,None,1-2*side)
            k=min(2,len(g)//3)
            obs=mid[sl]
            if thick[sl][k]<.39*thick.max():continue
            across=g[sl][k,-1]-g[sl][k,0]
            ends.append((name,side,obs[k],norm(across),unit(across),unit(obs[min(k+3,len(obs)-1)]-obs[k]),p['flow']))
    options=[]
    for a in ends:
        if not a[1]:continue
        for b in ends:
            if b[1] or a[0]==b[0] or (a[6]!=b[6] and b[6] not in neighbours.get(a[6],())):continue
            span=min(a[3],b[3]);gap=norm(a[2]-b[2])
            if span<max(a[3],b[3])*.46 or gap>.66*span or a[5]@b[5]>-.44 or a[4]@b[4]<.70:continue
            if abs((a[2]-b[2])@unit(np.cross(a[4],a[5])))>.30*span:continue
            options.append((gap/span+.5*(1+a[5]@b[5])+.2*(1-a[4]@b[4]),a[0],b[0]))
    joined=[];used=set()
    for _,name,other in sorted(options):
        if name in used or other in used:continue
        left,right=grids[name],grids[other]
        n=max(left.shape[1],right.shape[1],5)
        def even(x):
            return PchipInterpolator(np.linspace(0,1,x.shape[1]),x,axis=1)(np.linspace(0,1,n))
        A,B=even(left[:-2]),even(right[2:])
        m=(A[-1]+B[0])*.5
        tangent=unit(B[2].mean(0)-A[-3].mean(0))
        if norm(tangent)<.9:continue
        while len(A)>3 and np.dot((m-A[-1]).mean(0),tangent)<1:A=A[:-1]
        while len(B)>3 and np.dot((B[0]-m).mean(0),tangent)<1:B=B[1:]
        g=np.concatenate([A,[m],B])
        offset=len(A)
        d=np.r_[0,norm(np.diff(g,axis=0)).mean(1).cumsum()]
        if np.any(np.diff(d)<1.e-7):continue
        s=np.linspace(0,d[-1],len(g))
        weights=np.exp(-((s-d[offset])/(.14*d[-1]))**2)[:,None,None]
        g=PchipInterpolator(d,g,axis=0)(s)
        g+=(smooth(g,2.65)-g)*weights
        if np.min(norm(np.diff(g,axis=0)))<1.e-5:continue
        rec=panels[name]
        dst=panels.pop(other)
        rec['joined_from']=other
        rec['before_join']=[{k:panel[k] for k in ('length_mm','along_mm','across_mm') if k in panel}
                            for panel in (rec,dst)]
        rec['flows']=sorted({rec['flow'],dst['flow']})
        for key in ('source_faces','parts'):
            rec[key]=sorted(set(rec[key]+dst[key]))
        rec['shape']=list(g.shape[:2])
        for key in ('along_mm','across_mm','max_shift_mm'):
            if key in dst:rec[key]=max(rec[key],dst[key])
        grids[name]=g;del grids[other]
        for key in rec['flows']:
            ids=mapping[str(key)]
            ids[:]=list(dict.fromkeys(name if v==other else v for v in ids))
        joined.append([name,other]);used.update((name,other))
    report['joined']=joined
