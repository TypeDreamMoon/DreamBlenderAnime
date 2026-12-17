"""Track a connected chain of evaluated mesh edges in an existing Blender timeline."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def array(items, field, width, dtype):
    result = np.empty(len(items) * width, dtype=dtype)
    items.foreach_get(field, result)
    return result.reshape(-1, width)


def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.data
    p = array(mesh.vertices, 'co', 3, np.float32)
    matrix = np.asarray(ev.matrix_world, dtype=float)
    xyz = p @ matrix[:3, :3].T + matrix[:3, 3]
    if not np.isfinite(xyz).all():
        raise ValueError('non-finite coordinates')
    edges = array(mesh.edges, 'vertices', 2, np.int32)
    # Loop order is part of the contract. A quad can retessellate during animation.
    digest = hashlib.sha256()
    for values in (edges, array(mesh.loops, 'vertex_index', 1, np.int32),
                   array(mesh.polygons, 'loop_total', 1, np.int32)):
        digest.update(np.asarray(values.shape, dtype='<i8').tobytes())
        digest.update(values.tobytes())
    return xyz, edges, digest.hexdigest()


def metrics(xyz, chain, reference):
    d = np.diff(xyz[chain], axis=0)
    length = np.linalg.norm(d, axis=1)
    collapsed = length <= 1e-12
    valid = ~(collapsed[:-1] | collapsed[1:])
    direction = np.divide(d, length[:, None], out=np.zeros_like(d), where=~collapsed[:, None])
    degrees = np.degrees(np.arccos(np.clip((direction[:-1]*direction[1:]).sum(axis=1), -1, 1)))
    k = int(np.argmax(np.where(valid, degrees, -1.0)))
    ratio = length / reference
    j = int(np.argmin(ratio))
    return dict(min_length_ratio=float(ratio[j]), max_length_ratio=float(ratio.max()),
                min_edge=chain[j:j+2], max_turn_deg=float(degrees[k]) if valid.any() else None,
                turn_vertex=chain[k+1] if valid.any() else None,
                collapsed_edges=[chain[i:i+2] for i in np.flatnonzero(collapsed)])


def run(args):
    ctx, scene = bpy.context, bpy.context.scene
    obj = ctx.view_layer.objects.get(args.mesh)
    start, end = args.frames
    chain = args.chain
    if obj is None or obj.type != 'MESH':
        raise ValueError('select one mesh in the active view layer')
    if start > end or len(chain) < 3 or len(set(chain)) != len(chain):
        raise ValueError('expected ascending frames and at least three distinct vertex IDs')
    rig = ctx.view_layer.objects.get(args.rest_rig) if args.rest_rig else None
    if args.rest_rig and (not rig or rig.type != 'ARMATURE' or rig.data.pose_position != 'POSE'):
        raise ValueError('rest baseline requires a posed armature')
    frame, sub = scene.frame_current, scene.frame_subframe
    samples = []
    ref = start if args.reference is None else args.reference
    try:
        scene.frame_set(ref)
        if rig:
            rig.data.pose_position = 'REST'
            ctx.view_layer.update()
        xyz, edges, topology = snapshot(obj)
        if min(chain) < 0 or max(chain) >= len(xyz):
            raise ValueError('vertex ID outside the evaluated mesh')
        edge_set = {tuple(sorted(e)) for e in edges.tolist()}
        for a, b in zip(chain, chain[1:]):
            if (min(a, b), max(a, b)) not in edge_set:
                raise ValueError(f'not an evaluated edge: {a}, {b}')
        reference = np.linalg.norm(np.diff(xyz[chain], axis=0), axis=1)
        if (reference <= 1e-12).any():
            raise ValueError('collapsed edge in baseline')
        if rig:
            rig.data.pose_position = 'POSE'
            ctx.view_layer.update()
        for f in range(start, end+1):
            scene.frame_set(f)
            pos, _, stamp = snapshot(obj)
            if topology != stamp or pos.shape != xyz.shape:
                raise ValueError(f'evaluated topology changed at frame {f}, remap the chain')
            samples.append(dict(frame=f, **metrics(pos, chain, reference)))
    finally:
        if rig:
            rig.data.pose_position = 'POSE'
        scene.frame_set(frame, subframe=sub)
        ctx.view_layer.update()
    return dict(mesh=obj.name, chain=chain, topology_sha256=topology,
                reference_frame=ref, rest_rig=args.rest_rig, samples=samples)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesh', required=True)
    parser.add_argument('--chain', nargs='+', required=True, type=int)
    parser.add_argument('--frames', nargs=2, required=True, type=int)
    parser.add_argument('--reference', type=int)
    parser.add_argument('--rest-rig')
    parser.add_argument('--report', required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    if args.report.suffix.lower() != '.json' or args.report.exists():
        parser.error('choose a new .json file')
    result = run(args)
    with args.report.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
