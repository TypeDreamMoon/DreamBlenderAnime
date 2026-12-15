"""Exercise installed tools in a new directory, including negative cases."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def apply():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    exe = args.blender.resolve()
    env = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1',
               CODEX_HOME=str(out/'home'), BLENDER_BIN=str(exe))
    cli = out/'home/skills/dream-blender-anime-character/tools/dream.py'
    scene = out/'test.blend'

    def run(*cmd, error=None):
        done = subprocess.run(list(map(str, cmd)), cwd=out, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = done.stdout.decode('utf-8', 'replace')
        if (done.returncode != 0) != bool(error) or (error and error not in log):
            raise RuntimeError(str(cmd)+'\n'+log[-2600:])
        return log

    def test(mode, name, *options, error=None):
        run(sys.executable, cli, mode, '--input', scene, '--out', name,
            '--armature', 'TestRig', *options, error=error)
        print('OK', name, flush=True)

    def read(name):
        return json.loads((out/name).read_text(encoding='utf-8'))

    def fixture(arg, *inputs):
        run(exe, '-b', '--factory-startup', '--disable-autoexec', *inputs, '-t', 4,
            '--python-exit-code', 9, '-P', ROOT/'tests/motion_fixture.py', '--', arg)

    run(sys.executable, ROOT/'install.py')
    fixture(scene)
    saved = hashlib.sha256(scene.read_bytes()).digest()
    test('weights', 'fix', '--mesh', 'Dirty', '--limit', 2, '--normalize')
    before = read('fix/weights.json')['meshes']['Dirty']
    after = read('fix/reopened.json')['meshes']['Dirty']
    assert (before['over_limit'], before['non_unit'], before['unassigned']) == (1, 2, 1)
    assert (after['over_limit'], after['non_unit'], after['locked_conflict']) == (0, 1, 1)
    assert after['sample_indices']['unassigned'] == [1]
    fixture('check', out/'fix/normalized.blend')
    test('weights', 'unsafe', '--normalize', error='explicit --mesh')
    root = ['--root', 'root']
    test('motion', 'sample', *root, '--clip', 'Step', '--contact', 'foot', 5, 13,
         '--contact', 'root', 5, 13, '--sole', 'Sole', 5, 13, '--ground', 0, .0001,
         '--speed-xy', 3, 0, '--mesh', 'Body', 'Rigid')
    report = read('sample/motion.json')
    assert report['range'] == [5, 13] and abs(report['root_distance']-.8) < 1e-5
    assert abs(report['duration_s']-8/30)<1e-6 and abs(report['root_speed_xy']-3)<1e-5
    assert report['playback_range'] != report['range']
    assert report['soles'][0]['predicted_drift_xy']['value'] < 1e-5
    assert report['soles'][0]['peak_ground_error']['value'] < 1e-5
    test('motion', 'stationary', *root, '--clip', 'InPlace', '--contact', 'foot', 6, 11,
         '--sole', 'Sole', 6, 11, '--speed-xy', 3, 0)
    still = read('stationary/motion.json')
    assert still['root_speed_xy'] < 1e-6
    for row in (still['soles'][0], still['contacts'][0]):
        assert abs(row['drift_xy']['value']-.5) < 1e-5
        assert row['predicted_drift_xy']['value'] < 1e-5
    test('motion', 'off-speed', *root, '--clip', 'InPlace', '--sole', 'Sole', 6, 11, '--speed-xy', 3, -1)
    sole = read('off-speed/motion.json')['soles'][0]
    assert abs(sole['predicted_step_xy']['value']-1/30) < 1e-5
    assert abs(sole['predicted_drift_xy']['value']-5/30) < 1e-5 and sole['predicted_drift_xy']['frame']==11
    test('motion', 'bad-speed', *root, '--sole', 'Sole', 5, 13, '--speed-xy', 'nan', 0, error='finite')
    assert report['contacts'][0]['drift_xy']['value'] < 1e-5
    assert report['contacts'][1]['drift_xy']['value'] > .79
    assert report['soles'][0]['drift_xy']['value'] < 1e-5
    assert report['loop']['local_deg'] < .001 and report['loop']['root_relative_gap'] > .79
    assert report['soles'][0]['contact_frames'] == list(range(5, 14))
    assert max(x['root_relative'] for x in report['meshes']['Body']) > .4
    assert max(x['root_relative'] for x in report['meshes']['Rigid']) < 1e-6
    run(sys.executable, cli, 'motion', '--input', scene, '--out', 'scaled',
        '--armature', 'Scaled', *root, '--range', 5, 13, '--mesh', 'Probe')
    scaled = read('scaled/motion.json')['meshes']['Probe'][-1]
    assert abs(scaled['world']-1) < 1e-6 and abs(scaled['root_relative']-1) < 1e-6
    test('motion', 'bad-window', *root, '--contact', 'foot', 4, 7, error='invalid contact')
    test('motion', 'cut', *root, '--range', 5, 8)
    assert read('cut/motion.json')['loop']['local_deg'] > 30
    test('secondary', 'lag', *root, '--track', 'strand', '--lag', 2)
    track = read('lag/reopened.json')['secondary']['strand']
    assert track['swing_deg']['value'] > 5 and track['end_deg'] < .001
    test('secondary', 'keyed', *root, '--track', 'driver', '--lag', 2, error='passive unlocked')
    test('skeletal-fbx', 'exchange', *root, '--mesh', 'Body')
    back = read('exchange/readback.json')
    assert back['max_head_error'] < 1e-4 and back['range'] == [5, 13]
    assert len(back['hierarchy']) == 4 and back['weights']['Body']['vertices'] == 3
    test('skeletal-fbx', 'bones-only', *root, '--range', 7, 11)
    assert read('bones-only/readback.json')['max_rest_error'] < 1e-4
    test('skeletal-fbx', 'still', *root, '--range', 16, 20, error='static sample')
    test('skeletal-fbx', 'invalid-skin', *root, '--mesh', 'Dirty', error='weights Dirty')
    assert hashlib.sha256(scene.read_bytes()).digest() == saved
    print('MOTION CHECKS PASSED')


if __name__ == '__main__':
    apply()
