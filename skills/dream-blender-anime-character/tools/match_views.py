"""Compare landmark heights before modeling. The input is UTF-8 JSON of pixel rows.
Use independently measured heights in de-rolled images, positive downwards.
No pixels or meshes are changed. Uncalibrated output is in front-image pixels.
"""
import argparse
import json
import math
from pathlib import Path


def compare(views, eye_chin_mm=None):
    if not isinstance(views, dict) or "front" not in views or len(views) < 2:
        raise ValueError("Provide front and at least one other named view")
    if eye_chin_mm is not None and (not math.isfinite(eye_chin_mm) or eye_chin_mm <= 0):
        raise ValueError("Eye-to-chin distance must be positive")
    for name, rows in views.items():
        if not isinstance(rows, dict) or "eye" not in rows or "chin" not in rows:
            raise ValueError(f"{name} needs eye and chin pixel rows")
        if not all(type(y) in (int, float) and math.isfinite(y) for y in rows.values()):
            raise ValueError(f"{name} expects finite numeric pixel rows")
        if rows["chin"] <= rows["eye"]:
            raise ValueError(f"{name} chin must be below eye in image coordinates")

    ref = views["front"]
    span = ref["chin"] - ref["eye"]
    result = {}
    for name, rows in views.items():
        height = rows["chin"] - rows["eye"]
        gain = span / height
        shift = ref["eye"] - gain * rows["eye"]
        aligned = {k: y*gain + shift for k, y in rows.items()}
        residual = {k: round(aligned[k] - ref[k], 4) for k in ref
                    if k in aligned and k not in ("eye", "chin")}
        info = dict(scale_to_front=gain, offset_y_px=shift,
                    front_rows={k: round(v, 4) for k, v in aligned.items()},
                    delta_y_front_px=residual)
        if name != "front":
            if residual:
                info["largest_residual"] = max(residual, key=lambda k: abs(residual[k]))
            else:
                info["warning"] = "Only anchors are shared. No independent check of proportions."
        if eye_chin_mm is not None:
            info["mm_per_source_pixel"] = eye_chin_mm / height
            info["delta_y_mm"] = {k: round(v * eye_chin_mm / span, 5) for k, v in residual.items()}
        result[name] = info
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--eye-chin-mm", type=float)
    args = parser.parse_args()
    data = json.loads(args.rows.read_text(encoding="utf-8-sig"))
    print(json.dumps(compare(data, args.eye_chin_mm), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
