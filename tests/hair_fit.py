"""Offline H5/H1 direct-fit checks. With --addon also round-trip HairMesh via its local core."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--skills',type=Path,default=ROOT/'skills')
parser.add_argument('--addon',type=Path)
args=parser.parse_args()
tools=args.skills.resolve()/'dream-blender-anime-character/tools'
sys.path.insert(0,str(tools))
from hair_strips import closest
from inputs import digest
from hair_fit import audit_walls

tri=np.array([[[[0.,0,0],[2,0,0],[0,2,0]]]])
assert np.allclose(closest(np.array([[.2,.3,4]]),tri)[0],[[[.2,.3,0]]])
assert np.allclose(closest(np.array([[2.,2.,1]]),tri)[0],[[[1.,1.,0]]])

sample={'cross':[[0,0,0],[1,0,0],[1,1,0],[0,1,0]]}
assert audit_walls(sample)['flagged']['cross']['both']==[0]
assert audit_walls({'plane':[[0,0,0],[1,0,0],[0,1,0],[1,1,0]]})['either']==0

(ROOT/'.tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
    root=Path(tmp)
    # A flared open ribbon and a connected Y with two separate ends.
    points=[];faces=[];labels=[]
    for f,x0 in enumerate((-18.,18.)):
        k=len(points)
        for j in range(31):
            for i in range(9):
                y=1.8*np.exp(-((i-2)/1.5)**2)+.3*np.sin(j*.4)
                points.append([x0+(i-4)*1.75,y,30-2*j])
                if i<8 and j<30 and not(f and j>=12 and 3<=i<5):
                    u=k+j*9+i
                    faces.append([u,u+1,u+10,u+9]);labels.append(f)
    a=np.array(points)
    faces=np.array(faces)
    np.savez(root/'cage.npz',xyz=a,idx=faces.ravel(),degree=np.full(len(faces),4),
             flow=labels,part=np.array(labels)+7)
    high=np.vstack([faces[:,[0,1,2]],faces[:,[0,2,3]]])
    np.savez(root/'high.npz',xyz=a+[0,1.,0],tri=high)
    (root/'hints.json').write_text(json.dumps({'0':dict(axis=[0,0,-1]),'1':dict(axis=[0,0,-1])}),encoding='utf8')
    source=[digest(root/k) for k in ('high.npz','cage.npz')]
    def run(tag,*params,ok=True):
        cmd=[sys.executable,'-B','-X','utf8',str(tools/'dream.py'),'hair-fit',
             '--cage',str(root/'cage.npz'),'--high',str(root/'high.npz'),
             '--out',str(root/tag),'--step-mm','3.5','--offset-mm','1','2','40',*map(str,params)]
        result=subprocess.run(cmd,capture_output=True,encoding='utf8',errors='replace')
        if (result.returncode==0)!=ok:
            raise AssertionError((cmd,result.stdout[-400:],result.stderr[-680:]))
        if ok:
            return json.loads((root/tag/'fit.json').read_text(encoding='utf8'))
    fixed=['--hints',root/'hints.json']
    # H1 is allowed to move the surface, including its off-centre ridge.
    run('loose',*fixed,'--only',0,'--pull',0)
    run('sample',*fixed,'--only',0)
    with np.load(root/'sample/panels.npz') as g,np.load(root/'loose/panels.npz') as h:
        key=g.files[0]
        locked=g[key]
        assert locked[:,:,1].mean()>h[key][:,:,1].mean()+.35
        assert locked.shape[1]>2 and locked[0,:,2].mean()>locked[-1,:,2].mean()
        assert locked[len(locked)//2,:,1].max()>locked[:,:,1].mean()+.3
    (root/'branch.json').write_text(json.dumps({'1':dict(axis=[0,0,-1])}),encoding='utf8')
    flags=['--addon',args.addon] if args.addon else []
    report=run('full','--freeze',root/'sample','--hints',root/'branch.json',*flags)
    assert not report['unresolved'] and len(report['flows']['1']['names'])>=2
    assert set(report['flows'])=={'0','1'} and report['frozen']==['0']
    assert report['panels'][key]['parts']==[7]
    assert np.array_equal(np.load(root/'full/panels.npz')[key],locked)
    spec=json.loads((root/'full/spec.json').read_text(encoding='utf8'))
    assert np.allclose(spec['points_mm'][key+'.0.0'],locked[0,0]+[1,2,40])
    if args.addon:
        assert report['native_sha256']==digest(root/'full/Hair.hairmesh')
        assert report['surface_sha256']==digest(root/'full/surface.obj') and report['native_triangles']>0
    # One deliberately drawn arc across many stations stays one sheet.
    guide={'name':'Fringe','group':'Bangs','rails':5,'outward':[0,1,0],
           'sections':[[-18,1,29,3,0,0,1],[-16,1,13,5,0,0,1],
                       [-18,1,-8,5,0,0,1],[-20,1,-28,.5,0,0,.1]]}
    specfile=root/'guides.json'
    specfile.write_text(json.dumps({'guides':[guide]}),encoding='utf8')
    guided=run('guided','--guides',specfile,*flags)
    assert set(guided['panels'])=={'Fringe'} and guided['mode']=='guided'
    v=np.load(root/'guided/panels.npz')['Fringe']
    assert np.allclose(v[[0,-1],2,:],np.array(guide['sections'])[[0,-1],:3])
    assert np.all(np.diff(v[:,2,2])<0) and guided['not_sampled']==[1]
    run('ambiguous','--guides',specfile,'--only',0,ok=False)
    specfile.write_text(json.dumps({'guides':[guide,guide]}),encoding='utf8')
    run('duplicate','--guides',specfile,ok=False)
    guide['sections'][1][3]=0
    specfile.write_text(json.dumps({'guides':[guide]}),encoding='utf8')
    run('collapsed','--guides',specfile,ok=False)
    run('full',ok=False)
    run('negative','--pitch-mm',-1,ok=False)
    run('unknown','--only',9,ok=False)
    assert [digest(root/k) for k in ('high.npz','cage.npz')]==source
    np.savez(root/'high.npz',xyz=a+[0,.5,0],tri=high)
    run('changed','--freeze',root/'sample',ok=False)
    np.savez(root/'high.npz',xyz=a+[400,0,0],tri=high)
    run('bad-origin',ok=False)
print('Direct shape, H1 pull, branch, phase, protected rows, frame and stale-source checks passed')
