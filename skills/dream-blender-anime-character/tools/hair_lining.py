"""Thin inner leaves, constrained to directions actually covered by hair around a head."""
import numpy as np
from scipy.spatial import cKDTree, ConvexHull
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from hair_strips import unit,norm


def lining(head,high,origin,count):
    # Radius of the head's convex support along each direction. This is only an
    # interior clearance guide; distant ponytails should not inflate the liner.
    skull=np.asarray(head,float)-origin
    if len(high)<48 or np.linalg.matrix_rank(skull-skull.mean(axis=0))!=3:
        raise ValueError('provide a high-resolution reference and volumetric scalp for lining')
    hull=ConvexHull(skull)
    planes=hull.equations
    if (planes[:,3]>=0).any():
        raise ValueError('provide an origin inside the scalp for inner coverage')
    radius=np.median(norm(skull))
    az=np.linspace(-np.pi,np.pi,count*6,endpoint=False)
    polar=np.linspace(.003,2.64,76)
    def directions(t,a):
        return np.stack([np.sin(t)*np.sin(a),-np.sin(t)*np.cos(a),np.cos(t)],axis=-1)
    rays=directions(*np.meshgrid(polar,az,indexing='ij'))
    samples=high-origin
    scale=norm(samples)
    tree=cKDTree(unit(samples))
    d,idx=tree.query(rays.reshape(-1,3),k=48)
    # Clip by angular support before deriving the end of each sheet.
    normals=planes[:,:3]/-planes[:,3,None]
    batch=max(1,2000000//len(normals))
    rays_flat=rays.reshape(-1,3)
    inner=np.concatenate([1/(normals@rays_flat[i:i+batch].T).max(axis=0)
                          for i in range(0,len(rays_flat),batch)]).reshape(rays.shape[:2])
    outside=scale[idx]>inner.reshape(-1,1)+radius*.009
    enough=(outside&(d<.052)).sum(axis=1).reshape(inner.shape)>=3
    coverage=gaussian_filter(enough.astype(float),(1.35,1.2),mode=('nearest','wrap'))
    envelope=np.percentile(scale[idx],72,axis=1).reshape(inner.shape)
    envelope=gaussian_filter(np.minimum(envelope,inner+radius*.22),(1.25,1.4),mode=('nearest','wrap'))
    # Stop at the first substantial gap. Never continue across open facial areas.
    valid=(coverage>.53)&(envelope>inner+radius*.018)
    gaps=np.where(valid,len(polar),np.arange(len(polar))[:,None])
    ends=gaussian_filter1d(gaps.min(axis=0).astype(float),.9,mode='wrap')
    depth=np.maximum(inner+radius*.018,np.minimum(inner+radius*.115,envelope-radius*.045))
    depth=gaussian_filter(depth,(.88,.8),mode=('nearest','wrap'))
    leaves=[]
    for i in range(count):
        indices=np.arange(i*6,i*6+7)%len(az)
        if np.min(ends[indices])<6:continue
        theta=-np.pi+np.arange(i*6,i*6+7)*2*np.pi/len(az)
        # A narrow lateral overlap continues under the outer strips. Stagger
        # buried free edges within the measured support instead of making a rim.
        theta+=np.linspace(-.012,.012,7)
        v=np.linspace(0,1,19)[:,None];w=np.linspace(-1,1,7)[None,:]
        bound=np.minimum(ends[indices]-1,74)
        bound=np.clip(bound,bound.mean()-2.,bound.mean()+2.)
        # Preserve the fringe window and ear opening. Do not extrapolate the
        # dense under-layer down to the ends of individual hanging fringe tips.
        facing=np.cos(theta.mean())
        guard=np.interp(facing,[-1.,-.50,-.16,.04,.48,.90],[2.55,2.38,1.78,1.43,1.37,1.24])
        bound=np.minimum(bound,(guard-polar[0])/(polar[1]-polar[0]))
        s=v*(bound[None,:]-1.4*w*w)
        a=theta[None,:]+.018*(1-v)*np.sin(theta[None,:])
        r=np.column_stack([np.interp(s[:,j],np.arange(len(polar)),depth[:,k]) for j,k in enumerate(indices)])
        t=polar[0]+s*(polar[1]-polar[0])
        g=directions(t,a)*(r-.007*radius*w*w)[:,:,None]+origin
        leaves.append((i,g))
    # Feathered crown strips hide transverse joins where broad root regions meet.
    # Follow the sampled H1 exterior, including a slope across each cross section.
    h1=np.percentile(scale[idx],80,axis=1).reshape(inner.shape)
    envelope=gaussian_filter(np.minimum(h1,inner+radius*.36),(.9,.7),mode=('nearest','wrap'))
    def radius_at(t,a):
        j=(a+np.pi)/(2*np.pi)*len(az)
        coords=[np.clip((t-polar[0])/(polar[1]-polar[0]),0,len(polar)-1),np.mod(j,len(az))]
        return map_coordinates(envelope,np.asarray(coords),order=1,mode='grid-wrap')
    for i in range(count):
        centre=(i+.5)*(2*np.pi/count)-np.pi
        idxs=np.arange(i*6,i*6+7)%len(az)
        end=min(1.86,(np.median(ends[idxs])-1.)*polar[1],1.41+.075*np.cos(centre)+.088*np.cos(centre*5))
        if end<.62:continue
        v=np.linspace(0,1,19)[:,None];w=np.linspace(-1,1,7)[None,:]
        factor=np.clip((v-.62)/.38,0,1)
        width=(1.09-1.04*factor**1.6)*np.pi/count
        sweep=centre-.115*np.sin(centre*2)*(1-v)**2+.052*np.sin(3*centre)*np.sin(v*np.pi)
        a=sweep+width*w
        a+=.075*np.sin(4*centre+v*2)*np.sin(v*np.pi)+.06*v*v*np.cos(3*centre)
        t=.008+v*(end-.008)+.048*w*np.sin(2*centre)*np.sin(v*np.pi)
        rays=directions(t,a)
        pitch=.40*(1-v)**2
        rotated_y=rays[:,:,1]*np.cos(pitch)-rays[:,:,2]*np.sin(pitch)
        rotated_z=rays[:,:,1]*np.sin(pitch)+rays[:,:,2]*np.cos(pitch)
        t=np.arccos(np.clip(rotated_z,-1,1))
        a=np.arctan2(rays[:,:,0],-rotated_y)
        r=radius_at(t,a)
        r+=radius*(.011-.022*w*w-.066*factor**2-.020*np.exp(-(v/.10)**2))
        cover=directions(t,a)*r[:,:,None]+origin
        leaves.append((i+count,cover))
    return leaves
