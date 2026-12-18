"""Relocation and refusal cases for the offline input checker."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "dream.py"


def run(*args, ok=True):
    result = subprocess.run([sys.executable, "-B", str(CLI), "inputs", *args],
                            env=dict(os.environ, PYTHONUTF8="1"), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != (0 if ok else 2):
        raise AssertionError((result.returncode, result.stdout, result.stderr))
    return result


(ROOT / ".tmp").mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=ROOT / ".tmp") as tmp:
    origin = Path(tmp) / "input"
    origin.mkdir()
    (origin / "参考 图").mkdir()
    for name in ("base.blend", "step.md", "参考 图/side.png", "draft.py"):
        (origin / name).write_text("raise RuntimeError()", encoding="utf-8")
    manifest = origin / "inputs.json"
    args = ("pin", manifest, "--source", "base.blend", "--recipe", "step.md",
            "--include", "参考 图/side.png", "--include", "draft.py")
    run(*args)
    original = manifest.read_bytes()
    run(*args, ok=False)
    assert manifest.read_bytes() == original
    assert str(origin) not in original.decode("utf-8")
    moved = Path(tmp) / "新 位置"
    shutil.copytree(origin, moved)
    target = moved / "inputs.json"
    run("check", target)
    (moved / "step.md").write_bytes(b"changed")
    assert "input changed" in run("check", target, ok=False).stderr
    (moved / "step.md").unlink()
    run("check", target, ok=False)
    for bad in ("../input/base.blend", "/base.blend", "x:foo", "base.blend", "BASE.blend", "a\\b", "NUL.txt"):
        data = json.loads(original)
        data["files"][bad] = data["files"]["base.blend"]
        if bad == "base.blend":
            data["recipe"] = bad
        manifest.write_text(json.dumps(data), encoding="utf-8")
        run("check", manifest, ok=False)
    manifest.write_text('{"schema":"first","schema":"second"}', encoding="utf-8")
    assert "duplicate key" in run("check", manifest, ok=False).stderr
    run("pin", origin / "no.json", "--source", "base.blend", "--recipe", "step.md",
        "--include", "base.blend", ok=False)
    assert not (origin / "no.json").exists()
print("Portable input checks passed")
