"""Apply explicitly chosen control vertices as a reversible relative key on a new copy."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys


def main(args, binary):
    p = argparse.ArgumentParser(prog='dream.py face-adjust', description=__doc__)
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--blender')
    a = p.parse_args(args)
    if (not a.input.is_file() or a.input.suffix.lower()!='.blend' or not a.plan.is_file()
            or a.out.exists() or a.out.is_symlink()):
        p.error('supply a saved neutral blend, an adjustment plan and a new output directory')
    subprocess.run([binary(a.blender), '-b', '--factory-startup', '--disable-autoexec', '--threads', '4',
                    '--python-exit-code', '9', '-P', str(Path(__file__).resolve()), '--',
                    str(a.input.resolve()), str(a.plan.resolve()), str(a.out.resolve())], check=True)
    print((a.out/'adjustment.json').read_text(encoding='utf8'))


def offsets(obj, spec, limit):
    from mathutils import Vector
    mesh = obj.data
    def indices(items):
        if not isinstance(items,list) or any(type(i)!=int or not 0<=i<len(mesh.vertices) for i in items):
            raise ValueError('expected control vertex indices on '+obj.name)
        return set(items)
    if set(spec)-{'protect','moves','lock_axes','shared_with'}:
        raise ValueError('unknown edit option')
    fixed = indices(spec.get('protect',[]))
    locked = spec.get('lock_axes','')
    if not isinstance(locked,str) or set(locked)-set('XYZ'):
        raise ValueError('lock_axes must use X, Y, Z')
    matrix = obj.matrix_world.to_3x3()
    inv = matrix.inverted()
    adj = [set() for v in mesh.vertices]
    for e in mesh.edges:
        a,b = e.vertices
        adj[a].add(b)
        adj[b].add(a)
    shifts = {}
    for move in spec['moves']:
        seed = indices(move['vertices'])
        rings = move.get('rings',0)
        if not seed or seed & fixed or type(rings)!=int or not 0<=rings<len(adj):
            raise ValueError('invalid seed, protected vertex or falloff radius')
        mode = set(move)-{'vertices','rings'}
        if mode=={'world_delta'}:
            direction = Vector(move['world_delta'])
            if len(direction)!=3:
                raise ValueError('world_delta needs three coordinates')
        elif mode=={'normal'}:
            # Basis normal at the seed, not the normal of the evaluated/modifier mesh.
            normal = sum((inv.transposed() @ mesh.vertices[i].normal for i in sorted(seed)),Vector())
            if normal.length==0:
                raise ValueError('ambiguous seed normal')
            direction = normal.normalized()*float(move['normal'])
        else:
            raise ValueError('choose world_delta or normal per move')
        for axis in locked:
            direction['XYZ'.index(axis)] = 0
        if not 0<direction.length<=limit:
            raise ValueError('empty or excessive move')
        seen = set(fixed)
        for step in range(rings+1):
            if not seed:
                break
            seen.update(seed)
            t = step/(rings+1)
            for i in sorted(seed):
                shifts[i] = shifts.get(i,Vector()) + direction*((1-t)**2*(1+2*t))
            seed = {j for i in seed for j in adj[i]} - seen
    if not shifts or not all(0<delta.length<=limit for delta in shifts.values()):
        raise ValueError('empty, cancelled or excessive combined move')
    return {i:inv@delta for i,delta in shifts.items()}


def worker(source, plan, out):
    import bpy
    sys.dont_write_bytecode = True
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from inputs import digest, unique_keys
    plan_hash = digest(plan)
    job = json.loads(plan.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_keys)
    if job['model_sha256']!=digest(source):
        raise ValueError('model changed, recheck vertex indices')
    key,limit = job['key'],float(job['max_move'])
    if not key.strip() or not job['objects'] or not 0<limit<math.inf:
        raise ValueError('specify key, objects and positive max_move in world units')
    def load(path):
        bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
        if Path(bpy.data.filepath).resolve()!=path or bpy.data.version[:2]>bpy.app.version[:2]:
            raise ValueError('wrong input or Blender too old')
    load(source)
    expected = {}
    for name,spec in job['objects'].items():
        obj = bpy.context.scene.objects[name]
        if obj.type!='MESH' or obj.library or obj.data.library or obj.mode!='OBJECT':
            raise ValueError('use a local mesh in object mode')
        shared = sorted(o.name for o in bpy.data.objects if o!=obj and o.data==obj.data)
        if shared!=sorted(spec.get('shared_with',[])):
            raise ValueError(f'{name} shares control data with {shared}, check every user first')
        keys = obj.data.shape_keys
        if keys and (not keys.use_relative or key in keys.key_blocks):
            raise ValueError('use relative shape keys and a new key name')
        delta = offsets(obj,spec,limit)
        if not keys:
            obj.shape_key_add(name='Basis',from_mix=False)
        basis = obj.data.shape_keys.reference_key
        k = obj.shape_key_add(name=key,from_mix=False)
        if k.name!=key:
            raise ValueError('choose a unique, shorter key name')
        k.relative_key = basis
        for i,d in delta.items():
            k.data[i].co = basis.data[i].co+d
        k.value = 1
        expected[name] = delta
    out.mkdir(parents=True)
    target = out/'Face.blend'
    if bpy.ops.wm.save_as_mainfile(filepath=str(target),copy=True,compress=True,relative_remap=True)!={'FINISHED'}:
        raise RuntimeError('failed to save candidate')
    load(target)
    results = {}
    for name,delta in expected.items():
        obj = bpy.context.scene.objects[name]
        keys = obj.data.shape_keys
        k = keys.key_blocks[key]
        if k.value!=1 or k.relative_key!=keys.reference_key:
            raise ValueError('shape key not active after reopening')
        largest = 0.
        for i,v in enumerate(k.data):
            d = v.co-keys.reference_key.data[i].co
            if (i not in delta and d.length) or (i in delta and (not d.length or
                    (d-delta[i]).length > max(1e-7,delta[i].length*.001))):
                raise ValueError(f'{name} vertex {i} differs from plan')
            largest = max(largest,(obj.matrix_world.to_3x3()@d).length)
        results[name] = dict(moved=len(delta),max_world_move=largest)
    if digest(source)!=job['model_sha256'] or digest(plan)!=plan_hash:
        raise RuntimeError('input changed while working')
    report = dict(key=key,objects=results,source_sha256=job['model_sha256'],
                  plan_sha256=plan_hash,model_sha256=digest(target))
    with (out/'adjustment.json').open('x',encoding='utf8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)


if __name__=='__main__':
    worker(*map(Path,sys.argv[sys.argv.index('--')+1:]))
