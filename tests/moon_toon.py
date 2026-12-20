"""Portable tests for MoonToon texture checks, with no game or Blender dependency."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--skills", type=Path, default=root / "skills")
script = parser.parse_args().skills.resolve() / "dream-blender-anime-moon-toon/scripts/check_maps.py"


def run(*args, expected=0):
    cmd = [sys.executable, "-B", "-X", "utf8", str(script), *map(str, args)]
    r = subprocess.run(cmd, encoding="utf8", capture_output=True)
    assert r.returncode == expected, (args, r.stdout[-500:], r.stderr[-500:])
    if r.stdout:
        return json.loads(r.stdout)


(root / ".tmp").mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=root / ".tmp") as temp:
    d = Path(temp)
    path = d / "maps.json"
    example = run("--template")
    demo = example["maps"]
    Image.new("RGB", (3, 2), (19, 86, 230)).save(d / "Skin.png")
    Image.new("RGB", (3, 2), (95, 18, 87)).save(d / "Highlight.png")
    Image.new("L", (3, 2), 0).save(d / "OldLighting.png")
    for name, mode, values in (("Threshold", "I;16", [70, 3200, 63000]), ("Tips", "L", [0, 127, 128])):
        im = Image.new(mode, (3, 1))
        for i, value in enumerate(values):
            im.putpixel((i, 0), value)
        im.save(d / (name + ".png"))
    example["preview_only"] = ["OldLighting.png"]

    def check(rows, *args, expected=0, **extra):
        path.write_text(json.dumps(dict(example, maps=rows, **extra)), encoding="utf8")
        return run("--manifest", path, *args, expected=expected)

    check(demo)
    assert len(list(d.iterdir())) == 6
    out = d / "check"
    report = check(demo, "--out", out)
    assert report == json.loads((out / "report.json").read_text(encoding="utf8"))
    assert report["engine_verified"] is False and len(report["maps"]) == 4
    assert report["maps"][2]["samples"]["channels"]["R"]["texel_fraction"] == 1/3
    with Image.open(out / "002-R.png") as preview:
        assert preview.getextrema() == (70, 63000)
    check(demo, "--out", out, expected=2)
    check(demo, profile="custom", expected=2)
    check([dict(demo[3], srgb=False)], profile="custom", evidence="fixture linear input")
    packed = dict(demo[3], kind="global", parameter="Global Mask Map", srgb=False)
    check([packed, dict(packed, channel="B")])
    for bad in (
        [dict(demo[0], file="../Skin.png")], [dict(demo[0], sha256="changed")],
        [dict(demo[1], srgb=True)], [dict(demo[1], channel="G")],
        [dict(demo[2], uv_index=1)], [dict(demo[2], parameter="Global Mask Map")],
        [dict(demo[2], file="OldLighting.png")], [dict(demo[3], srgb=False)],
        [dict(demo[3], channel="A")], [packed, packed], [packed, demo[3]],
        [packed, dict(packed, channel="B", file="Skin.png")],
    ):
        assert check(bad, expected=1)["errors"]
    path.write_text('{"maps":[],"maps":[]}', encoding="utf8")
    run("--manifest", path, expected=2)
print("MoonToon: file, 16-bit PNG, preview separation, UV and color-space checks passed")
