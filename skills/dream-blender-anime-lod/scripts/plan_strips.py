"""Plan nested row selections for rectangular UV strips, without modifying Blender data."""
import argparse
import hashlib
import heapq
import json
import math
from pathlib import Path
import sys

import numpy as np


def grid(mesh, layer):
    """Recover an ordered UV rectangle with an optional single welded high-V tip."""
    uv = mesh.uv_layers.get(layer)
    if uv is None:
        raise ValueError(f"{mesh.name}: missing UV {layer}")
    coords = np.empty((len(mesh.loops), 2), dtype='f')
    uv.data.foreach_get("uv", coords.ravel())
    if not len(coords) or not np.isfinite(coords).all():
        raise ValueError("empty or non-finite UV data")
    ids = np.empty(len(coords), dtype='i')
    mesh.loops.foreach_get("vertex_index", ids)
    endpoints = np.unique(ids[coords[:, 1] == coords[:, 1].max()])
    welded = len(endpoints) == 1
    vs = np.unique(coords[:, 1])
    regular = coords[:, 1] < vs[-1] if welded else np.ones(len(coords), dtype=bool)
    us = np.unique(coords[regular, 0])
    rows, width = len(vs), len(us)
    if (width < 2 or rows < 2 or len(mesh.vertices) != rows*width - (width-1)*welded
            or len(mesh.polygons) != (rows-1)*(width-1)):
        raise ValueError(f"{mesh.name}: expected one regular UV sheet, optionally tapering to a single tip")
    layout = np.full((rows,width), -1, dtype='i')
    r = np.searchsorted(vs, coords[regular, 1])
    c = np.searchsorted(us, coords[regular, 0])
    layout[r, c] = ids[regular]
    if welded:
        layout[-1] = endpoints[0]
    if (np.any(layout < 0) or not np.array_equal(layout[r, c], ids[regular])
            or len(np.unique(layout)) != len(mesh.vertices)):
        raise ValueError(f"{mesh.name}: UV seams, overlaps or unmapped vertices")
    cells = {}
    for i in range(rows-1):
        for j in range(width-1):
            order = tuple(dict.fromkeys(map(int, [layout[i,j],layout[i+1,j],
                                                  layout[i+1,j+1],layout[i,j+1]])))
            cells[frozenset(order)] = order
    signs = set()
    for poly in mesh.polygons:
        face = tuple(poly.vertices)
        expected = cells.pop(frozenset(face), None)
        if not expected or len(face) != len(expected):
            raise ValueError(f"{mesh.name}: unexpected cell")
        offset = face.index(expected[0])
        rotated = face[offset:]+face[:offset]
        if rotated == expected:
            signs.add(1)
        elif rotated == (expected[0], *expected[:0:-1]):
            signs.add(-1)
        else:
            raise ValueError("crossed quad")
    if cells or len(signs) != 1:
        raise ValueError(f"{mesh.name}: winding mismatch")
    return layout, welded, signs.pop()


def allocate(sheets, budgets):
    """Split the worst interval across every pose and rail under each triangle cap."""
    if not sheets or not budgets or min(budgets) <= 0:
        raise ValueError("positive budgets and at least one sheet are required")
    active, queue, costs = {}, [], {}
    total = 0

    def offer(name, left, right):
        if left+1 >= right:
            return
        points, _, _, priority = sheets[name]
        t = np.arange(1, right-left)/(right-left)
        a = points[:,left:left+1]
        b = points[:,right:right+1]
        linear = a+(b-a)*t[None,:,None,None]
        residual = np.linalg.norm(points[:,left+1:right]-linear,axis=-1).max(axis=(0,2))
        span = np.linalg.norm(b-a,axis=-1).max()
        score = residual + .025*span*4*t*(1-t)
        index = int(score.argmax())
        heapq.heappush(queue, (-priority*float(score[index]),name,left,right,left+1+index))

    for name,(p,welded,protect,priority) in sorted(sheets.items()):
        if p.ndim != 4 or not p.shape[0] or min(p.shape[1:3])<2 or p.shape[-1]!=3:
            raise ValueError(f"{name}: expected poses x rows x columns x 3")
        if not np.isfinite(p).all() or not math.isfinite(priority) or priority<=0:
            raise ValueError(f"{name}: invalid pose or priority")
        rows = sorted({0, p.shape[1]-1, *protect})
        if min(rows)<0 or max(rows)>=p.shape[1]:
            raise ValueError("protected row outside strip")
        active[name] = set(rows)
        costs[name] = 2*(p.shape[2]-1)
        total += (2*(len(rows)-1)-int(welded))*(p.shape[2]-1)
        for start,end in zip(rows,rows[1:]):
            offer(name,start,end)
    if total > min(budgets):
        raise ValueError(f"minimum with protected rows is {total} triangles")
    plans = []
    for budget in sorted(set(budgets)):
        pending = []
        while queue:
            item = heapq.heappop(queue)
            _,name,left,right,k = item
            if total + costs[name] > budget:
                pending.append(item)
                continue
            active[name].add(k)
            total += costs[name]
            offer(name,left,k)
            offer(name,k,right)
        for item in pending:
            heapq.heappush(queue,item)
        details = {}
        for name,kept in sorted(active.items()):
            p = sheets[name][0]
            rows = sorted(kept)
            peak = 0.
            for i,j in zip(rows,rows[1:]):
                if j == i+1:
                    continue
                t = np.arange(1,j-i)/(j-i)
                fitted = p[:,i:i+1]+(p[:,j:j+1]-p[:,i:i+1])*t[None,:,None,None]
                peak = max(peak,float(np.linalg.norm(p[:,i+1:j]-fitted,axis=-1).max()))
            details[name] = dict(rows=rows, max_row_interpolation_mm=peak)
        plans.append(dict(budget=budget, triangles=total, sheets=details))
    return plans


def topology(mesh):
    return tuple(tuple(poly.vertices) for poly in mesh.polygons)


def main():
    import bpy
    parser = argparse.ArgumentParser(description=__doc__)
    pick = parser.add_mutually_exclusive_group(required=True)
    pick.add_argument('--mesh', action='append')
    pick.add_argument('--collection')
    parser.add_argument('--uv', required=True)
    parser.add_argument('--frames', type=int, nargs='+', default=[])
    parser.add_argument('--mm-per-unit', type=float, required=True)
    parser.add_argument('--budgets', type=int, nargs='+', required=True)
    parser.add_argument('--protect', action='append', default=[], help='vertex group that pins entire rows')
    parser.add_argument('--priority', nargs=2, action='append', default=[], metavar=('MESH','FACTOR'))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    if not bpy.app.background or not bpy.data.filepath or args.out.exists():
        parser.error("use a saved source in background mode and a new JSON path")
    if not math.isfinite(args.mm_per_unit) or args.mm_per_unit <= 0:
        parser.error("invalid scale")
    sc = bpy.context.scene
    objects = ([sc.objects[name] for name in args.mesh] if args.mesh else
               [o for o in bpy.data.collections[args.collection].all_objects if o.type=='MESH'])
    if not objects or any(o.type!='MESH' or o.name not in bpy.context.view_layer.objects for o in objects):
        parser.error('select mesh objects in the active view layer')
    names = {o.name for o in objects}
    priorities = {k:float(v) for k,v in args.priority}
    if len(names)!=len(objects) or set(priorities)-names:
        parser.error('duplicate objects or unknown priority target')
    records, positions, tables = {}, {}, {}
    matched = set()
    for o in objects:
        layout, tip, winding = grid(o.data,args.uv)
        protected = set()
        for group in args.protect:
            if group not in o.vertex_groups:
                continue
            index = o.vertex_groups[group].index
            mask = np.array([any(g.group==index and g.weight>0 for g in v.groups) for v in o.data.vertices])
            rows = np.flatnonzero(mask[layout].any(axis=1))
            if len(rows):
                matched.add(group)
                protected.update(map(int,rows))
        records[o.name] = dict(grid=layout.tolist(), welded_tip=tip, winding=winding,
                               tip_source=int(layout[-1,0]) if tip else None,
                               protected=sorted(protected), priority=priorities.get(o.name,1.))
        tables[o.name] = topology(o.data)
        positions[o.name] = []
    if set(args.protect)-matched:
        parser.error('unknown or empty protection group')
    def capture(o):
        arr = np.empty((len(o.data.vertices),3), dtype='f')
        o.data.vertices.foreach_get('co',arr.ravel())
        mat=np.array(o.matrix_world)
        return (arr@mat[:3,:3].T+mat[:3,3])*args.mm_per_unit
    for o in objects:
        positions[o.name].append(capture(o))
    for frame in args.frames:
        sc.frame_set(frame)
        dg=bpy.context.evaluated_depsgraph_get()
        for o in objects:
            ev=o.evaluated_get(dg)
            if len(ev.data.vertices)!=len(o.data.vertices) or topology(ev.data)!=tables[o.name]:
                raise ValueError(f"{o.name}: evaluated topology changed at {frame}")
            positions[o.name].append(capture(ev))
    sheets={}
    for name,record in records.items():
        sheets[name]=(np.stack(positions[name])[:,np.array(record['grid'])],record['welded_tip'],
                      record['protected'],record['priority'])
    plans=allocate(sheets,args.budgets)
    src=Path(bpy.data.filepath)
    with src.open('rb') as stream:
        sha=hashlib.sha256()
        for block in iter(lambda:stream.read(1024*1024),b''):
            sha.update(block)
    info=dict(schema='dream-strip-plan/1',source_sha256=sha.hexdigest(),scene=sc.name,uv=args.uv,
              basis_plus_frames=args.frames,mm_per_unit=args.mm_per_unit,
              source_triangles=sum(len(poly.vertices)-2 for o in objects for poly in o.data.polygons),
              sources=records,plans=plans)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open('x',encoding='utf-8') as stream:
        json.dump(info,stream,ensure_ascii=False,allow_nan=False)
    print('Triangle plans:',[(p['budget'],p['triangles']) for p in plans])


if __name__=='__main__':
    main()
