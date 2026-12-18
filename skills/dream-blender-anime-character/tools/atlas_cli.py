"""Generate the optional Atlas reference without fetching assets or plugins."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def main(binary):
    p = argparse.ArgumentParser(prog='dream.py atlas', description=__doc__)
    p.add_argument('--out', type=Path, required=True, help='new directory')
    p.add_argument('--blender')
    p.add_argument('--no-views', action='store_true', help='skip the GPU-dependent gallery')
    p.add_argument('--retopo', action='store_true', help='execute trusted quad-retopology scripts')
    p.add_argument('--skill-dir', type=Path, help='explicit quad-retopology path')
    a = p.parse_args(sys.argv[2:])
    if a.skill_dir and not a.retopo:
        p.error('--skill-dir requires --retopo')
    folder = HERE.parents[1] / 'dream-blender-anime-body'
    cli = [sys.executable, '-B', str(HERE / 'dream.py'), 'retopo']
    if a.skill_dir:
        cli += ['--skill-dir', str(a.skill_dir)]
    if a.retopo:
        subprocess.run([*cli, '--check'], check=True)
    exe = binary(a.blender)
    if a.out.exists():
        p.error('choose a new directory')
    dest = a.out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    source = dest / 'Atlas.blend'
    pose = dest / 'Atlas_Pose.blend'

    def launch(script, argument, scene=None):
        cmd = [exe, '--background', '--factory-startup', '--disable-autoexec']
        if scene:
            cmd.append(str(scene))
        cmd += ['--threads', '4', '--python-exit-code', '9', '--python',
                str(folder / 'scripts' / script), '--', str(argument)]
        subprocess.run(cmd, check=True)

    launch('atlas.py', source)
    launch('atlas_review.py', 'data' if a.no_views else 'views', source)
    launch('atlas_review.py', 'pose', pose)
    report = json.loads((dest / 'audit.json').read_text(encoding='utf-8'))
    if report['frames'] != 129 or report['control_candidates'] or any(report['subdivision_1_candidates'].values()):
        raise SystemExit('Inspect audit.json for missing frames or intersection candidates')
    if not a.no_views:
        shutil.copyfile(folder / 'assets' / 'atlas.html', dest / 'index.html')
    if a.retopo:
        subprocess.run([*cli, '--input', str(source), '--mesh', 'Body', '--groups', 'LOOP_*',
                        '--blender', exe, '--out', str(dest / 'Topology'), '--metrics'], check=True)
    print('Atlas:', dest)
