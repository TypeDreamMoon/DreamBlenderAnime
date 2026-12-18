"""Black-box tests of registration, missing regions, regression and exclusions."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--skills',type=Path,default=ROOT/'skills')
cli = p.parse_args().skills.resolve()/'dream-blender-anime-character'/'tools'/'dream.py'


def run(folder, label, spec, ok=True):
    profile=folder/'profile.json'
    profile.write_text(json.dumps(spec), encoding='utf-8')
    dest=folder/label
    res=subprocess.run([sys.executable,'-B','-X','utf8',str(cli),'compare','--profile',str(profile),
                        '--out',str(dest),'--model',str(folder/'test.blend')],
                        capture_output=True,encoding='utf-8',errors='replace')
    if ok != (res.returncode==0):
        raise AssertionError((res.stdout,res.stderr))
    if ok:
        return json.loads((dest/'comparison.json').read_text(encoding='utf-8'))['views'][0]


(ROOT/'.tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
    root=Path(tmp)
    (root/'test.blend').write_bytes(b'BLENDER fixture')
    a=np.zeros((100,100),dtype='uint8')
    a[20:40,20:40]=255
    b=np.roll(a,5,axis=1)
    for name,pixels in [('ref',a),('right',b),('dark',255-b),('empty',a*0)]:
        Image.fromarray(pixels).save(root/(name+'.png'))
    view={'name':'正面','role':'fit','registered':True,
          'reference':{'mask':'ref.png','points':{'tip':[30,20]}},
          'candidate':{'mask':'dark.png','foreground':'dark','points':{'tip':[35,20]}},
          'before':{'mask':'ref.png','points':{'tip':[30,20]}},
          'regions':{'left':[10,15,30,50],'nothing':[70,70,90,90]}}
    spec=dict(part='hair',views=[view])
    out=run(root,'locked',spec)
    c=out['candidate']
    assert c['iou_pct']==60 and c['missing_px']==c['extra_px']==100
    assert c['edges']['max_px']==5 and c['landmarks']['tip']['dx_px']==5
    assert c['regions']['nothing']['iou_pct'] is None
    assert out['change']['regressed_regions']==['left'] and out['change']['regressed_points']==['tip']
    assert out['before']['iou_pct']==100 and out['before']['edges']['mean_px']==0
    run(root,'locked',spec,False)
    view.pop('registered')
    view.pop('before')
    view['max_anchor_px']=.2
    for name,offset in [('reference',0),('candidate',5)]:
        view[name]['anchors']={k:[x+offset,y] for k,x,y in [('a',5,5),('b',55,10),('c',35,50)]}
    result=run(root,'aligned',spec)['candidate']
    assert result['iou_pct']==100 and result['edges']['max_px']==0
    assert math.isclose(result['alignment']['offset_xy'][0],-5,abs_tol=1e-6)
    view['candidate']['anchors']['c'][1]+=8
    run(root,'bad-fit',spec,False)
    view['candidate']['anchors']['c'][1]-=8
    view['candidate']['mask']='empty.png'
    run(root,'empty',spec,False)
    view['candidate']['mask']='dark.png'
    view['ignore']='ref.png'
    run(root,'ignored',spec,False)
print('Comparison tests passed')
