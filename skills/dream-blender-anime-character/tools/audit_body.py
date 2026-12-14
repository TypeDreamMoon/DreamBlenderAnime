"""Read-only Blender audit of evaluated body surfaces. Run after opening a .blend in background mode."""
import argparse
import json
import math
import sys
from collections import Counter

import bpy
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def frames(spec, default):
    if spec is None:
        return [default]
    values = []
    for part in spec.split(","):
        bounds = [int(k) for k in part.split(":")]
        if len(bounds) == 1:
            values.append(bounds[0])
        elif len(bounds) == 2 and bounds[0] <= bounds[1]:
            values.extend(range(bounds[0], bounds[1] + 1))
        else:
            raise ValueError("Use 1,11,131 or an inclusive range such as 1:281")
    return list(dict.fromkeys(values))


def geometry(name, graph):
    ob = bpy.context.view_layer.objects.get(name)
    if not ob or ob.type != "MESH":
        raise ValueError(f"Mesh {name!r} unavailable in the selected scene / view layer")
    ev = ob.evaluated_get(graph)
    mesh = ev.data
    verts = [ev.matrix_world @ v.co for v in mesh.vertices]
    polys = [tuple(face.vertices) for face in mesh.polygons]
    if not polys or not all(math.isfinite(x) for p in verts for x in p):
        raise ValueError(f"Empty surface or invalid coordinates in {name}")
    return verts, polys, mesh


def topology(v, faces, mesh):
    directed = Counter((a,b) for face in faces for a,b in zip(face, face[1:]+face[:1]))
    edges = Counter()
    for (a,b), n in directed.items():
        edges[min(a,b), max(a,b)] += n
    border = [(a,b) for (a,b), n in edges.items() if n == 1]
    detail = dict(vertices=len(v), faces=len(faces), quads=sum(len(f)==4 for f in faces),
                  border_edges=len(border), wire_edges=len(mesh.edges)-len(edges),
                  unused_vertices=len(v)-len({i for f in faces for i in f}),
                  overfull_edges=sum(n>2 for n in edges.values()),
                  winding_errors=sum(n==2 and directed[a,b]!=1 for (a,b),n in edges.items()))
    return detail, border


def seam_check(verts, edges, targets, tolerance):
    if not edges:
        raise ValueError("No open boundary to compare with the head")
    points, borders = [], set()
    for v, fs, mesh in targets:
        offset = len(points)
        points.extend(v)
        _, boundary = topology(v, fs, mesh)
        borders.update((a+offset,b+offset) for a,b in boundary)
    if not borders:
        raise ValueError("No open boundary on the specified seam partners")
    ids = {i for pair in borders for i in pair}
    kd = KDTree(len(ids))
    for i in ids:
        kd.insert(points[i],i)
    kd.balance()
    link = {i:kd.find(verts[i]) for pair in edges for i in pair}
    # A split head can duplicate a seam endpoint across two objects. Check whole
    # segments in world space, keeping separate IDs for both incident meshes.
    candidates = {i:[j for _,j,_ in kd.find_range(verts[i],tolerance)] for i in link}
    def has_edge(a,b):
        return any(tuple(sorted((i,j))) in borders for i in candidates[a] for j in candidates[b])
    return dict(body_boundary_vertices=len(link), unique_matches=len({x[1] for x in link.values()}),
                tolerance_world=tolerance,
                matched_boundary_edges=sum(has_edge(a,b) for a,b in edges),
                ambiguous_vertices=sum(len(s)>1 for s in candidates.values()),
                max_distance_world=max(x[2] for x in link.values()),
                nearest_only_edges=sum(tuple(sorted((link[a][1],link[b][1]))) in borders for a,b in edges))


def audit(args):
    if args.list:
        return {sc.name: [ob.name for ob in sc.objects if ob.type=='MESH'] for sc in bpy.data.scenes}
    if not args.body or args.body in (args.against + args.seam):
        raise ValueError("Set --body to a mesh distinct from its comparison targets")
    if args.scene is not None:
        bpy.context.window.scene = bpy.data.scenes[args.scene]
    scene = bpy.context.scene
    times = frames(args.frames, scene.frame_current)
    findings, summary, first = [], None, None
    for n in times:
        scene.frame_set(n)
        graph = bpy.context.evaluated_depsgraph_get()
        v, fs, mesh = geometry(args.body,graph)
        if first is None:
            summary, border = topology(v,fs,mesh)
            first = fs
        elif len(v)!=summary['vertices'] or fs!=first:
            raise ValueError(f"Topology changed at frame {n}. Compare frames separately")
        tris = mesh.loop_triangles
        tree = BVHTree.FromPolygons(v,[tuple(t.vertices) for t in tris],all_triangles=True)
        overlaps = set()
        for i,j in tree.overlap(tree):
            if i >= j:
                continue
            a,b = tris[i].polygon_index,tris[j].polygon_index
            if a!=b and set(fs[a]).isdisjoint(fs[b]):
                overlaps.add((min(a,b),max(a,b)))
        degenerate = sum(t.area<=0 for t in tris)
        touches = {}
        for name in args.against:
            vv, ff, _ = geometry(name,graph)
            other = BVHTree.FromPolygons(vv,ff,all_triangles=False)
            pairs = {(tris[i].polygon_index,j) for i,j in tree.overlap(other)}
            if pairs:
                touches[name] = dict(count=len(pairs), examples=sorted(pairs)[:6])
        if args.seam:
            seam = seam_check(v,border,[geometry(k,graph) for k in args.seam],args.tolerance)
            if 'seam' not in summary:
                summary['seam'] = seam
            else:
                info = summary['seam']
                info['max_distance_world'] = max(seam['max_distance_world'],info['max_distance_world'])
                info['ambiguous_vertices'] = max(seam['ambiguous_vertices'],info['ambiguous_vertices'])
                for key in ('unique_matches','matched_boundary_edges','nearest_only_edges'):
                    info[key] = min(seam[key],info[key])
        if overlaps or degenerate or touches:
            findings.append(dict(frame=n,self_pairs=len(overlaps),examples=sorted(overlaps)[:6],
                                 zero_area_triangles=degenerate,against=touches))
    return dict(scene=scene.name,body=args.body,against=args.against,seam_targets=args.seam,
                evaluated=summary,frames=times,frames_with_findings=findings)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--list",action="store_true",help="List scene names and mesh objects")
    p.add_argument("--scene")
    p.add_argument("--body")
    p.add_argument("--frames")
    p.add_argument("--against",action="append",default=[],help="Check contact with this mesh, repeatable")
    p.add_argument("--seam",action="append",default=[],help="Match open boundary to these meshes, repeatable")
    p.add_argument("--tolerance",type=float,default=1e-6,help="Seam endpoint radius in world units")
    args = p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if not math.isfinite(args.tolerance) or args.tolerance<=0:
        raise ValueError("Use a finite positive seam tolerance")
    print("BODY_AUDIT "+json.dumps(audit(args),ensure_ascii=False,allow_nan=False))
