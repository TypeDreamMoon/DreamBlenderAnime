"""Exercise the bundled face, a derivative and failure paths without editing sources."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--blender', required=True, type=Path)
p.add_argument('--skills', type=Path, default=ROOT/'skills')
args = p.parse_args()
skills = args.skills.resolve()
tools = skills/'dream-blender-anime-character/tools'
sys.path.insert(0,str(tools))
from stages import check_identity

source = skills/'dream-blender-anime-head/assets/Rin_Face.blend'


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def run(out,*params,ok=True):
    command = [sys.executable,'-B','-X','utf8',str(tools/'dream.py'),'face-base',
               '--blender',str(args.blender.resolve()),'--out',str(out), *map(str,params)]
    r = subprocess.run(command, capture_output=True, encoding='utf8',errors='replace')
    if (r.returncode==0)!=ok:
        raise AssertionError((command,r.stdout[-800:],r.stderr[-800:]))
    if ok:
        return json.loads((out/'face-base.json').read_text(encoding='utf8'))


(ROOT/'.tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
    root = Path(tmp)
    src_hash = sha(source)
    for key,value in [('unknown','0.5'),('eye_size','inf'),('eye_height','0'),('chin_length','-2')]:
        run(root/'invalid','--set',key,value,ok=False)
        assert not (root/'invalid').exists()
    copy = root/'unmodified.blend'
    shutil.copyfile(source,copy)
    run(root/'same','--input',copy,ok=False)
    assert not (root/'same/face-base.json').exists()
    out = root/'试捏 A'
    first = run(out,'--set','eye_height','-.3','--set','DV_face_width','.22','--set','chin_length','-.2')
    candidate = out/'Face.blend'
    assert first['base_sha256']==src_hash and first['model_sha256']==sha(candidate)!=src_hash
    assert first['relative_delta']>0 and len(first['controls'])==5
    assert all(m['reset']<1e-5 and m['response']>1e-5 for m in first['controls'].values())
    run(out,'--set','eye_height','.2',ok=False)
    assert sha(candidate)==first['model_sha256']
    again = run(root/'reopen','--input',candidate)
    assert again['sliders']==first['sliders'] and again['relative_delta']==first['relative_delta']
    # Test vertices are arbitrary on this pinned fixture, not a character preset.
    plan = root/'local.json'
    move = dict(vertices=[80],world_delta=[.1,.0002,.1],rings=2)
    region = dict(protect=[81],lock_axes='XZ',moves=[move])
    job = dict(model_sha256=sha(candidate),key='Cheek.Test',max_move=.0004,objects={'Rin.Head':region})
    def adjust(label, ok):
        plan.write_text(json.dumps(job),encoding='utf8')
        r = subprocess.run([sys.executable,'-B','-X','utf8',str(tools/'dream.py'),'face-adjust',
                            '--input',str(candidate),'--plan',str(plan),'--out',str(root/label),
                            '--blender',str(args.blender.resolve())],capture_output=True,encoding='utf8',errors='replace')
        if (r.returncode==0)!=ok:
            raise AssertionError((r.stdout[-800:],r.stderr[:1200]))
    adjust('shared',False)
    region['shared_with']=['.Rin.Head.Input']
    adjust('cheek',True)
    change = json.loads((root/'cheek/adjustment.json').read_text(encoding='utf8'))
    assert 1<change['objects']['Rin.Head']['moved']<100
    assert abs(change['objects']['Rin.Head']['max_world_move']-.0002)<1e-6
    assert sha(candidate)==first['model_sha256']==change['source_sha256']
    result=run(root/'checked','--input',root/'cheek/Face.blend')
    assert result['model_sha256']==change['model_sha256'] and result['sliders']==first['sliders']
    adjust('cheek',False)
    region['protect']=[80]
    adjust('protected',False)
    region.update(protect=[],lock_axes='',moves=[dict(vertices=[80],normal=-.0002)])
    adjust('normal',True)
    region['moves']=[dict(vertices=[80],normal=.0003)]*2
    adjust('excess',False)
    region['moves']=[move]
    region['lock_axes']='XZ'
    job['model_sha256']='stale'
    adjust('stale',False)
    # Exercise the production gate with a real candidate and a synthetic board.
    board = root/'board.png'
    board.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
    record = {'开工选择':{'面部起点':'凛母版捏改'},
              '面部':{'主设同屏对照':board.name,'对原设的偏差':'留出侧面',
                    '地标采集方法':'当前帧独立标记','捏改回读':'reopen/face-base.json'}}
    def verify(checksum):
        files={'面部工程':checksum,'角色主设':'separate'}
        check_identity(root,record,set(),set(),files)
        assert files['捏改回读']==sha(root/'reopen/face-base.json')
    verify(sha(candidate))
    for error in ('changed-model','no-report','no-board'):
        if error=='no-report':
            record['面部']['捏改回读']=''
        if error=='no-board':
            record['面部']['捏改回读']='reopen/face-base.json'
            record['面部']['主设同屏对照']=''
        try:
            verify('changed' if error=='changed-model' else sha(candidate))
        except ValueError:
            continue
        raise AssertionError(error)
    assert sha(source)==src_hash
print('Face-base study, unchanged-copy refusal, no-overwrite and reopen passed')
