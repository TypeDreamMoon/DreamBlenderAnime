"""Validate open sheets, stitching restrictions, scalp coverage and native repairs."""
import argparse
import sys
from pathlib import Path
import numpy as np

p=argparse.ArgumentParser()
p.add_argument('--skills',type=Path,default=Path(__file__).resolve().parents[1]/'skills')
sys.path.insert(0,str(p.parse_args().skills.resolve()/'dream-blender-anime-character/tools'))
from hair_lining import lining
from hair_ribbons import join_sections,neighbours
from hair_fit import audit_walls

def trial(gap,frozen=False,adjacent=True):
    u=np.linspace(-4,4,6)
    def grid(start):
        rows=np.linspace(start,start-18,10)[:,None]
        return np.stack(np.broadcast_arrays(u,0.,rows),axis=2)
    a=grid(18)
    b=grid(8-gap)
    grids={'upper':a,'lower':b}
    tags={name:dict(flow=i,source_faces=[i],parts=[2*i],stations=len(g))
          for i,(name,g) in enumerate(grids.items())}
    mapping={'0':['upper'],'1':['lower']}
    report=dict(panels=tags,frozen=['1'] if frozen else [])
    nb=neighbours(np.array([[0,1,2],[1,3,2]]),[0,1]) if adjacent else {}
    join_sections(grids,report,mapping,nb)
    if len(grids)==1:
        assert mapping=={'0':['upper'],'1':['upper']}
        assert tags['upper']['source_faces']==[0,1]
        assert np.all(np.diff(grids['upper'][:,:,2],axis=0)<0)
        walls={str(i):grids['upper'][:,i:i+2].reshape(-1,3) for i in range(5)}
        assert audit_walls(walls)['either']==0
    return len(grids)
assert trial(0)==1 and trial(0,frozen=True)==2
assert trial(0,adjacent=False)==2 and trial(25)==2

# A partial upper hair shell must not yield a closed opaque ball around the face.
phi,theta=np.meshgrid(np.linspace(.01,np.pi-.01,28),np.linspace(0,2*np.pi,70,endpoint=False))
head=40*np.stack([np.sin(phi)*np.sin(theta),-np.sin(phi)*np.cos(theta),np.cos(phi)],axis=2).reshape(-1,3)
t,a=np.meshgrid(np.linspace(.0001,1.18,90),np.linspace(-np.pi,np.pi,270,endpoint=False))
high=48*np.stack([np.sin(t)*np.sin(a),-np.sin(t)*np.cos(a),np.cos(t)],axis=2).reshape(-1,3)
sheets=lining(head,high,np.zeros(3),12)
assert len(sheets)>=12
for i,points in sheets:
    assert np.isfinite(points).all() and points[:,:,2].min()>0
    assert np.min(np.linalg.norm(points,axis=2))>39.8
try:
    lining(head,high,np.array([400.,0.,0.]),12)
except ValueError:
    pass
else:
    raise AssertionError('misregistered head accepted')
import hair_preserve as metrics
metrics.np=np
flat=np.full((32,32),10.)
dent=flat.copy()
dent[15:18,10:20]=1
head=np.full_like(flat,2.)
q=metrics.continuity(flat,dent,head,5.)
assert q['crosswise_px']==20 and q['exposed_px']==30
assert metrics.continuity(dent,dent,None,5.)=={'crosswise_px':0}
print('Ribbon continuity, shared-edge, freeze and directional lining checks passed')
