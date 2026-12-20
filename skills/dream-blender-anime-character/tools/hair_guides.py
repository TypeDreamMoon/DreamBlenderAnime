"""Root-to-tip sheets from art-directed sections, with bounded high and cage support."""
import numpy as np
from scipy.interpolate import BSpline
from scipy.ndimage import gaussian_filter1d
from hair_strips import Reference,closest,norm,unit


def spline(rows,step):
    """Clamp ends, control curvature with the intervening points, resample in arc length."""
    lengths=norm(np.diff(rows[:,:3],axis=0))
    if np.any(lengths<1.e-6):
        raise ValueError('distinct section centres are required')
    t=np.r_[0,np.cumsum(lengths)]
    knots=np.r_[[0.]*4,[np.mean(t[i:i+3]) for i in range(1,len(t)-3)],[t[-1]]*4]
    curve=BSpline(knots,rows,3)
    dense=np.linspace(0,t[-1],max(len(rows)*16,128))
    distance=np.r_[0,norm(np.diff(curve(dense)[:,:3],axis=0)).cumsum()]
    samples=np.linspace(0,distance[-1],int(np.clip(np.ceil(distance[-1]/step)+1,len(rows),128)))
    ts=np.interp(samples,distance,dense)
    return curve(ts),unit(curve(ts,nu=1)[:,:3])


def guide_grid(guide,origin,opts,high,low):
    rows=np.asarray(guide['sections'],float)
    if (rows.ndim!=2 or rows.shape[1]!=7 or not 4<=len(rows)<=128
            or not np.isfinite(rows).all() or np.any(norm(rows[:,3:6])<1.e-5)):
        raise ValueError('expected 4..128 finite [x,y,z,half-width xyz,rise] stations')
    step=float(guide.get('spacing_mm',8))
    bias=float(guide.get('bias',0))
    rails=guide.get('rails',7)
    if not 0<step<np.inf or not -.6<=bias<=.6 or type(rails)!=int or not 3<=rails<=32:
        raise ValueError('invalid guide spacing, ridge bias or rail count')
    line,tangent=spline(rows,step)
    centres,widths=line[:,:3],line[:,3:6]
    normal=unit(np.cross(widths,tangent))
    if np.any(norm(normal)<.9) or np.any((normal[1:]*normal[:-1]).sum(1)<0):
        raise ValueError('guide turns back or width axes twist through one another')
    facing=np.asarray(guide.get('outward',centres-origin),float)
    if facing.shape not in ((3,),centres.shape) or not np.isfinite(facing).all():
        raise ValueError('use a finite outward axis')
    flip=bool(np.sum(normal*facing)<0)
    if flip:normal=-normal
    u=np.linspace(-1,1,rails)[None,:,None]
    ridge=(u-bias)/(1-bias*u)
    g=centres[:,None]+widths[:,None]*u-(normal*line[:,6:7])[:,None]*ridge**2
    # Preserve the drawn silhouette, never chase an uncorrelated layer with a tip.
    N=np.repeat(normal,rails,axis=0)
    pts=g.reshape(-1,3)
    radius=opts['capture_mm']
    q,d=high.query(pts,N)
    indices=low.tree.query(pts,k=list(range(1,min(12,len(low.tri))+1)))[1]
    loc,dist,_=closest(pts,low.xyz[low.tri[indices]])
    k=np.arange(len(pts)),dist.argmin(axis=1)
    nearest=indices[k]
    weight=np.exp(-.5*(d/radius)**2)*(d<2*radius)
    lowweight=np.exp(-.5*(dist[k]/radius)**2)*(dist[k]<2*radius)
    strength=guide.get('pull',opts['pull'])
    if type(strength) not in (int,float) or not 0<=strength<=1:
        raise ValueError('guide pull must be 0..1')
    delta=(.8*weight[:,None]*(q-pts)+.2*lowweight[:,None]*(loc[k]-pts))
    change=(delta*N).sum(axis=1).reshape(len(line),rails)
    change=gaussian_filter1d(gaussian_filter1d(change,1.5,axis=0),1.4,axis=1)
    bound=np.minimum(opts['max_shift_mm'],norm(widths)*.22)[:,None]
    change=np.clip(strength*change,-bound,bound)
    change*=np.sin(np.linspace(0,np.pi,len(change)))[:,None]
    g+=change[:,:,None]*normal[:,None]
    if not np.isfinite(g).all() or any(norm(np.diff(g,axis=i)).min()<1.e-7 for i in (0,1)):
        raise ValueError('non-finite or collapsed guide section')
    area=np.cross(np.diff(g,axis=1)[:-1],np.diff(g,axis=0)[:,:-1])
    reversed_cells=int(((area*normal[:-1,None]).sum(2)*(-1 if flip else 1)<=0).sum())
    return g,dict(flip=flip,shape=list(g.shape[:2]),stations=len(rows),length_mm=float(norm(np.diff(centres,axis=0)).sum()),
                  supported_pct=round(100*float((weight>0).mean()),3),max_shift_mm=float(abs(change).max()),
                  reversed_cells=reversed_cells),nearest[lowweight>0]


def design(spec,origin,opts,high,low,flow,part,faces,report):
    from collections import Counter
    if (not isinstance(spec,dict) or set(spec)!={'guides'} or not isinstance(spec['guides'],list)
            or not spec['guides']):
        raise ValueError('expected a list of guides')
    grids={};mapping={}
    for guide in spec['guides']:
        if not isinstance(guide,dict):raise ValueError('each guide needs a name, group and sections')
        name=guide['name']
        if (not isinstance(name,str) or not name.strip() or name in grids
                or any(c.isspace() or c=='~' for c in name)):
            raise ValueError('use distinct guide names without whitespace or ~')
        if set(guide)-{'group','name','sections','rails','bias','outward','spacing_mm','pull'}:
            raise ValueError('unknown guide setting: '+name)
        try:
            grid,info,ids=guide_grid(guide,origin,opts,high,low)
        except ValueError as e:
            raise ValueError(f'{name}: {e}') from e
        group=guide['group']
        if not isinstance(group,str) or not group.strip():
            raise ValueError('group name required')
        counts=Counter(map(int,flow[ids]))
        info.update(group=group,flows=sorted(counts),support_samples=dict(counts),
                    parts=np.unique(part[ids]).tolist(),source_faces=np.unique(faces[ids]).tolist())
        grids[name]=grid
        report['panels'][name]=info
        for k in counts:
            mapping.setdefault(str(k),[]).append(name)
    report['flows']={k:dict(names=v) for k,v in mapping.items()}
    report['not_sampled']=sorted(set(map(int,flow))-set(map(int,mapping)))
    report['attribution']='per-sample geometric support, not an exhaustive face assignment'
    if not mapping:
        raise ValueError('no guide is supported by this cage, check coordinate registration')
    return grids,mapping
