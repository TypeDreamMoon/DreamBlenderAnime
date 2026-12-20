"""Check projected dents, outward errors, preserved silhouettes and stale inputs offline."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--blender',required=True)
parser.add_argument('--skills',type=Path,default=ROOT/'skills')
args=parser.parse_args()
tools=args.skills.resolve()/'dream-blender-anime-character/tools'
sys.path.insert(0,str(tools))
import hair_preserve as hp
from inputs import digest
from stages import read


def hair(path,depth):
    # A closed rectangular piece with inset back face and unchanged outer footprint.
    verts=[]
    for w,y in [(30,-15),(30,15),(13,15),(10,depth)]:
        verts.extend((x,z,-y) for x,z in [(-w,-w),(w,-w),(w,w),(-w,w)])
    faces=['f 4 3 2 1','f 13 14 15 16']
    for k in range(3):
        for i in range(4):
            a,b=k*4+i+1,k*4+(i+1)%4+1
            faces.append(f'f {a} {b} {b+4} {a+4}')
    lines=[f'v {x} {y} {z}' for x,y,z in verts]
    path.write_text('\n'.join(lines+faces)+'\n',encoding='utf8')


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('unexpected acceptance')


(ROOT/'.tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
    root=Path(tmp)
    models={}
    for k,depth in [('H1',15),('H2',14.8),('H3',5)]:
        hair(root/(k+'.obj'),depth)
        models[k]=dict(path=k+'.obj',mm_per_unit=1)
    p=dict(models=models,center_mm=[0,0,0],span_mm=100,resolution=128,samples=3000,
           regions=[dict(name='protected',view='back',box=[.42,.42,.58,.58])],
           limits=dict(tolerance_mm=2,max_over_pct=10,max_silhouette_pct=7,surface_p95_mm=3))
    cfg=root/'test.json'
    def run(dest,code):
        cfg.write_text(json.dumps(p),encoding='utf8')
        cmd=[sys.executable,'-B','-X','utf8',str(tools/'dream.py'),'hair-preserve','--blender',args.blender,
             '--profile',str(cfg),'--out',str(root/dest)]
        res=subprocess.run(cmd,capture_output=True,encoding='utf8',errors='replace')
        if res.returncode!=code:
            raise AssertionError((res.returncode,res.stdout[-500:],res.stderr[-800:]))
        if code==0:
            target=max(k for k in models if k!='before')
            assert f'H1-{target} within configured limits' in res.stdout
            for x,y in hp.pairs(p):
                assert f'{x}-{y} surface P95' in res.stdout
        if code!=2:
            return read(root/dest/'preserve.json')
    item=dict(保形配置='test.json',保形报告='dent/preserve.json')
    def verify():
        hp.verify(root,item,{k:digest(root/f'{k}.obj') for k in ('H1','H2','H3')},read)
    a=run('dent',3)
    row=a['comparisons']['H1-H3']
    assert row['views']['back']['silhouette_pct']==0
    q=row['regions']['protected']
    assert abs(q['p95_mm']-10)<.01 and q['lost_pct']==100 and q['bulge_pct']==0
    assert abs(q['lost_mm3']-10*q['shared']*(100/128)**2)<.1
    assert set(row['surface'])=={'H1_to_H3','H3_to_H1'}
    assert all(v['max_mm']>8 for v in row['surface'].values())
    reject(verify)
    run('dent',2)
    models['before']=models['H3'].copy()
    hair(root/'fixed.obj',15.1)
    models['H3']=dict(path='fixed.obj',mm_per_unit=1)
    b=run('fixed',0)
    assert not b['failures'] and b['comparisons']['before-H3']['regions']['protected']['bulge_pct']==100
    item['保形报告']='fixed/preserve.json'
    reject(verify)  # stages still point to the previous model
    hp.verify(root,item,dict(b['models']),read)
    (root/'fixed/H1-H3-back.png').write_bytes(b'altered')
    reject(lambda:hp.verify(root,item,dict(b['models']),read))
    models.pop('before')
    models.pop('H3')
    assert set(run('pair',0)['comparisons'])=={'H1-H2'}
    low=models.pop('H2')
    import numpy as np
    lines=(root/'fixed.obj').read_text(encoding='utf8').splitlines()
    xyz=np.array([line.split()[1:] for line in lines if line.startswith('v ')],float)[:,[0,2,1]]*[1,-1,1]
    q=np.array([line.split()[1:] for line in lines if line.startswith('f ')],int)-1
    np.savez(root/'sample.npz',xyz=xyz,tri=np.vstack([q[:,[0,1,2]],q[:,[0,2,3]]]))
    models['H6']=dict(path='sample.npz',mm_per_unit=1)
    models['before']=dict(path='H3.obj',mm_per_unit=1)
    models['H5']=low
    fitted=run('trial',0)
    assert set(fitted['comparisons'])=={'H1-H5','H1-H6','H5-H6','H1-before','before-H6'}
    trial=models.copy()
    for tag in ('H5','H6','before'):
        models.pop(tag)
    # A faithfully converted dent is still a mismatch with the high mesh.
    models.update(H7=trial['before'],H8=trial['before'],H9=trial['H6'])
    rows=run('separate',0)['comparisons']
    assert set(rows)=={'H1-H7','H1-H8','H1-H9','H7-H8','H8-H9'}
    assert rows['H1-H7']['regions']['protected']['lost_pct']==100
    assert rows['H7-H8']['regions']['protected']['p95_mm']<.001
    assert rows['H1-H9']['regions']['protected']['lost_pct']==0
    models.clear()
    models.update(trial)
    models['H2']=low
    run('wrong-stages',2)
    models.pop('H5');models.pop('H6');models.pop('before')
    p['regions']=[]
    run('empty',2)
    p['regions']=[dict(name='test',view='left',box=[0,0,1,1])]
    p['models']['H2']['rotation']=[[1,0,0],[0,1,0],[0,0,2]]
    run('stretch',2)
print('Depth, bidirectional distances, rework, repair and evidence checks passed')
