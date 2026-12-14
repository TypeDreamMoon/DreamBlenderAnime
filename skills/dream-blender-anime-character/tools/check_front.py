"""Compare upright Z-up, symmetric A-pose mesh exports with one fixed front reference."""
import argparse
import json
import math
import re
from pathlib import Path


def read(path):
    text = path.read_text(encoding="utf-8-sig").strip()
    # Accept an exported data assignment, never evaluate JS.
    text = re.sub(r"^window\.[A-Za-z_$][\w$]*\s*=\s*", "", text, count=1)
    return json.loads(text.removesuffix(";"))


def measure(model, ref):
    obj = model[ref["body"]]
    v, faces, regions = obj["v"], obj["f"], obj["region"]
    if not faces or len(faces) != len(regions):
        raise ValueError("Expected one region ID per face")
    required = [ref["body"], ref["chin"], *ref["crown"]]
    for name in required:
        pts = model[name]["v"]
        if not pts or not all(len(p) == 3 and all(map(math.isfinite, p)) for p in pts):
            raise ValueError(f"Invalid mesh coordinates in {name}")
    t, mid = ref["rows"], ref["center_x"]
    top = max(p[2] for name in ref["crown"] for p in model[name]["v"])
    floor = min(p[2] for p in v)
    if not (top > floor and 0 <= t["crown"] < t["sole"] < ref["size"][1]):
        raise ValueError("Invalid crown/sole registration")
    scale = (t["sole"] - t["crown"]) / (top - floor)

    def row(z):
        return t["sole"] - (z - floor) * scale

    sides = {1: [], -1: []}
    edges = set()
    for face, reg in zip(faces, regions):
        if len(face) < 3 or any(i < 0 or i >= len(v) for i in face):
            raise ValueError("Bad face indices")
        if reg == ref["hand_region"]:
            for i in face:
                sides[1 if v[i][0] > mid else -1].append(row(v[i][2]))
        if reg not in ref["exclude_regions"]:
            edges.update((min(i, j), max(i, j)) for i, j in zip(face, face[1:] + face[:1]))
    if not all(sides.values()):
        raise ValueError("Both hands must be tagged and straddle the center plane")
    # Take the lowest point of every retained edge at the sagittal plane.
    # Fail on closed legs or stray geometry instead of selecting the floor.
    cuts = []
    widths = {int(y): [] for y in ref["half_widths"]}
    for i, j in edges:
        x, _, z = v[i]
        a, _, b = v[j]
        x, a = (x - mid) * scale, (a - mid) * scale
        y, c = row(z), row(b)
        if abs(x) < .001:
            cuts.append(y)
        if abs(a) < .001:
            cuts.append(c)
        if x * a < 0:
            cuts.append(y + (c - y) * (-x / (a - x)))
        for at, xs in widths.items():
            if (y > at) != (c > at):
                xs.append(x + (a - x) * (at - y) / (c - y))
    if not cuts or not .25 < (max(cuts) - t["crown"]) / (t["sole"] - t["crown"]) < .75:
        raise ValueError("No isolated leg fork. Check pose, symmetry plane and region IDs")
    fingers = [max(sides[k]) for k in (-1, 1)]
    rows = dict(chin=row(min(p[2] for p in model[ref["chin"]]["v"])),
                fingertip=max(fingers), crotch=max(cuts))
    pairs = {}
    deviations = []
    for at, xs in widths.items():
        if not xs or not min(xs) < 0 < max(xs):
            raise ValueError(f"Missing contour on one side at row {at}")
        target = ref["half_widths"][str(at)]
        pair = [-min(xs), max(xs)]
        pairs[at] = [round(x, 2) for x in pair]
        deviations.extend(abs(x - target) for x in pair)
    return dict(scale_px_per_unit=scale, anchors=[t["crown"], t["sole"]],
                rows={k: round(x, 2) for k, x in rows.items()},
                signed_delta_px={k: round(x-t[k], 2) for k, x in rows.items()},
                fingertip_rows_by_x=[round(x, 2) for x in fingers],
                head_percent=round(100*(rows["chin"]-t["crown"])/(t["sole"]-t["crown"]), 3),
                half_widths_by_x=pairs,
                mean_abs_halfwidth_px=round(sum(deviations)/len(deviations), 2) if deviations else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", type=Path, required=True)
    p.add_argument("models", type=Path, nargs="+", help="One or more full.js or equivalent mesh JSON files")
    args = p.parse_args()
    try:
        ref = read(args.profile)
        report = [dict(file=str(m), **measure(read(m), ref)) for m in args.models]
        print(json.dumps(dict(reference=ref["ref"], models=report), ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
