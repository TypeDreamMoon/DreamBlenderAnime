"""Find the optional quad-retopology skill and run its read-only mesh audits."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

SOURCE = "https://github.com/YILING0013/quad-retopology"
REQUIRED = ("SKILL.md", "scripts/retopo_loops.py", "scripts/retopo_metrics.py",
            "scripts/retopo_core.py", "scripts/blender_io.py")


def locate(explicit):
    if explicit:
        return explicit.expanduser().resolve()
    adjacent = Path(__file__).resolve().parents[2] / "quad-retopology"
    if adjacent.exists():
        return adjacent
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return (home / "skills" / "quad-retopology").resolve()


def main(binary):
    p = argparse.ArgumentParser(prog="dream.py retopo", description=__doc__)
    p.add_argument("--skill-dir", type=Path, help="trusted quad-retopology skill directory")
    p.add_argument("--check", action="store_true", help="check files only, without executing external code")
    p.add_argument("--blender")
    p.add_argument("--input", type=Path)
    p.add_argument("--mesh")
    p.add_argument("--out", type=Path)
    p.add_argument("--groups", nargs="+", help="expected closed loops, e.g. LOOP_*")
    p.add_argument("--arcs", nargs="+", help="expected open arcs, e.g. ARC_*")
    p.add_argument("--mode", choices=("control", "base", "evaluated"), default="control")
    p.add_argument("--metrics", action="store_true", help="also run the external default quality gates")
    a = p.parse_args(sys.argv[2:])
    root = locate(a.skill_dir)
    missing = [name for name in REQUIRED if not (root / name).is_file()]
    if missing:
        p.error(f"Missing quad-retopology files in {root}: {missing}. "
                f"Use --skill-dir or ask before installing from {SOURCE}. No installation attempted.")
    print("Located quad-retopology:", root, flush=True)
    if a.check:
        if any((a.input, a.mesh, a.out, a.groups, a.arcs, a.metrics)):
            p.error("--check is a standalone file check")
        return
    if not a.input or not a.input.is_file() or a.input.suffix.lower() != ".blend" or not a.mesh or not a.out:
        p.error("provide --input scene.blend --mesh Object --out NEW_DIRECTORY")
    prefix = [binary(a.blender), "--background", "--factory-startup", "--disable-autoexec",
              str(a.input.resolve()), "--python-exit-code", "9", "--python"]
    a.out.mkdir(parents=True, exist_ok=False)
    flags = ["--retopo", a.mesh, "--mesh-mode", a.mode]
    loops = ["--borders"]
    if a.groups:
        loops.extend(["--groups", *a.groups])
    if a.arcs:
        loops.extend(["--arcs", *a.arcs])
    jobs = [("loops", loops)]
    if a.metrics:
        jobs.append(("metrics", ["--no-qa-object"]))
    failures = []
    for name, options in jobs:
        stem = a.out.resolve() / name
        script = root / "scripts" / ("retopo_" + name + ".py")
        result = subprocess.run([*prefix, str(script), "--", *flags, *options, "--out", str(stem)])
        report = stem.with_suffix(".json")
        if not report.is_file():
            raise SystemExit(f"{name}: no report (Blender exit {result.returncode})")
        data = json.loads(report.read_text(encoding="utf-8"))
        if result.returncode or data.get("passed") is not True:
            failures.append(name)
        print(name, report)
    if failures:
        raise SystemExit("Review required: " + ", ".join(failures))
