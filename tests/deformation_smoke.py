"""Exercise installed and standalone deformation probes with stock Blender."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run_tests():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--blender', type=Path, required=True)
    a = p.parse_args()
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    blender = a.blender.resolve()
    env = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1',
               CODEX_HOME=str(out/'home'), BLENDER_BIN=str(blender))
    skills = out/'home/skills'
    cli = skills/'dream-blender-anime-character/tools/dream.py'
    scene = out/'test.blend'

    def run(*cmd, error=None):
        result = subprocess.run(list(map(str, cmd)), cwd=out, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = result.stdout.decode('utf-8', 'replace')
        if (result.returncode != 0) != bool(error) or (error and error not in log):
            raise RuntimeError(str(cmd)+'\n'+log[-2600:])

    def check(mode, name, *opts, error=None, standalone=False):
        args = ('--out', name, '--range', 1, 5, *opts)
        if standalone:
            script = skills/('dream-blender-anime-'+mode)/'scripts'/(mode+'.py')
            run(blender, '-b', '--factory-startup', '--disable-autoexec', scene, '-t', 4,
                '--python-exit-code', 9, '-P', script, '--', *args, error=error)
        else:
            run(sys.executable, cli, mode, '--input', scene, *args, error=error)
        print('OK', name, flush=True)
        if not error:
            return json.loads((out/name/(mode+'.json')).read_text(encoding='utf-8'))

    def near(x, y):
        assert abs(x-y) < 1e-5, (x, y)

    run(sys.executable, ROOT/'install.py')
    run(blender, '-b', '--factory-startup', '--disable-autoexec', '-t', 4,
        '--python-exit-code', 9, '-P', ROOT/'tests/deformation_fixture.py', '--', scene)
    saved = hashlib.sha256(scene.read_bytes()).digest()
    body = ('--mesh', 'Body', '--armature', 'Rig', '--section', 'joint', .5)
    report = check('correctives', 'bend', *body, '--section', 'outside', .5)
    good, outside = report['sections']
    assert not good['review_frames'], good
    for row, thickness in zip(good['samples'], [1, .8, .6, .8, 1], strict=True):
        near(row['width_x'], 4)
        near(row['thickness_z'], thickness)
        near(row['parent_axis_deg'], math.degrees(2*(1-thickness)))
        assert row['area_estimate'] > 0
    bad = outside['samples'][0]
    assert bad['area_estimate'] is None and bad['width_x'] is None
    assert all(bad['issues'][name] for name in ('missed', 'inward_or_grazing', 'additional_hits'))
    clipped = check('correctives', 'limit', *body, '--radius', 1, standalone=True)
    row = clipped['sections'][0]['samples'][0]
    assert row['width_x'] is None and row['issues']['too_far']
    near(row['thickness_z'], 1)
    check('correctives', 'bend', *body, error='new output directory')
    check('correctives', 'invalid', *body, '--rays', 7, error='invalid range or ray count')
    props = ('--object', 'Control', '--source', 'props', '--channels', 'Smile', 'Blink', 'Still')
    report = check('expression', 'controls', *props, '--pair', 'Smile', 'Blink', '--pair', 'Smile', 'Still',
                   '--mesh', 'Face', '--distance', 'lips', 0, 1, '--compare', 'Linear')
    smile, still = report['pairs']
    assert smile['lag_frames'] == 1 and smile['overlap_frames'] == [4]
    assert still['lag_frames'] is None and not still['overlap_frames']
    for row, value in zip(report['samples'], [0, .5, 1., .5, 0], strict=True):
        near(row['distances']['lips'], 2+value**2)
        near(row['comparison']['maximum'], value-value**2)
        near(row['comparison']['rms'], (value-value**2)/math.sqrt(3))
    keys = check('expression', 'keys', '--object', 'Face', '--channels', 'Smile', standalone=True)
    near(keys['samples'][1]['values']['Smile'], .25)
    check('expression', 'bad-pair', *props, '--pair', 'Smile', 'Jaw', error='distinct selected channels')
    check('expression', 'wrong', *props, '--mesh', 'Face', '--compare', 'Body', error='comparison vertex count')
    assert hashlib.sha256(scene.read_bytes()).digest() == saved
    print('DEFORMATION CHECKS PASSED')


if __name__ == '__main__':
    run_tests()
