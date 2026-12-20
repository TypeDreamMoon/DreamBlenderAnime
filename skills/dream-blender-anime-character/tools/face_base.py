"""Make a non-destructive Rin face study or verify a saved derivative."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / 'dream-blender-anime-head' / 'assets' / 'Rin_Face.blend'
SLIDERS = ('eye_size','eye_height','eye_spacing','eye_tilt','brow_height',
           'nose_height','nose_size','mouth_width','mouth_height','face_width',
           'jaw_width','chin_length')


def main(args):
    from prepare import compatible
    p = argparse.ArgumentParser(prog='dream.py face-base', description=__doc__)
    p.add_argument('--out', type=Path, required=True, help='new study directory')
    p.add_argument('--blender')
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--set', dest='settings', nargs=2, action='append', metavar=('KEY','VALUE'),
                      help='repeat for each DV_ slider, -1 to 1: ' + ', '.join(SLIDERS))
    mode.add_argument('--input', type=Path, help='verify an already edited neutral copy without saving it')
    a = p.parse_args(args)
    if not SOURCE.is_file():
        p.error('Install the companion head skill with its Rin_Face.blend')
    out = a.out.resolve()
    if out.exists() or a.out.is_symlink():
        p.error('Choose a new output directory')
    edits = {}
    for key, raw in a.settings or ():
        key = key.removeprefix('DV_')
        if key not in SLIDERS or key in edits:
            p.error(f'Unknown or duplicate slider {key}')
        try:
            value = float(raw)
        except ValueError:
            p.error(f'Invalid slider value {raw}')
        if not -1 <= value <= 1:
            p.error(f'{key} outside -1..1')
        edits[key] = value
    source = a.input.resolve() if a.input else SOURCE
    if a.input:
        if not source.is_file() or source.suffix.lower() != '.blend' or source.samefile(SOURCE):
            p.error('Use a saved, edited .blend copy')
    elif not any(edits.values()):
        p.error('Choose at least one non-zero shape adjustment based on the target')
    exe = compatible(a.blender)
    out.mkdir(parents=True)
    subprocess.run([exe, '-b', '--factory-startup', '--disable-autoexec', '--threads', '4',
                    '--python-exit-code', '9', '-P', str(Path(__file__).resolve()), '--',
                    str(out), str(source), json.dumps(edits)], check=True)
    report = json.loads((out/'face-base.json').read_text(encoding='utf8'))
    print('Neutral shape change (relative to face width):',report['relative_delta'])
    print('Check mouth clearance and compare with the original art:', out/'face-base.json')


def worker(out, source, edits):
    import bpy
    import numpy as np
    sys.dont_write_bytecode = True
    sys.path.insert(0,str(HERE))
    from inputs import digest
    from study_bases import coords

    if not bpy.app.background or bpy.app.version < (5,2,0) or bpy.data.filepath:
        raise RuntimeError('Use a fresh Blender 5.2+ background process')
    base_hash = digest(SOURCE)

    def open_copy(path):
        bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
        if Path(bpy.data.filepath).resolve()!=path.resolve():
            raise ValueError('Wrong source')
        obj = bpy.data.objects['Rin.Head']
        ctrl = bpy.data.objects['RinFace']
        rig = bpy.data.objects['RinRig']
        if any(x.animation_data and (x.animation_data.action or x.animation_data.nla_tracks)
               for x in (obj,ctrl,rig,obj.data.shape_keys)):
            raise ValueError('Use a neutral study without an active animation stack')
        if any(abs(ctrl.get(k,0))>1e-6 for k in ('eyeBlinkLeft','eyeBlinkRight','jawOpen','mouthSmileLeft','mouthSmileRight')):
            raise ValueError('Restore neutral expression before checking identity')
        return obj, ctrl

    def structure(obj):
        mesh = obj.data
        keys = mesh.shape_keys.key_blocks
        return (len(mesh.vertices), tuple(tuple(f.vertices) for f in mesh.polygons),
                {k.name:k.relative_key.name for k in keys}, set(mesh.uv_layers.keys()))

    original,_ = open_copy(SOURCE)
    baseline = coords(original)
    parts = {name:structure(bpy.data.objects[name]) for name in ('Rin.Head','Rin.HeadBack')}
    if edits:
        for name,value in edits.items():
            key = original.data.shape_keys.key_blocks['DV_'+name]
            if key.mute or not key.slider_min <= value <= key.slider_max:
                raise ValueError('Unavailable slider '+name)
            key.value = value
        bpy.context.view_layer.update()
        source = out/'Face.blend'
        if source.exists() or bpy.ops.wm.save_as_mainfile(filepath=str(source),compress=True,
                                                          copy=True,relative_remap=False) != {'FINISHED'}:
            raise RuntimeError('Could not save a new face study')

    candidate_hash = digest(source)
    obj,ctrl = open_copy(source)
    for name,(count,faces,keys,uv) in parts.items():
        n,f,k,layers = structure(bpy.data.objects[name])
        if n!=count or faces!=f or not keys.items()<=k.items() or not uv<=layers:
            raise ValueError(f'{name}: base layout, relative keys or UV layers changed')
    for owner in (*bpy.data.objects,*bpy.data.shape_keys):
        if owner.animation_data and any(not f.driver.is_valid for f in owner.animation_data.drivers):
            raise ValueError(f'{owner.name}: invalid driver')
    rest = coords(obj)
    if rest.shape!=baseline.shape:
        raise ValueError('Use the neutral control mesh before subdivision or export')
    # Compare shape after removing translation, rotation and uniform scale.
    def centered(x):
        v=x-x.mean(axis=0)
        return v / np.linalg.norm(v)
    a,b = centered(baseline), centered(rest)
    u,_,vt = np.linalg.svd(a.T@b)
    if np.linalg.det(u@vt)<0:
        raise ValueError('Reflected face, check axes')
    delta = float(np.linalg.norm(a@u@vt-b,axis=1).max()/np.ptp(a[:,0]))
    if not math.isfinite(delta) or delta<1e-5:
        raise ValueError('No measurable neutral face change beyond rigid placement and uniform scaling')
    width = np.ptp(rest,axis=0).max()
    controls = {}
    for name in ('eyeBlinkLeft','eyeBlinkRight','jawOpen','mouthSmileLeft','mouthSmileRight'):
        old = ctrl[name]
        ctrl[name] = .7
        ctrl.update_tag()
        motion = np.linalg.norm(coords(obj)-rest,axis=1).max()/width
        ctrl[name] = old
        ctrl.update_tag()
        reset = np.linalg.norm(coords(obj)-rest,axis=1).max()/width
        if not (1e-5 < motion < math.inf and 0 <= reset < 1e-5):
            raise ValueError(f'{name} response or reset failed')
        controls[name] = dict(response=float(motion),reset=float(reset))
    if digest(SOURCE)!=base_hash or digest(source)!=candidate_hash:
        raise RuntimeError('Input changed while checking')
    report = dict(schema='dream-face-base/1',base_sha256=base_hash,model_sha256=candidate_hash,
                  blender=bpy.app.version_string,relative_delta=delta,controls=controls,
                  sliders={k:obj.data.shape_keys.key_blocks['DV_'+k].value for k in SLIDERS})
    with (out/'face-base.json').open('x',encoding='utf8') as f:
        json.dump(report,f,indent=2,allow_nan=False)


if __name__=='__main__':
    folder, scene, options = sys.argv[sys.argv.index('--')+1:]
    worker(Path(folder),Path(scene),json.loads(options))
