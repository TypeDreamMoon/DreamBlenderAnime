"""Host side of the optional animation workflow. Never import bpy here."""
import argparse
import math
import json
import subprocess
import sys
from pathlib import Path

ACTIONS = ('weights', 'motion', 'secondary', 'skeletal-fbx')


def launch(binary):
    mode = sys.argv[1]
    p = argparse.ArgumentParser(prog='dream.py '+mode, description='Stock Blender / active scene and current animation stack')
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True, help='new directory')
    p.add_argument('--blender')
    p.add_argument('--armature', required=True)
    p.add_argument('--mesh', nargs='+', default=[], help='exact object names')
    if mode in ('weights', 'skeletal-fbx'):
        p.add_argument('--limit', type=int, default=4)
    if mode == 'weights':
        p.add_argument('--normalize', action='store_true', help='write a new blend for explicitly named meshes')
    else:
        p.add_argument('--root', required=True)
        p.add_argument('--clip', help='select one compatible single-slot rig Action')
        p.add_argument('--companion', nargs=2, action='append', default=[], metavar=('OBJECT','ACTION'))
        p.add_argument('--range', type=int, nargs=2, metavar=('FIRST', 'LAST'), help='inclusive, default active Action')
        if mode != 'skeletal-fbx':
            p.add_argument('--contact', nargs=3, action='append', default=[], metavar=('BONE', 'FIRST', 'LAST'))
            p.add_argument('--sole', nargs=3, action='append', default=[], metavar=('MESH', 'FIRST', 'LAST'))
            p.add_argument('--ground', type=float, nargs=2, metavar=('Z', 'EPS'),
                           help='measure ground contact of each --sole in world units')
            p.add_argument('--track', nargs='+', default=[], required=mode == 'secondary', help='secondary bones to measure')
        if mode == 'motion':
            p.add_argument('--speed-xy', nargs=2, type=float, metavar=('VX', 'VY'),
                           help='predict support drift at this world velocity in Blender units/s')
        if mode == 'secondary':
            p.add_argument('--lag', type=int, help='author a copy with this many frames of rotational delay')
            p.add_argument('--gain', type=float, default=0.35, help='fraction of parent rotation difference')
    a = p.parse_args(sys.argv[2:])
    if not a.input.is_file() or a.input.suffix.lower() != '.blend':
        p.error('provide a saved blend')
    if len(set(a.mesh)) != len(a.mesh) or getattr(a, 'limit', 1) < 1:
        p.error('mesh names must be unique and limit positive')
    if getattr(a, 'normalize', False) and not a.mesh:
        p.error('provide explicit --mesh targets for normalization')
    if mode == 'secondary' and (not 0 < a.gain <= 1 or (a.lag is not None and a.lag < 1)):
        p.error('gain must be in (0,1] and lag positive')
    if getattr(a, 'ground', None):
        if not a.sole or not all(map(math.isfinite, a.ground)) or a.ground[1] < 0:
            p.error('provide --sole and finite Z with non-negative EPS')
    if getattr(a, 'speed_xy', None) is not None:
        if not (a.sole or a.contact) or not all(map(math.isfinite, a.speed_xy)):
            p.error('provide --sole or --contact and a finite --speed-xy')
    a.input = a.input.resolve()
    a.out = a.out.resolve()
    exe = binary(a.blender)
    a.out.mkdir(parents=True, exist_ok=False)
    worker = Path(__file__).with_name('motion_worker.py')

    def run(task, scene=None):
        job = dict(vars(a), mode=mode, task=task)
        cmd = [exe, '--background', '--factory-startup', '--disable-autoexec']
        if scene:
            cmd.append(str(scene))
        cmd += ['--threads', '4', '--python-exit-code', '9', '-P', str(worker), '--',
                json.dumps(job, default=str)]
        subprocess.run(cmd, check=True)
        report = json.loads((a.out/(task+'.json')).read_text(encoding='utf-8'))
        if report.get('failures'):
            raise SystemExit('Check '+str(a.out/(task+'.json'))+' '+str(report['failures'][:5]))
        return report

    report = run(mode, a.input)
    if mode == 'skeletal-fbx':
        run('readback')
    elif report.get('copy'):
        run('reopened', a.out/report['copy'])
    print('Results:', a.out)
