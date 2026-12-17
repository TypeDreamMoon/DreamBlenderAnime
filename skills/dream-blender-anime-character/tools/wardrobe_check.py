"""Read-only preflight for reusing an existing bound wardrobe on a revised body."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('--target', type=Path, required=True, help='saved candidate body .blend')
    p.add_argument('--body', required=True, help='source mesh object name')
    p.add_argument('--target-body', help='defaults to --body')
    p.add_argument('--collection', action='append', default=[], help='source collection including children, repeatable')
    p.add_argument('--mesh', action='append', default=[], help='additional source mesh, repeatable')
    p.add_argument('--out', type=Path, required=True, help='new report directory')
    return p


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def topology(mesh):
    """Conservative signature of control cage, not a semantic correspondence."""
    import numpy as np
    h = hashlib.sha256()
    h.update(str(len(mesh.vertices)).encode('ascii'))
    for items, field, width in ((mesh.edges, 'vertices', 2), (mesh.polygons, 'loop_total', 1),
                                (mesh.loops, 'vertex_index', 1)):
        a = np.empty(len(items) * width, dtype=np.int32)
        items.foreach_get(field, a)
        h.update(len(a).to_bytes(8, 'little'))
        h.update(a.astype('<i4', copy=False).tobytes())
    return dict(vertices=len(mesh.vertices), faces=len(mesh.polygons), index_sha256=h.hexdigest())


def body_snapshot(scene, name):
    body = scene.objects.get(name)
    require(body and body.type == 'MESH' and len(body.data.polygons), 'Missing body mesh: ' + name)
    arms = [m.object for m in body.modifiers if m.type == 'ARMATURE']
    require(len(arms) == 1 and arms[0], 'Need one armature modifier on ' + name)
    rig = arms[0]
    bones = {b.name: (b.parent.name if b.parent else None, b.use_deform,
                      [v for row in b.matrix_local for v in row], b.length)
             for b in rig.data.bones}
    transform = rig.matrix_world.inverted() @ body.matrix_world
    result = dict(scene=scene.name, mesh=name, rig=rig.name, bones=len(bones),
                  unit_scale=scene.unit_settings.scale_length,
                  body_to_rig=[v for row in transform for v in row],
                  modifiers=[m.type for m in body.modifiers], **topology(body.data))
    return result, bones, body, rig


def orphan_shape_delta(keys, output):
    """Stored offset only, before vertex masking, object transform and modifiers."""
    if keys is None or not keys.use_relative:
        return None
    key = next((k for k in keys.key_blocks if k.path_from_id('value') == output), None)
    if key is None or key.relative_key is None:
        return None
    import numpy as np
    a = np.empty(len(key.data)*3, dtype=np.float32)
    b = np.empty_like(a)
    key.data.foreach_get('co', a)
    key.relative_key.data.foreach_get('co', b)
    lengths = np.linalg.norm((a-b).reshape(-1,3), axis=1)
    return dict(key=key.name, relative_to=key.relative_key.name, stored_value=float(key.value),
                nonzero_vertices=int(np.count_nonzero(lengths > 1e-7)),
                max_local_bu=float(lengths.max(initial=0)))


def driver_inputs(blocks, owners):
    refs = set()
    orphaned = []
    for block in blocks:
        if block is None or not block.animation_data:
            continue
        for fc in block.animation_data.drivers:
            for var in fc.driver.variables:
                if var.type == 'CONTEXT_PROP':
                    refs.add(('manual', var.type, ''))
                    continue
                for target in var.targets:
                    obj = target.id
                    kind = 'missing_id' if obj is None else owners.get(obj, 'external')
                    refs.add((kind, target.data_path, target.bone_target))
                    if obj is None:
                        zero = False
                        if fc.driver.type == 'SCRIPTED':
                            try:
                                zero = float(fc.driver.expression.strip()) == 0
                            except ValueError:
                                pass
                        orphaned.append(dict(output=fc.data_path, muted=bool(fc.mute),
                                             driver_type=fc.driver.type, valid_on_read=bool(fc.driver.is_valid),
                                             literal_zero=zero, input=target.data_path,
                                             shape=orphan_shape_delta(blocks[2],fc.data_path)
                                             if block == blocks[2] else None))
    return sorted(refs), orphaned


def unresolved(ref, target_ids):
    kind, path, bone = ref
    if kind in ('external', 'manual'):
        return 'manual'
    obj = target_ids.get(kind)
    if obj is None:
        return 'missing_id' if kind == 'missing_id' else 'missing_target'
    if bone and (not getattr(obj, 'pose', None) or bone not in obj.pose.bones):
        return 'missing_target'
    if path:
        try:
            obj.path_resolve(path)
        except (ValueError, TypeError, AttributeError, KeyError):
            return 'missing_target'
    return 'resolved'


def part_snapshot(obj, rig, deform, owners):
    mesh = obj.data
    mods = [m for m in obj.modifiers if m.type == 'ARMATURE']
    standard = (len(mods) == 1 and mods[0].object == rig and mods[0].use_vertex_groups
                and not mods[0].use_bone_envelopes)
    names = {g.index:g.name for g in obj.vertex_groups if g.name in deform}
    used = set()
    maximum = missing = nonunit = 0
    for vertex in mesh.vertices:
        groups = [g for g in vertex.groups if g.group in names and g.weight > 0]
        used.update(names[g.group] for g in groups)
        maximum = max(maximum, len(groups))
        missing += not groups
        nonunit += bool(groups) and abs(sum(g.weight for g in groups)-1) > 1e-4
    counts = Counter(len(p.vertices) for p in mesh.polygons)
    keys = mesh.shape_keys
    drivers = sum(len(block.animation_data.drivers) for block in (obj, mesh, keys)
                  if block and block.animation_data)
    refs, orphaned = driver_inputs((obj, mesh, keys), owners)
    return dict(name=obj.name, **topology(mesh), quads=counts[4], triangles=counts[3],
                driver_inputs=refs, orphan_channels=orphaned,
                active_uv=mesh.uv_layers.active.name if mesh.uv_layers.active else None,
                bound_by_groups=standard, weighted_bones=sorted(used), unweighted=missing,
                max_influences=maximum, nonunit=nonunit, shape_keys=len(keys.key_blocks) if keys else 0,
                drivers=drivers, modifiers=[m.type for m in obj.modifiers],
                collections=sorted(c.name for c in obj.users_collection))


def source_snapshot(scene, args):
    info, bones, body, rig = body_snapshot(scene, args.body)
    selected = {}
    for name in args.collection:
        col = next((c for c in [scene.collection, *scene.collection.children_recursive] if c.name == name), None)
        require(col is not None, 'Missing collection: ' + name)
        meshes = [o for o in col.all_objects if o.type == 'MESH' and o != body]
        require(meshes, 'No garment mesh in ' + name)
        selected.update((o.name, o) for o in meshes)
    for name in args.mesh:
        obj = scene.objects.get(name)
        require(obj and obj.type == 'MESH' and obj != body, 'Missing garment mesh: ' + name)
        selected[name] = obj
    require(selected, 'Specify --collection or --mesh for the source garments')
    deform = {k for k, v in bones.items() if v[1]}
    owners = {v:k for k,v in bindings(scene, body, rig).items() if v is not None}
    parts = [part_snapshot(selected[k], rig, deform, owners) for k in sorted(selected)]
    return info, bones, parts


def bindings(scene, body, rig):
    return dict(scene=scene, body=body, rig=rig, body_keys=body.data.shape_keys,
                body_data=body.data, rig_data=rig.data)


def rest_delta(m,n):
    # Compare armature-local bone heads and relative rotation, including very small angles.
    cross = [[sum(m[4*k+i]*n[4*k+j] for k in range(3)) for j in range(3)] for i in range(3)]
    sine = 0.5*math.sqrt(sum((cross[i][j]-cross[j][i])**2 for i,j in ((1,2),(2,0),(0,1))))
    cosine = 0.5*(sum(cross[i][i] for i in range(3))-1.)
    return dict(head_bu=math.dist(m[3:12:4], n[3:12:4]),
                angle_deg=math.degrees(math.atan2(sine,cosine)),
                max_element=max(abs(x-y) for x,y in zip(m,n)))


def differs(a, b):
    return any(not math.isclose(x,y,rel_tol=0.,abs_tol=1e-6) for x,y in zip(a,b))


def compare(source, target, bones, other, parts):
    common = sorted(bones.keys() & other.keys())
    changed = {}
    deltas = {}
    for name in common:
        p,d,m,length = bones[name]
        q,e,n,size = other[name]
        reasons = [label for label, fail in (('parent',p != q),('deform',d != e),
                   ('rest',differs(m,n)),('length',abs(length-size)>1e-6)) if fail]
        if reasons:
            changed[name] = reasons
            deltas[name] = rest_delta(m,n)
    unmatched = sorted(bones.keys()-other.keys())
    risk = set(changed) | set(unmatched)
    # Include changes to unweighted parents of used bones.
    blocked = set(risk)
    for name in common:
        parent = bones[name][0]
        while parent:
            if parent in risk:
                blocked.add(name)
                break
            parent = bones[parent][0]
    used = set()
    for row in parts:
        used.update(row['weighted_bones'])
        row['check_chain'] = sorted(blocked.intersection(row['weighted_bones']))
    return dict(body_index_matches=source['index_sha256']==target['index_sha256'],
                empty_parts=sum(r['faces']==0 for r in parts),
                body_to_rig_matches=not differs(source['body_to_rig'],target['body_to_rig']),
                scene_scale_matches=not differs([source['unit_scale']],[target['unit_scale']]),
                shared_bones=len(common), changed_bones=changed, rest_deltas=deltas, missing_bones=unmatched,
                added_bones=sorted(other.keys()-bones.keys()),
                used_bones=len(used), used_chains_to_check=sorted(used & blocked),
                garments=len(parts), control_vertices=sum(r['vertices'] for r in parts),
                missing_uv=sum(not r['active_uv'] for r in parts),
                nonstandard_binding=sum(not r['bound_by_groups'] for r in parts),
                unweighted_vertices=sum(r['unweighted'] for r in parts),
                nonunit_vertices=sum(r['nonunit'] for r in parts),
                max_influences=max(r['max_influences'] for r in parts),
                with_shape_keys=sum(r['shape_keys']>1 for r in parts),
                missing_id_inputs=sum(len(r['orphan_channels']) for r in parts),
                missing_id_literal_zero=sum(ch['literal_zero'] for r in parts for ch in r['orphan_channels']),
                with_drivers=sum(bool(r['drivers']) for r in parts),
                driver_input_review={reason:sum(reason in r['driver_status'] for r in parts)
                                     for reason in ('missing_id','missing_target','manual')},
                mesh_name_collisions=sum(bool(r['name_in_target']) for r in parts))


def main():
    import bpy
    require(bpy.app.background, 'Use a separate background process')
    a = parser().parse_args(sys.argv[sys.argv.index('--')+1:])
    src = Path(bpy.data.filepath).resolve()
    dst = a.target.resolve()
    output = a.out.resolve()
    require(src.is_file() and dst.is_file() and dst.suffix.lower()=='.blend', 'Need saved .blend files')
    require(not src.samefile(dst), 'Provide distinct source and target files')
    require(not output.exists(), 'Use a new output directory')
    source, bones, parts = source_snapshot(bpy.context.scene, a)
    source.update(file=src.name, sha256=file_hash(src))
    require(bpy.ops.wm.open_mainfile(filepath=str(dst), load_ui=True, use_scripts=False)=={'FINISHED'},
            'Target load failed')
    scene = bpy.context.scene
    target, other, body, rig = body_snapshot(scene, a.target_body or a.body)
    target.update(file=dst.name, sha256=file_hash(dst))
    target_ids = bindings(scene, body, rig)
    refs = sorted(set(ref for row in parts for ref in row['driver_inputs']))
    lookup = {ref:i for i,ref in enumerate(refs)}
    inputs = [dict(owner=r[0],path=r[1],bone=r[2],status=unresolved(r,target_ids)) for r in refs]
    for row in parts:
        row['name_in_target'] = row['name'] in scene.objects
        row['driver_inputs'] = [lookup[r] for r in row['driver_inputs']]
        row['driver_status'] = sorted(set(inputs[i]['status'] for i in row['driver_inputs']))
    summary = compare(source,target,bones,other,parts)
    report = dict(source=source, target=target, summary=summary, parts=parts, driver_inputs=inputs,
                  scope='Control meshes and rig data only. No binding changes, no evaluated fit or motion approval.')
    output.mkdir(parents=True, exist_ok=False)
    with (output/'wardrobe-check.json').open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    print('Wardrobe check:', len(parts), 'mesh objects.', output)


if __name__ == '__main__':
    main()
