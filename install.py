"""Offline, user-local, additive installer for the Dream bundle."""
from pathlib import Path
import argparse, os, shutil, hashlib, tempfile
ROOT=Path(__file__).resolve().parent
def files(path):
    return {p.relative_to(path):hashlib.sha256(p.read_bytes()).digest()
            for p in path.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}

# V1 fingerprints cover names and content, normalizing line endings only.
V1 = {
  "dream-blender-anime-accessories": "1e56579e0f62fbb9823cc696f46e8ead2494cdaf8f838b6542cbf62d44b74a76",
  "dream-blender-anime-body": "1e1248ce6ec08a03d4301164f19308a2fabb1befda1c417c380027b023a88eb8",
  "dream-blender-anime-character": "ff714ca4feceebed0020f93ab87beeecceec51ae0072da18a69a4e897e79447d",
  "dream-blender-anime-clothing": "d4fe59e974de7bdc078e38a1d4171149d2113b6e045a93f0f5587f03706bf524",
  "dream-blender-anime-delivery": "ebb2365c3887daaf0fa8db28bc0edfcc7c3329793195c488c567336e000cbcad",
  "dream-blender-anime-geometry": "e88181a0e3d598008fc14076e09c239b5c46c6fb18a4d3d3c80898e3abf4ee33",
  "dream-blender-anime-hair": "9c991021157e178d6a0a418b269dc694134e9f3afef1e30c30e61592e80e3568",
  "dream-blender-anime-head": "a7609bb136e5122fb86424e99430be31d9c838a53bf15f6344496339e7427937",
  "dream-blender-anime-material": "dd2cff5b3d4759704d36b38768b4d3f34529f6609e438cba0862832fb8acb685",
  "dream-blender-anime-reference": "49110e7a1680bf116a2570d138ad6034d31f7e13e4973436ffe2db19ca460042",
  "dream-blender-anime-review": "d4a55bfad42086581a5c23b0011d33d61b385ed94119e19624977a0f41225363",
  "dream-blender-anime-rig": "0076b71abbaced75a5d22a2734f462bd502d4a5eaeb43f5619cba58b6d01b6a4",
  "dream-blender-anime-ue": "f5539a2f07feaa94b270cd5dbfe00f308ee0947c28d0b3fab5c5d1a3577c1d07",
  "dream-blender-anime-uv": "744e0d50c47f15cde266d06392e54458499a85c5eed9355e04865e3e23d8b877"
}
PREVIOUS = {'dream-blender-anime-character': 'dc95c5bd0cbaa0a950e6c45de864f4c88117bd39b51a615696c46aecb064a13b'}
PREVIOUS_PATCH = {'dream-blender-anime-character': 'a2575739a416336dc7dea35691a5becf6913a952e4d92e6dc4100cdec328fba7'}
def fingerprint(p):
    stream = bytearray()
    for f in sorted(p.rglob("*"), key=lambda f:f.as_posix()):
        if f.is_file() and "__pycache__" not in f.parts and f.suffix!=".pyc":
            stream.extend(f.relative_to(p).as_posix().encode()+bytes(1))
            stream.extend(hashlib.sha256(f.read_bytes().replace(bytes([13,10]),bytes([10]))).digest())
    return hashlib.sha256(stream).hexdigest()

def install():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dest',type=Path,default=Path(os.getenv('CODEX_HOME') or Path.home()/'.codex')/'skills')
    parser.add_argument('--check',action='store_true',help='report plan without writing')
    parser.add_argument('--upgrade',action='store_true',help='upgrade only known unmodified releases, preserving the originals')
    a=parser.parse_args()
    dest=a.dest.expanduser().resolve()
    srcs=sorted((ROOT/'skills').glob('dream-blender-anime-*'))
    if len(srcs)!=18 or any(not (p/'SKILL.md').is_file() for p in srcs):
        raise SystemExit('incomplete bundle')
    todo=[]
    upgrade=set()
    for folder in srcs:
        target=dest/folder.name
        if any(p.is_symlink() for p in folder.rglob('*')) or folder.is_symlink():
            raise SystemExit('unexpected link in source tree')
        if target.is_symlink() or target.resolve()!=target or folder.resolve() in target.parents:
            raise SystemExit('invalid target '+str(target))
        if target.exists():
            if not target.is_dir() or any(p.is_symlink() or p.resolve()!=p for p in target.rglob('*')):
                raise SystemExit('unexpected target structure: '+str(target))
            if files(folder)==files(target) or fingerprint(folder)==fingerprint(target):
                continue
            if a.upgrade and fingerprint(target) in (V1.get(folder.name), PREVIOUS.get(folder.name), PREVIOUS_PATCH.get(folder.name)):
                upgrade.add(folder.name)
                todo.append(folder)
            else:
                raise SystemExit('Existing files differ. Nothing overwritten: '+str(target))
        else:todo.append(folder)
    print('Destination',dest,'new',len(todo)-len(upgrade),'upgrade',len(upgrade),'unchanged',len(srcs)-len(todo))
    if a.check or not todo:return
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.dream-stage-',dir=dest) as temp:
        for folder in todo:
            stage=Path(temp)/folder.name
            shutil.copytree(folder,stage,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            if files(stage)!=files(folder):raise RuntimeError('copy verification failed')
        if upgrade:
            backup=Path(tempfile.mkdtemp(prefix='Dream-backup-',dir=dest.parent))
            print('Backup',backup)
        changes=[]
        try:
            for folder in todo:
                target=dest/folder.name
                stage=Path(temp)/folder.name
                saved=None
                if folder.name in upgrade:
                    if fingerprint(target) not in (V1.get(folder.name), PREVIOUS.get(folder.name), PREVIOUS_PATCH.get(folder.name)):raise RuntimeError('target changed')
                    saved=backup/folder.name
                    target.rename(saved)
                elif target.exists():raise FileExistsError(folder.name)
                changes.append((target,stage,saved))
                stage.rename(target)
        except BaseException:
            for target,stage,saved in reversed(changes):
                if not stage.exists():target.rename(stage)
                if saved:saved.rename(target)
            raise
    print('Installed. Start a new session and use $dream-blender-anime-character.')
if __name__=='__main__':install()
