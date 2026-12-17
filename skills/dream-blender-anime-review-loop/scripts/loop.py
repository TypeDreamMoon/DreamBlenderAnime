"""Local review receipts. A human or an independent session supplies every verdict."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import uuid

WEIGHTS = dict(overall=30, structure=25, detail=20, generalization=15, technical=10)
CHECKS = ("viewed", "matched", "frozen", "holdout", "reopened")


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def sha(path):
    require(path.is_file() and path.stat().st_size, f"Missing or empty file: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def snapshot(path, root):
    path = Path(path).resolve()
    try:
        name = os.path.relpath(path, root)
    except ValueError:  # Different Windows volumes.
        name = str(path)
    return dict(file=Path(name).as_posix(), sha256=sha(path))


def verify(files, root):
    for item in files:
        path = root / item["file"]
        require(sha(path) == item["sha256"], f"Changed evidence: {path}. Restore it or start a new review.")


def init(args, root):
    require(text(args.maker) and text(args.reviewer) and
            args.maker.strip().casefold() != args.reviewer.strip().casefold(), "Use two distinct roles")
    require(0 < args.target <= 100 and 0 <= args.floor <= 10 and args.rounds >= 1, "Invalid limits")
    return dict(run=uuid.uuid4().hex, mode=args.mode, maker=args.maker.strip(),
                reviewer=args.reviewer.strip(), target=args.target, floor=args.floor,
                rounds=args.rounds, inputs=[snapshot(p, root) for p in [args.brief, *args.reference]],
                phase="make", history=[], pending=None, best=None, stalled=0)


def submit(state, args, root):
    require(state["phase"] == "make" and args.by == state["maker"], "Not the maker's turn")
    require(text(args.change), "Describe what changed")
    fields = ["asset", "overall", "detail", "holdout"]
    if state["mode"] == "rig" or args.motion:
        require(args.motion, "Rig review needs a continuous clip")
        fields.append("motion")
    files = {k: snapshot(getattr(args, k), root) for k in fields}
    for k in ("overall", "detail", "holdout"):
        require(Path(files[k]["file"]).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".exr"},
                f"{k} must be a view, not a report")
    views = {files[k]["sha256"] for k in ("overall", "detail", "holdout")}
    require(len(views) == 3, "Supply three distinct views including an independent holdout")
    require(views.isdisjoint(item["sha256"] for item in state["inputs"]),
            "A frozen reference cannot serve as a candidate view")
    if "motion" in files:
        require(Path(args.motion).suffix.lower() in {".mp4", ".mov", ".webm", ".mkv", ".avi"},
                "Use a motion clip")
    asset = files["asset"]
    require(not any(asset["file"] == r["file"] for r in state["inputs"]), "Protect original inputs")
    for old in state["history"]:
        for ref in old["files"].values():
            if any(ref["file"] == cur["file"] for cur in files.values()):
                verify([ref], root)
    packet = dict(round=len(state["history"])+1, files=files, change=args.change)
    raw = json.dumps([state["run"], packet], sort_keys=True).encode()
    packet["ticket"] = hashlib.sha256(raw).hexdigest()
    state.update(phase="review", pending=packet)


def blockers(report):
    return {x["id"] for x in report["issues"] if x["priority"] != "P2"}


def decide(state, args):
    require(state["phase"] == "review" and args.by == state["reviewer"], "Not the reviewer's turn")
    r = json.loads(args.report.read_text(encoding="utf-8-sig"))
    require(isinstance(r, dict) and r.get("ticket") == state["pending"]["ticket"], "Stale or missing ticket")
    require(r.get("verdict") in ("approve", "revise", "evidence"), "Invalid verdict")
    require(text(r.get("reason")) and text(r.get("keep")), "Specify evidence and what to keep")
    issues = r.get("issues")
    require(isinstance(issues, list), "Missing issues list")
    for item in issues:
        require(isinstance(item, dict) and item.get("priority") in ("P0", "P1", "P2") and
                all(text(item.get(k)) for k in ("id", "where", "observed", "target", "retest")),
                "Each issue needs an id, priority, location, observation, target and retest")
    ids = {i["id"] for i in issues}
    require(len(ids) == len(issues), "Duplicate issue ID")
    history = state["history"]
    old = blockers(history[-1]["report"]) if history else set()
    fixed = r.get("resolved", {})
    require(isinstance(fixed, dict) and all(text(v) for v in fixed.values()), "Give retest evidence by ID")
    require(set(fixed) <= old and not set(fixed) & ids and old == (old & blockers(r)) | set(fixed),
            "Re-test each prior blocker or keep it open")
    checks = r.get("checks")
    require(isinstance(checks, dict) and all(type(checks.get(k)) is bool for k in CHECKS),
            "All checks must be explicit booleans")
    missing = [k for k in CHECKS if not checks[k]]
    scores = r.get("scores")
    total = None
    reasons = list(missing)
    if r["verdict"] == "evidence":
        require(scores is None and blockers(r), "Missing evidence needs a blocker and no scores")
    else:
        require(checks["viewed"] and isinstance(scores, dict) and scores.keys() == WEIGHTS.keys(),
                "View the asset evidence and score every dimension")
        for k, v in scores.items():
            require(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 10, "Invalid score: "+k)
            if v < state["floor"]:
                reasons.append("floor:"+k)
        total = sum(scores[k]*v for k, v in WEIGHTS.items())/10
        if total < state["target"]:
            reasons.append("total")
    reasons.extend(sorted(blockers(r)))
    if r["verdict"] != "approve":
        reasons.append(r["verdict"])
    require(not reasons or issues, "When not passing, give a concrete next action")
    candidate = dict(**state["pending"], report=r, total=total, reasons=reasons)
    history.append(candidate)
    state["pending"] = None
    state["phase"] = "make" if reasons else "pass"
    # A best working copy is not an approval. Exclude missing proofs and P0 failures.
    if total is not None and not missing and not any(i["priority"] == "P0" for i in issues):
        best = state["best"]
        if not best or total > best["total"] or not reasons:
            state["best"] = dict(round=len(history), total=total, asset=candidate["files"]["asset"])
    progress = not history[:-1] or bool(fixed)
    if len(history) > 1 and total is not None:
        previous = history[-2]["total"]
        progress |= previous is None or total > previous
    state["stalled"] = 0 if progress else state["stalled"]+1
    if reasons and (len(history) >= state["rounds"] or state["stalled"] >= 2):
        state["phase"] = "stop"
        state["stop_reason"] = "round_limit" if len(history) >= state["rounds"] else "stalled"


def run(a):
    root = a.directory.resolve()
    path = root / "state.json"
    if a.action == "init":
        state = init(a, root)
        root.mkdir(parents=True, exist_ok=False)
    else:
        state = json.loads(path.read_text(encoding="utf-8"))
        verify(state["inputs"], root)
        if state["pending"]:
            verify(state["pending"]["files"].values(), root)
        if state["best"]:
            verify([state["best"]["asset"]], root)
        if state["phase"] == "pass":
            verify(state["history"][-1]["files"].values(), root)
        if a.action == "submit":
            submit(state, a, root)
        elif a.action == "decide":
            decide(state, a)
    if a.action != "status":
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=root, delete=False) as f:
            json.dump(state, f, ensure_ascii=False, indent=2, allow_nan=False)
        os.replace(f.name, path)
    summary = {k:v for k,v in state.items() if k != "history"}
    if state["history"]:
        summary["last"] = state["history"][-1]
    if a.action == "status" and a.blind:
        require(state["phase"] == "review", "No pending review")
        # Hide claims and past ratings. The source files still need neutral labels.
        summary = {k: state[k] for k in ("mode", "target", "floor", "inputs")}
        summary["pending"] = {k: state["pending"][k] for k in ("round", "ticket", "files")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "submit", "decide", "status"):
        p = commands.add_parser(name)
        p.add_argument("directory", type=Path)
        if name == "status":
            p.add_argument("--blind", action="store_true", help="Pending views without notes or past scores")
        if name == "init":
            p.add_argument("--mode", choices=("model", "rig"), required=True)
            for key in ("brief", "maker", "reviewer"):
                p.add_argument("--"+key, required=True)
            p.add_argument("--reference", action="append", default=[])
            p.add_argument("--target", type=float, default=90)
            p.add_argument("--floor", type=float, default=8)
            p.add_argument("--rounds", type=int, default=4)
        if name in ("submit", "decide"):
            p.add_argument("--by", required=True)
        if name == "submit":
            for key in ("asset", "overall", "detail", "holdout", "change", "motion"):
                p.add_argument("--"+key, required=key!="motion")
        if name == "decide":
            p.add_argument("--report", type=Path, required=True)
    a = parser.parse_args()
    try:
        run(a)
    except (OSError, ValueError, KeyError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
