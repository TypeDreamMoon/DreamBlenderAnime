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
