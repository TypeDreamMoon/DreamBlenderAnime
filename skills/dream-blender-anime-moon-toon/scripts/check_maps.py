"""Offline texture handoff audit. No Blender, UE or project code is loaded."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

# Expected texture sRGB flag in the documented MoonToon Substrate profile.
SRGB = {"base": True, "color": True, "face_sdf": False, "sdf360": False, "hair_tip": False,
        "hair_highlight": True, "global": False, "normal": False, "data": False}
SCALARS = {"face_sdf", "sdf360", "hair_tip", "hair_highlight", "global", "data"}
EXAMPLE = {
    "profile": "MoonToon-Substrate",
    "maps": [
        dict(slot="0 Face", file="Skin.png", parameter="Base Color Map", kind="base",
             channel="RGB", uv="Skin", uv_index=0, srgb=True),
        dict(slot="0 Face", file="Threshold.png", parameter="Face SDF Map", kind="face_sdf",
             channel="R", uv="Skin", uv_index=0, srgb=False),
        dict(slot="1 Hair", file="Tips.png", parameter="Hair Tip Mask", kind="hair_tip",
             channel="R", uv="Flow", uv_index=0, srgb=False, threshold=0.5),
        dict(slot="1 Hair", file="Highlight.png", parameter="Hair Highlight Mask",
             kind="hair_highlight", channel="R", uv="Flow", uv_index=0, srgb=True)
    ],
    "preview_only": [],
    "pending": ["Confirm parent material switches and imported UV order"]
}


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError(f"duplicate field {k}")
        result[k] = v
    return result


def named(value):
    return isinstance(value, str) and bool(value.strip())


def local(root, name):
    if not named(name) or any(c in name for c in "\\:\0") or any(
            part in ("", ".", "..") for part in name.split("/")):
        raise ValueError("use a relative file name with forward slashes")
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("file outside the handoff directory or not a file")
    return path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def validate(row, profile):
    if not isinstance(row, dict) or not all(named(row.get(k)) for k in
            ("slot", "file", "parameter", "kind", "channel", "uv")):
        raise ValueError("missing slot, file, parameter, kind, channel or UV name")
    kind, channel, uv = row["kind"], row["channel"], row.get("uv_index")
    if kind not in SRGB or type(row.get("srgb")) is not bool:
        raise ValueError("unknown map kind or missing boolean srgb")
    if type(uv) is not int or uv < 0:
        raise ValueError("UV index must be a nonnegative integer")
    if kind in SCALARS:
        if channel not in ("R", "G", "B", "A") and not (kind == "face_sdf" and channel == "RG"):
            raise ValueError("specify a scalar channel, or RG for averaged face SDF")
    elif channel not in ("RGB", "RGBA"):
        raise ValueError("color and normal maps require RGB or RGBA")
    if profile == "MoonToon-Substrate":
        if row["srgb"] != SRGB[kind]:
            raise ValueError(f"{kind} expects srgb={SRGB[kind]} in this profile")
        if kind == "hair_tip" and uv != 0:
            raise ValueError("Hair Tip Mask requires UV0")
        param = row["parameter"].strip().casefold()
        if param.startswith("global mask map") and kind != "global":
            raise ValueError("use kind global for the packed sample path")
        standard = {"hair_tip": "hair tip mask", "hair_highlight": "hair highlight mask",
                    "face_sdf": "face sdf map", "base": "base color map"}
        for role, name in standard.items():
            if (param == name) != (kind == role):
                raise ValueError(f"{role} requires parameter {name} and vice versa")
        if kind == "global" and param not in ("global mask map", "global mask map 2", "global mask map 3"):
            raise ValueError("expected Global Mask Map, 2 or 3")
    if kind == "hair_tip":
        t = row.get("threshold")
        if type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t <= 1:
            raise ValueError("supply actual hair tip threshold in 0..1")


def scan(path, row, number, out):
    from PIL import Image
    with Image.open(path) as im:
        if im.format != "PNG" or getattr(im, "n_frames", 1) != 1:
            raise ValueError("expected a single PNG")
        with path.open("rb") as fp:
            bits = fp.read(25)[24]
        gray = im.mode in ("L", "I", "I;16", "I;16B", "LA")
        if bits not in (8, 16) or (not gray and im.mode not in ("RGB", "RGBA")) or (
                bits == 16 and im.mode in ("RGB", "RGBA", "LA")):
            raise ValueError("use 8-bit L/LA/RGB/RGBA or single-channel 16-bit PNG")
        im.load()
        result = dict(size=list(im.size), bits=bits, channels={})
        for label in row["channel"]:
            if gray and label == "R":
                plane = im.getchannel("L") if im.mode == "LA" else im
            elif label in im.getbands():
                plane = im.getchannel(label)
            else:
                raise ValueError(f"missing channel {label} in {im.mode}")
            low, high = plane.getextrema()
            details = result["channels"][label] = {"min": low, "max": high}
            if row["kind"] == "hair_tip":
                limit = math.ceil(row["threshold"] * (2**bits - 1))
                if bits == 8:
                    count = sum(plane.histogram()[limit:])
                else:
                    values = plane.convert("I")
                    data = values.get_flattened_data() if hasattr(values, "get_flattened_data") else values.getdata()
                    count = sum(x >= limit for x in data)
                details["texel_fraction"] = count / (im.width * im.height)
            if out:
                details["preview"] = f"{number:03d}-{label}.png"
                plane.save(out / details["preview"])
        return result


def check(manifest, out=None):
    manifest = manifest.resolve(strict=True)
    root = manifest.parent
    spec = json.loads(manifest.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    return inspect_maps(spec, root, out)


def inspect_maps(spec, root, out=None):
    if not isinstance(spec, dict) or not isinstance(spec.get("maps"), list) or not spec["maps"]:
        raise ValueError("expected a nonempty maps list")
    profile = spec.get("profile")
    if profile not in ("MoonToon-Substrate", "custom") or (
            profile == "custom" and not named(spec.get("evidence"))):
        raise ValueError("select MoonToon-Substrate or give custom profile evidence")
    for field in ("preview_only", "pending"):
        if not isinstance(spec.get(field, []), list) or not all(map(named, spec.get(field, []))):
            raise ValueError(f"{field} must be a list of strings")
    previews = {digest(local(root, p)) for p in spec.get("preview_only", [])}
    if out:
        out.mkdir(parents=True, exist_ok=False)
    seen, spaces, bindings = set(), {}, {}
    report = dict(engine_verified=False, scope="declared maps and PNG samples only",
                  profile=profile, pending=spec.get("pending", []), maps=[], warnings=[], errors=[])
    for n, row in enumerate(spec["maps"], 1):
        try:
            validate(row, profile)
            path = local(root, row["file"])
            sha = digest(path)
            if sha in previews:
                raise ValueError("matches a preview-only texture")
            if row.get("sha256", sha) != sha:
                raise ValueError("stale texture digest")
            slot = (row["slot"].strip().casefold(), row["parameter"].strip().casefold())
            key = (*slot, row["channel"])
            if key in seen:
                raise ValueError("duplicate slot/parameter/channel")
            binding = (path, row["uv"], row["uv_index"])
            if bindings.get(slot, binding) != binding:
                raise ValueError("one slot parameter cannot bind different textures or UVs")
            if spaces.get(path, row["srgb"]) != row["srgb"]:
                raise ValueError("one texture has incompatible srgb declarations")
            stats = scan(path, row, n, out)
            if row["kind"] in SCALARS:
                for k, v in stats["channels"].items():
                    if v["min"] == v["max"] or v.get("texel_fraction") in (0, 1):
                        report["warnings"].append(f"map {n} {k}: constant value or uniform threshold result")
            seen.add(key)
            spaces[path] = row["srgb"]
            bindings[slot] = binding
            report["maps"].append(dict(row, sha256=sha, samples=stats))
        except (KeyError, OSError, ValueError, TypeError) as err:
            report["errors"].append(f"map {n}: {err}")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--template", action="store_true")
    group.add_argument("--manifest", type=Path)
    p.add_argument("--out", type=Path, help="new directory for report and raw channel previews")
    a = p.parse_args()
    if a.template:
        print(json.dumps(EXAMPLE, ensure_ascii=False, indent=2))
        return 0
    try:
        result = check(a.manifest, a.out)
        text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
        if a.out:
            with (a.out / "report.json").open("x", encoding="utf8") as f:
                f.write(text + "\n")
        print(text)
        return 1 if result["errors"] else 0
    except ImportError:
        p.error("PNG inspection needs Pillow. Use an existing environment or ask before installing.")
    except (OSError, ValueError, TypeError) as err:
        p.error(str(err))


if __name__ == "__main__":
    sys.exit(main())
