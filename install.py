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
V202 = {
    "dream-blender-anime-character": "b6cda2fb133e7027dd2ed7a2233140e3ca28b448146fc7a3fbac84559f3808bc",
    "dream-blender-anime-geometry": "b7f47fcf0bb91fc72b6385e739fe97b4484a9cae7bf508b47f9d19316ff2c771",
    "dream-blender-anime-hair": "a980e348f362ae0c426ab40e63006392a3c390df7a04bbfaa93aea0ed1142fa7",
    "dream-blender-anime-head": "df24e2cb2050fc1a20f0b641d767a7539d6c2e9ae949867fe9c9c6dae3f1effc",
    "dream-blender-anime-review": "a86587aade473738d2b51e9b707328679bbf9218753ac7b7fba3550ae7d8d457",
    "dream-blender-anime-rig": "4f971c90499433ebc700c2eaca997493adb6a718cbef3fa251b47b5883da555f",
    "dream-blender-anime-ue": "53b453fc96504a19ecdfed537bd0e419cf5fdaae295425b0b833ecc4234a8006"
}

# Additional unmodified skill trees from prior offline bundles.
BUNDLES = {
    "dream-blender-anime-animation": [
        "2ade5688bb3148f290bed8ffb285df4e343e429737db311b735978a76fe7ffa4"
    ],
    "dream-blender-anime-character": [
        "5433170a9a9fb2c73791bdef216b4448c81855166cbd1907d96bad93c9fbe4bf",
        "6378596cd0380259526e7c765eba336d8284babb7ccd0578bdf9134f84f8fc74"
    ],
    "dream-blender-anime-correctives": [
        "82ca4aa5d808f38765e9e389b3e2f0f8e237209c659d313692bf8b3f32e1a080"
    ],
    "dream-blender-anime-delivery": [
        "3b0005fe58e32669489706cda447f58bb6242f9f505bd7db03d1bee9bce5c0ac"
    ],
    "dream-blender-anime-expression": [
        "b3863450001ad0f3df622cc9ca56bbeb32b49ede09ef1b741f96c0f6204a7859",
        "7476633c8dc3454c2811e09aa576ee7c1f2ae4d27523fffe13f83d7d23e9f5ca"
    ],
    "dream-blender-anime-geometry": [
        "f09aa58e6e41d2aebd77bbaf35c6c0520a7a217442443ff72fa5150187bae796",
        "c68ce03c60b3124314d580684c366dc001470820a44ea0b21bc02477120719ce"
    ],
    "dream-blender-anime-head": [
        "a808f35d66660792e31edefb1bd7e449bbfbb69915c7f8147781961d62ec0a72",
        "0fee498bdc9e78ca8814b8033a9468ad181e0499d1d6b75dd06be11f175d996f"
    ],
    "dream-blender-anime-rig": [
        "d83b96453c55b29efc3c3ee48f63012a4a554cbaab6d480fd38aec5e1a195db6"
    ],
    "dream-blender-anime-ue": [
        "dd9ea32b1283b1f927a8394eb0d1021da667aec655a802f2d4e00aa9419b2115",
        "50bca9b38becc429da9c030b08d931edcd8366b5b43ad27493f0b0273447df07"
    ]
}

def known(folder):
    past = tuple(v.get(folder.name) for v in (V1, PREVIOUS, PREVIOUS_PATCH, V202))
    return past + tuple(BUNDLES.get(folder.name, ()))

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
    if len(srcs)!=23 or any(not (p/'SKILL.md').is_file() for p in srcs):
        raise SystemExit('incomplete bundle')
    for name in ('correctives','expression'):
        if not (ROOT/'skills'/('dream-blender-anime-'+name)/'scripts'/(name+'.py')).is_file():
            raise SystemExit('missing measurement script '+name)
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
            if a.upgrade and fingerprint(target) in known(folder):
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
                    if fingerprint(target) not in known(folder):raise RuntimeError('target changed')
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
