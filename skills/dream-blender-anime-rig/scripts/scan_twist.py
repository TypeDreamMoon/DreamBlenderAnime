"""Audit twist bones relative to their bind parent in the active scene.
Run Blender -b file --python-exit-code 9 -P scan_twist.py -- --rig Rig
--body Body --bone UArmTwist --bone ForearmTwist --start 1 --end 32 --out audit.json
"""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy


def local_delta(b):
    if b.parent:
        rest = b.parent.bone.matrix_local.inverted() @ b.bone.matrix_local
        actual = b.parent.matrix.inverted() @ b.matrix
    else:
        rest, actual = b.bone.matrix_local, b.matrix
    return rest.inverted() @ actual


def probe(rig, body, names, start, end):
    scene = bpy.context.scene
    if rig.type != 'ARMATURE' or body.type != 'MESH' or body.find_armature() != rig:
        raise ValueError('check the body and armature')
    if rig.data.pose_position != 'POSE' or end <= start or not names:
        raise ValueError('use a posed clip with a nonempty range and at least one named bone')
    if any(name not in rig.pose.bones for name in names):
        raise ValueError('unknown bone')
    result = {}
    for n in names:
        group = body.vertex_groups.get(n)
        w = [g.weight for v in body.data.vertices for g in v.groups if group and g.group == group.index]
        result[n] = dict(over_5pct=sum(v > .05 for v in w), peak=max(w, default=0.), angles_deg=[])
    frame, sub = scene.frame_current, scene.frame_subframe
    try:
        for f in range(start, end + 1):
            scene.frame_set(f)
            arm = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
            for n in names:
                b = arm.pose.bones[n]
                d = local_delta(b)
                angle = d.to_quaternion().to_swing_twist('Y')[1]
                values = result[n]['angles_deg']
                if values:
                    angle += math.tau * round((math.radians(values[-1]) - angle) / math.tau)
                values.append(math.degrees(angle))
    finally:
        scene.frame_set(frame, subframe=sub)
    for r in result.values():
        v = r['angles_deg']
        r['span_deg'] = max(v) - min(v)
        r['inspect'] = bool(r['over_5pct'] and r['span_deg'] < .01)
    return dict(start=start, end=end, source_mesh=body.name, rig=rig.name, bones=result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(allow_abbrev=False)
    for arg in ('rig', 'body', 'out'):
        parser.add_argument('--'+arg, required=True)
    parser.add_argument('--bone', required=True, action='append')
    parser.add_argument('--start', type=int, required=True)
    parser.add_argument('--end', type=int, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    data = probe(bpy.context.scene.objects[args.rig], bpy.context.scene.objects[args.body],
                 args.bone, args.start, args.end)
    with Path(args.out).open('x', encoding='utf-8') as dst:
        json.dump(data, dst, ensure_ascii=False, indent=2, allow_nan=False)
