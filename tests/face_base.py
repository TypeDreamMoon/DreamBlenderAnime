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
    assert sha(source)==src_hash
print('Face-base study, unchanged-copy refusal, no-overwrite and reopen passed')
