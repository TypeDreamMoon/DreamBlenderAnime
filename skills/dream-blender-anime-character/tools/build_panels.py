"""Generate a new editable HairMesh project from named, shared anchor grids.

Run under regular Python with NumPy and a local HairMesh 1.2.x add-on.
Only builds the guides and walls. Does not edit a .blend or an existing project.
"""
import argparse
import json
import math
from pathlib import Path
import sys


def unique(items):
    result = {}
    for k, value in items:
        if k in result:
            raise ValueError(f"duplicate JSON key: {k}")
        result[k] = value
    return result


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"invalid name or point ID: {value!r}")
    return value


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def build(spec, output, addon, sampled=None):
    if not (addon / "core" / "hairmesh_io.py").is_file() or addon.name.lower() != "hairmesh":
        raise ValueError("--addon must name the installed hairmesh package folder")
    sys.path.insert(0, str(addon.parent))
    from hairmesh.core import edit, hairmesh_io, rows, scene, surfaces
    from hairmesh.core.vec3 import Vec3

    if Path(hairmesh_io.__file__).resolve().parents[1] != addon:
        raise RuntimeError("loaded an unexpected copy of HairMesh")
    if (not isinstance(spec, dict) or set(spec) - {"points_mm", "panels", "step_mm"}
            or not isinstance(spec.get("points_mm"), dict) or not isinstance(spec.get("panels"), list)):
        raise ValueError("expected points_mm, panels and optional step_mm")
    step = spec.get("step_mm")
    if step is not None and (not number(step) or step <= 0):
        raise ValueError("step_mm must be positive")
    project = edit.new_project(output.name)
    project.settings.mergeTrunks = False
    project.settings.proxy = False
    if step is not None:
        project.settings.step = step
    anchors, groups, rails, edges, counts = {}, {}, {}, {}, {}
    names, wall_pairs, used = set(), set(), set()
    for key, p in spec["points_mm"].items():
        if not isinstance(p, list) or len(p) != 3 or not all(map(number, p)):
            raise ValueError(f"{key}: expected three finite coordinates in mm")
        x, y, z = p
        anchors[label(key)] = edit.newAnchor(project, Vec3(x, z, -y))

    for panel in spec["panels"]:
        if (not isinstance(panel, dict) or not {"name", "rows"} <= panel.keys()
                or set(panel) - {"name", "group", "rows", "flip"}):
            raise ValueError("panel fields: name, group, rows, flip")
        name = label(panel["name"])
        group = label(panel.get("group", name))
        flip = panel.get("flip", False)
        if name in names or not isinstance(flip, bool):
            raise ValueError(f"{name}: duplicate panel name or invalid flip")
        names.add(name)
        grid = panel["rows"]
        if (not isinstance(grid, list) or len(grid) < 2 or not isinstance(grid[0], list)
                or len(grid[0]) < 2 or any(not isinstance(r, list) or len(r) != len(grid[0]) for r in grid)):
            raise ValueError(f"{name}: expected a rectangular grid of at least 2 x 2 points")
        for j, row in enumerate(grid):
            for key in row:
                if label(key) not in anchors:
                    raise ValueError(f"{name}: unknown point {key!r}")
                used.add(key)
            if len(set(row)) != len(row):
                raise ValueError(f"{name}: do not collapse a row onto itself")
            # Interpolation can hide a collapsed intermediate control row.
            for a, b in zip(row, row[1:]):
                if anchors[a].pos.distanceTo(anchors[b].pos) < 1e-7:
                    raise ValueError(f"{name}: zero control width on row {j} at {a} / {b}")
        if group not in groups:
            groups[group] = edit.addItem(project, "group", None, {"name": group, "expanded": False}).id
        parent = groups[group]
        columns = []
        for i, key in enumerate(zip(*grid)):
            if len(set(key)) != len(key):
                raise ValueError(f"{name}: repeated point on rail {i}")
            for a, b in zip(key, key[1:]):
                if anchors[a].pos.distanceTo(anchors[b].pos) < 1e-7:
                    raise ValueError(f"{name}: zero-length guide segment {a} / {b}")
                prior = edges.setdefault(frozenset((a, b)), key)
                if prior != key:
                    raise ValueError(f"{name}: split both panels at the branch or align the order at {a} / {b}")
            if key not in rails:
                curve = edit.makeCurve(project, parent)
                curve.name = f"{name}.{i:02d}"
                edit.newCurveLook(curve)
                curve.anchors.extend(anchors[k] for k in key)
                rails[key] = curve.id
            columns.append(rails[key])
        for col, (a, b) in enumerate(zip(columns, columns[1:])):
            pair = frozenset((a, b))
            if pair in wall_pairs or a == b:
                raise ValueError(f"{name}: duplicate or empty wall")
            wall_pairs.add(pair)
            for rail in pair:
                counts[rail] = counts.get(rail, 0) + 1
                if counts[rail] > 2:
                    raise ValueError(f"{name}: a rail is used by more than two walls")
            edit.addItem(project, "surface", parent, {
                "name": f"{name}~{col:02d}", "a": a, "b": b, "dirty": True,
                "p": {"segs": 1, "bulge": 0.0, "flip": flip},
            })

    if not wall_pairs or used != set(anchors):
        raise ValueError(f"empty project or unused point IDs: {sorted(set(anchors)-used)}")
    project.settings.convChecked = list(groups.values())
    text = hairmesh_io.project_file_text(project)
    saved = hairmesh_io.load_project_text(text)
    if len(saved.anchors) != len(anchors) or len(saved.curves()) != len(rails) or len(saved.surfaces()) != len(wall_pairs):
        raise ValueError("HairMesh round-trip changed the guide topology")
    scene.settle(saved)
    table = rows.buildRowTables(saved).T
    for wall in saved.surfaces():
        mesh = surfaces.surfaceData(saved, wall, table)
        if mesh is None or len(mesh.pos) < 4 or not all(math.isfinite(x) for p in mesh.pos for x in p.toArray()):
            raise ValueError(f"invalid sampled surface: {wall.name}")
        if any(a.distanceTo(b) < 1e-7 for a, b in zip(mesh.pos[::2], mesh.pos[1::2])):
            raise ValueError(f"zero width: {wall.name}")
        if sampled is not None:
            sampled[wall.name]=[p.toArray() for p in mesh.pos]
    with output.open("x", encoding="utf-8") as f:
        f.write(text)
    print(json.dumps(dict(groups=len(groups), anchors=len(anchors), curves=len(rails),
                          shared_rails=sum(n == 2 for n in counts.values()), walls=len(wall_pairs))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addon", required=True, type=Path, help="installed hairmesh directory containing core/")
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".hairmesh" or args.output.exists():
        parser.error("use a new .hairmesh file in an existing folder")
    data = json.loads(args.spec.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    build(data, args.output, args.addon.resolve())
