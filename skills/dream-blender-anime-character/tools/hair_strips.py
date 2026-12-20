"""Build measured strip controls from face-labelled meshes in registered millimetres."""
from collections import defaultdict
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import linear_sum_assignment


def norm(x):
    return np.linalg.norm(x,axis=-1)


def unit(x):
    return x/np.maximum(norm(x)[...,None],1e-12)


def load(path,cage=False):
    with np.load(path,allow_pickle=False) as data:
        v=data['xyz'].astype(float)
        if v.ndim!=2 or v.shape[1]!=3 or not len(v) or not np.isfinite(v).all():
            raise ValueError('expected finite xyz coordinates in mm')
        if 'tri' in data:
            t=data['tri']
            faces=np.arange(len(t))
        else:
            f,n=data['idx'],data['degree']
            if (n.ndim!=1 or f.ndim!=1 or n.dtype.kind not in 'iu' or not len(n)
                    or not np.isin(n,[3,4]).all() or n.sum()!=len(f)):
                raise ValueError('expected triangles and quads, with flat idx and per-face degree')
            base=n.astype(np.int64).cumsum()-n
            extra=np.flatnonzero(n==4)
            t=np.vstack([f[base[:,None]+[0,1,2]],f[base[extra,None]+[0,2,3]]])
            faces=np.r_[np.arange(len(n)),extra]
        if (t.ndim!=2 or t.shape[1]!=3 or not len(t) or t.dtype.kind not in 'iu'
                or t.min()<0 or t.max()>=len(v)):
            raise ValueError('invalid triangle indices')
        if not cage:
            return v,t
        labs=[]
        for key in ('flow','part'):
            x=data[key]
            if x.dtype.kind not in 'iu' or x.shape!=(faces.max()+1,) or x.min()<0:
                raise ValueError('expected one nonnegative integer per original face for '+key)
            labs.append(x[faces])
        return v,t,faces,*labs


def closest(p,t):
    """Closest point on each candidate triangle, including boundary segments."""
    o=t[:,:,0]
    u=t[:,:,1]-o
    v=t[:,:,2]-o
    n=np.cross(u,v)
    def dot(x,y):
        return np.sum(x*y,axis=-1)
    w=p[:,None]-o
    div=np.maximum(dot(n,n),1.e-20)
    s=dot(np.cross(w,v),n)/div
    r=dot(np.cross(u,w),n)/div
    q=o+u*s[...,None]+v*r[...,None]
    d=np.where((s>=0)&(r>=0)&(s+r<=1)&(dot(n,n)>1.e-20),norm(q-p[:,None]),np.inf)
    for i in range(3):
        a=t[:,:,i]
        ab=t[:,:,(i+1)%3]-a
        f=np.clip(dot(p[:,None]-a,ab)/np.maximum(dot(ab,ab),1e-20),0,1)
        edge=a+ab*f[...,None]
        dist=norm(edge-p[:,None])
        q=np.where((dist<d)[...,None],edge,q)
        d=np.minimum(dist,d)
    return q,d,unit(n)


class Reference:
    """Keep H5 as the layer prior and snap toward compatible H1 triangle surfaces."""
    def __init__(self,xyz,tri):
        self.xyz=xyz
        self.tri=tri
        self.tree=cKDTree(xyz[tri].mean(axis=1))

    def query(self,points,normals):
        locations=[];distances=[]
        for i in range(0,len(points),4096):
            p=points[i:i+4096]
            normal=normals[i:i+4096]
            _,indices=self.tree.query(p,k=list(range(1,min(len(self.tri),12)+1)))
            q,d,n=closest(p,self.xyz[self.tri[indices]])
            alignment=np.sum(normal[:,None]*n,axis=2)
            cost=d*(1+.5*(1-alignment))+np.maximum(.35-alignment,0)*6
            j=np.argmin(cost,axis=1)
            rows=np.arange(len(p))
            locations.append(q[rows,j])
            distances.append(np.where(alignment[rows,j]>.12,d[rows,j],np.inf))
        return np.vstack(locations),np.concatenate(distances)


def direction(a,t,hint):
    """Prefer smooth geodesic stations around a bend. Optionally pin root and tip."""
    edges=np.unique(np.sort(np.concatenate([t[:,[0,1]],t[:,[0,2]],t[:,[1,2]]]),axis=1),axis=0)
    x,y=edges.T
    lengths=np.maximum(norm(a[x]-a[y]),1e-6)
    graph=coo_matrix((lengths,(x,y)),shape=(len(a),len(a))).tocsr()
    def dist(i):
        return dijkstra(graph,directed=False,indices=i)
    d=dist(0)
    if not np.isfinite(d).all():
        raise ValueError('disconnected flow: separate the islands first')
    s=int(d.argmax())
    if 'root' in hint:
        s=norm(a-np.array(hint['root'])).argmin()
    elif 'tip' in hint:
        s=int(dist(norm(a-np.asarray(hint['tip'],float)).argmin()).argmax())
    left=dist(s)
    e=int(left.argmax()) if 'tip' not in hint else norm(a-np.array(hint['tip'])).argmin()
    if s==e:
        raise ValueError('root and tip must be distinct')
    if 'root' not in hint and 'tip' not in hint and a[e,2]>a[s,2]:
        s,e=e,s
        left=dist(s)
    geo=(left-dist(e))*.5
    # Smooth only the scalar field, never the measured positions.
    weights=1/lengths
    w=coo_matrix((weights,(x,y)),shape=graph.shape).tocsr()
    w=w+w.T
    den=np.asarray(w.sum(axis=1)).ravel()
    for _ in range(4):
        geo=.5*geo+.5*(w@geo)/den
    axis=unit(a[e]-a[s])
    if 'axis' in hint:
        axis=unit(np.asarray(hint['axis'],float))
        field=a@axis
    else:
        field=.75*geo+.25*(a@axis)
    if np.ptp(field)<1.e-5:
        raise ValueError('insufficient span along selected flow axis')
    return field,axis


def trace(a,t,field,levels):
    """Link triangle/plane intersections by welded edge IDs, never by spatial proximity."""
    edges=np.stack([t,np.roll(t,-1,axis=1)],axis=-1)
    normals=unit(np.cross(a[t[:,1]]-a[t[:,0]],a[t[:,2]]-a[t[:,0]]))
    for z in levels:
        mask=field[t]<=z
        fi,ki=np.nonzero(mask!=np.roll(mask,-1,axis=1))
        x,y=np.sort(edges[fi,ki],axis=1).T
        p=a[x]+(a[y]-a[x])*((z-field[x])/(field[y]-field[x]))[:,None]
        graph=defaultdict(list)
        coords={}
        for j in range(0,len(fi),2):
            u=(int(x[j]),int(y[j]));v=(int(x[j+1]),int(y[j+1]))
            coords[u]=p[j];coords[v]=p[j+1]
            graph[u].append((v,fi[j]));graph[v].append((u,fi[j]))
        if any(len(e)>2 for e in graph.values()):
            raise ValueError('non-manifold edge inside flow')
        lines=[]
        while graph:
            first=next((k for k in graph if len(graph[k])==1),next(iter(graph)))
            k=first
            ids=[];pts=[coords[k]]
            while k in graph:
                v,face=graph[k].pop()
                graph[v].remove((k,face))
                if not graph[k]:del graph[k]
                if not graph[v]:del graph[v]
                ids.append(face)
                pts.append(coords[v]);k=v
            pts=np.array(pts)
            ds=norm(np.diff(pts,axis=0))
            length=ds.sum()
            if length>1.e-4:
                lines.append((pts,np.array(ids),length,k==first,normals[ids]))
        yield lines


def samples(line,n):
    pts,_,length,closed,normal=line
    s=np.r_[0,norm(np.diff(pts,axis=0)).cumsum()]
    f=np.linspace(0,length,n,endpoint=not closed)
    q=np.array([np.interp(f,s,col) for col in pts.T]).T
    indices=np.clip(s.searchsorted(f,side='right')-1,0,len(pts)-2)
    return q,normal[indices]


def connect(lines,origin,interval):
    """Track all parallel runs. Split on births, merges or a major width discontinuity."""
    tracks=[];prev=[]
    for row in lines:
        runs=[]
        for line in row:
            p,n=samples(line,32)
            runs.append((p,n,line))
        costs=np.full((len(prev),len(runs)),1.e6)
        for j,k in enumerate(prev):
            a,_,old=tracks[k][-1]
            for i,(b,_,cur) in enumerate(runs):
                if old[3]!=cur[3]:continue
                size=min(old[2],cur[2])
                shift=norm(a.mean(0)-b.mean(0))
                if shift>interval*4+.32*size:continue
                gap=abs(old[2]-cur[2])
                if gap>interval*6+.8*size:continue
                same=bool(set(old[1])&set(cur[1]))
                costs[j,i]=shift+.17*gap+(0 if same else .75*interval)
        match={i:prev[j] for j,i in zip(*linear_sum_assignment(costs)) if costs[j,i]<1.e5}
        prev=[]
        for i,(p,n,line) in enumerate(runs):
            k=match.get(i,len(tracks))
            if k==len(tracks):
                tracks.append([])
            if line[3]:
                # Open a narrow seam on the underside. Continue it by minimum twist.
                if tracks[k]:
                    last=tracks[k][-1][0]
                    cost=[]
                    for flip in (False,True):
                        path=p[::-1] if flip else p
                        cost.extend(norm(np.roll(path,j,axis=0)-last).mean() for j in range(len(path)))
                    choice=int(np.argmin(cost))
                    if choice>=len(p):p,n=p[::-1],n[::-1]
                    roll=choice%len(p)
                else:
                    roll=-int(np.argmin(norm(p-origin)))
                p,n=np.roll(p,roll,0),np.roll(n,roll,0)
            elif tracks[k]:
                last=tracks[k][-1][0]
                if norm(last-p[::-1]).mean()<norm(last-p).mean():p,n=p[::-1],n[::-1]
            tracks[k].append((p,n,line))
            prev.append(k)
    return tracks


def reduce_rows(grid,eps,limit):
    """Add the worst measured station until the budget or geometric tolerance is met."""
    s=np.r_[0,norm(np.diff(grid,axis=0)).mean(axis=1).cumsum()]
    selected=[0,len(grid)-1]
    while True:
        worst=0.;pivot=None
        for i,j in zip(selected,selected[1:]):
            if j-i<2:continue
            f=(s[i+1:j]-s[i])/max(s[j]-s[i],1.e-9)
            err=norm(grid[i+1:j]-grid[i]-(grid[j]-grid[i])*f[:,None,None]).max(axis=1)
            ix=err.argmax()
            if err[ix]>worst:worst=float(err[ix]);pivot=i+ix+1
        if worst<=eps or len(selected)>=limit:
            return selected,worst
        selected.append(pivot);selected.sort()


def adapt(track,reference,options):
    raw=np.stack([line[0] for line in track])
    normal=np.stack([line[1] for line in track])
    if track[0][2][3]:
        raw=np.concatenate([raw,.96*raw[:,:1]+.04*raw[:,-1:]],axis=1)
        normal=np.concatenate([normal,normal[:,:1]],axis=1)
    xyz=raw.reshape(-1,3)
    surface,d=reference.query(xyz,normal.reshape(-1,3))
    radius=options['capture_mm']
    weight=options['pull']*np.exp(-.5*(d/radius)**2)*(d<=radius*2)
    move=((surface-xyz)*weight[:,None]).reshape(raw.shape)
    move=gaussian_filter1d(gaussian_filter1d(move,1,axis=1,mode='nearest'),1,axis=0,mode='nearest')
    # A thin cross-section should not invert to chase an adjacent layer.
    widths=norm(raw[:,1:]-raw[:,:-1]).sum(axis=1)
    scale=np.minimum(1,np.minimum(.35*widths,options['max_shift_mm'])/np.maximum(norm(move).max(1),1e-8))
    target=raw+move*scale[:,None,None]
    target+=options['fair']*(gaussian_filter1d(target,.86,axis=0,mode='nearest')-target)
    rows,err_l=reduce_rows(target,options['error_mm'],options['max_rows'])
    cols,err_w=reduce_rows(target.transpose(1,0,2),options['error_mm'],options['max_rails'])
    grid=target[rows][:,cols]
    for axis in (0,1):
        x=grid.swapaxes(0,axis)
        for i,j in ((0,1),(-1,-2)):
            delta=x[i]-x[j]
            x[i]+=unit(delta)*np.minimum(options['overlap_mm'],.16*norm(delta))[:,None]
    expected=normal[rows][:,cols]
    geom=np.cross(np.diff(grid,axis=1)[:-1],np.diff(grid,axis=0)[:,:-1])
    dots=(geom*expected[:-1,:-1]).sum(2)
    sign=-1 if dots.sum()<0 else 1
    return grid,dict(flip=bool(sign<0),supported_pct=round(100*float((weight>0).mean()),3),
                     max_shift_mm=float(norm(target-raw).max()),along_mm=err_l,across_mm=err_w,
                     reversed_cells=int((dots*sign<=0).sum()),closed=track[0][2][3])


def fit(a,t,origin,hint,reference,options):
    field,axis=direction(a,t,hint)
    span=float(np.ptp(field))
    count=min(220,max(9,int(np.ceil(span/options['pitch_mm']))+1))
    levels=np.linspace(field.min()+span*.001,field.max()-span*.001,count)
    tracks=connect(trace(a,t,field,levels),origin,span/(count-1))
    kept=[];discarded=0
    for track in tracks:
        length=sum(norm(y[0]-x[0]).mean() for x,y in zip(track,track[1:]))
        if len(track)<2 or length<min(options['min_length_mm'],span*.2):
            discarded+=1
            continue
        grid,record=adapt(track,reference,options)
        ids=np.unique(np.concatenate([x[2][1] for x in track]))
        record.update(length_mm=float(length),stations=len(track),axis=axis.tolist())
        kept.append((grid,record,ids))
    return kept,discarded
