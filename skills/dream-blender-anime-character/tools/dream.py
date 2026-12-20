"""Run in Python 3.10+. All geometry and rendering happens in a fresh Blender process."""
import os, sys, json, subprocess, argparse, shutil
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXAMPLES=HERE.parent/'examples'
STYLES=('sailor','cardigan','utility','trench')
def binary(given):
    exe=given or os.getenv('BLENDER_BIN') or shutil.which('blender')
    if not exe:
        candidates=[Path('/Applications/Blender.app/Contents/MacOS/Blender')]
        if os.name=='nt':
            roots=[Path(os.environ[k]) for k in ('ProgramW6432','ProgramFiles') if k in os.environ]
            # Check standard install directories on local fixed volumes, including non-system drives.
            import ctypes,string,re
            get_type=ctypes.windll.kernel32.GetDriveTypeW
            get_type.argtypes=[ctypes.c_wchar_p]
            roots+=[Path(letter+':/Program Files') for letter in string.ascii_uppercase
                    if get_type(letter+':'+chr(92))==3]
            def version(path):
                return tuple(map(int,re.findall(r'\d+',path.parent.name)))
            for root in dict.fromkeys(roots):
                candidates+=sorted((root/'Blender Foundation').glob('Blender [0-9]*/blender.exe'),key=version,reverse=True)
        exe=next((p for p in candidates if p.is_file()),None)
    if not exe or not Path(exe).is_file():
        raise SystemExit('Blender not found. Set BLENDER_BIN or pass --blender <executable>.')
    return str(Path(exe).absolute())

MEASUREMENTS = ('correctives', 'expression', 'wardrobe-check', 'wardrobe-motion')


def measure(mode):
    """Reuse each standalone Blender script's parser for host help and validation."""
    import runpy
    worker = (HERE/(mode.replace('-', '_')+'.py') if mode.startswith('wardrobe-') else
              HERE.parents[1]/('dream-blender-anime-'+mode)/'scripts'/(mode+'.py'))
    host = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    host.add_argument('--blender')
    host.add_argument('--input', type=Path)
    launch, options = host.parse_known_args(sys.argv[2:])
    p = runpy.run_path(str(worker))['parser']()
    p.prog = 'dream.py '+mode+' --input FILE.blend [--blender EXE]'
    job = p.parse_args(options)
    if not launch.input or not launch.input.is_file() or launch.input.suffix.lower() != '.blend':
        p.error('provide a saved blend')
    if job.out.exists():
        p.error('provide a new output directory')
    subprocess.run([binary(launch.blender), '--background', '--factory-startup', '--disable-autoexec',
                    str(launch.input.resolve()), '--threads', '4', '--python-exit-code', '9',
                    '-P', str(worker), '--', *options], check=True)
    if not (job.out/(mode+'.json')).is_file():
        raise SystemExit('missing measurement report')


def main():
    p=argparse.ArgumentParser(description='Dream • Blender anime character workshop')
    sys.path.insert(0,str(HERE))
    if sys.argv[1:2] == ['hair-fit']:
        from hair_fit import main as fit
        return fit(sys.argv[2:],binary)
    if sys.argv[1:2] == ['hair-preserve']:
        from hair_preserve import main as preserve
        return preserve(sys.argv[2:],binary)
    if sys.argv[1:2] == ['hair-sections']:
        from hair_sections import main as sections
        return sections(sys.argv[2:],binary)
    if sys.argv[1:2] == ['face-adjust']:
        from face_adjust import main as face_adjust
        return face_adjust(sys.argv[2:],binary)
    if sys.argv[1:2] == ['face-base']:
        from face_base import main as face_base
        return face_base(sys.argv[2:])
    if sys.argv[1:2] == ['compare']:
        from compare import main as compare
        return compare(sys.argv[2:])
    if sys.argv[1:2] == ['stage']:
        from stages import main as stage
        return stage(sys.argv[2:])
    if sys.argv[1:2] == ['prepare']:
        from prepare import main as prepare
        return prepare()
    if sys.argv[1:2] == ['retopo']:
        from retopo import main as retopo
        return retopo(binary)
    if sys.argv[1:2] == ['inputs']:
        from inputs import main as check_inputs
        return check_inputs(sys.argv[2:])
    from motion import ACTIONS, launch
    if len(sys.argv)>1 and sys.argv[1] in ACTIONS:
        return launch(binary)
    if len(sys.argv)>1 and sys.argv[1] in MEASUREMENTS:
        return measure(sys.argv[1])
    p.add_argument('action',choices=('inputs','retopo','prepare','stage','face-base','face-adjust','hair-sections','hair-preserve','hair-fit','compare','doctor','demo','outfit','audit','export',*ACTIONS,*MEASUREMENTS))
    p.add_argument('--blender',help='path to stock blender executable')
    p.add_argument('--out',type=Path,help='new or empty output folder')
    p.add_argument('--input',type=Path,help='Y-up OBJ or saved .blend')
    p.add_argument('--body',help='exact name of one evaluated A-pose body mesh in .blend')
    p.add_argument('--axis',choices=['Y','Z'],default='Y',help='OBJ up axis, front +Z or -Y')
    p.add_argument('--style',choices=STYLES)
    p.add_argument('--config',type=Path,help='JSON settings, see examples')
    p.add_argument('--outfit-only',action='store_true',help='export only drafted garment groups')
    p.add_argument('--format',choices=['glb','fbx'],default='glb')
    p.add_argument('--views',choices=['none','front','all'],default='all')
    p.add_argument('--size',type=int,default=900,help='pixel height')
    p.add_argument('--overlaps',action='store_true',help='per-object positive-area UV overlap scan')
    p.add_argument('--pair',nargs=2,action='append',default=[],help='check evaluated object pair for contact')
    a=p.parse_args()
    if a.outfit_only and a.action!='export':p.error('--outfit-only needs export')
    if not 128<=a.size<=4096:p.error('size should be between 128 and 4096')
    if a.action not in ('doctor','demo'):
        if not a.input or not a.input.is_file():p.error('provide an existing --input')
        a.input=a.input.resolve()
        if a.input.suffix.lower() not in (('.blend','.obj') if a.action=='outfit' else ('.blend',)):p.error('unexpected input extension')
        if a.action=='outfit' and a.input.suffix.lower()=='.blend' and not a.body:p.error('name the --body mesh explicitly')
    elif a.input:p.error('unexpected input')
    cfg=json.loads((EXAMPLES/'base.json').read_text(encoding='utf-8-sig'))
    if a.config:
        custom=json.loads(a.config.read_text(encoding='utf-8-sig'))
        if not isinstance(custom,dict) or custom.keys()-cfg.keys():p.error('unsupported config fields')
        cfg.update(custom)
    if cfg['shoulder_shape'] not in ('auto','tailored','soft'):p.error('unknown shoulder_shape')
    if a.style:cfg['style']=a.style
    if cfg['style'] not in STYLES:p.error('unknown style')
    for k,v in cfg.items():
        if k.endswith('_color') and (not isinstance(v,str) or len(v)!=6 or any(c not in '0123456789abcdefABCDEF' for c in v)):
            p.error(k+' requires six hex digits')
    for k,lo,hi in [('ease_mm',2,30),('length',.7,1.25),('hair_length',.5,1.15),('eye_scale',.76,1.16),('hem_flare',.8,1.4)]:
        if not isinstance(cfg[k],(int,float)) or not lo<=cfg[k]<=hi:p.error(f'{k} outside {lo}..{hi}')
    exe=binary(a.blender)
    def run(job,path=None):
        cmd=[exe,'--background','--factory-startup','--disable-autoexec']
        if path:cmd.append(str(path))
        cmd+=['--threads','4','--python-exit-code','9','--python',str(HERE/'studio.py'),'--',json.dumps(job,ensure_ascii=True,default=str)]
        subprocess.run(cmd,check=True)
    if a.action=='doctor':
        run({'action':'doctor'})
        print("Game character? Use dream.py prepare --project ROOT --name NAME --out Hero/start "
              "to check standards and open the 5.2 bases. Doctor alone does not do this.")
        return
    if not a.out:p.error('provide --out')
    a.out=a.out.resolve()
    if a.out.exists() and (not a.out.is_dir() or any(a.out.iterdir())):p.error('refusing to mix or overwrite existing results')
    a.out.mkdir(parents=True,exist_ok=True)
    job={**vars(a),'settings':cfg}
    job.pop('blender')
    scene=a.input if a.input and a.input.suffix.lower()=='.blend' else None
    if a.action in ('demo','outfit'):
        run(job,scene)
        scene=a.out/'character.blend'
        if not scene.is_file():raise SystemExit('missing output scene')
        job.update(action='audit',expected=True)
    run(job,scene)
    for f in ['audit.json']+(['character.'+a.format] if a.action=='export' else []):
        if not (a.out/f).stat().st_size:raise SystemExit('empty output '+f)
    print('Results:',a.out)
if __name__=='__main__':main()
