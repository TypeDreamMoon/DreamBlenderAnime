"""Run offline. Synthetic byte fixtures test receipts, not visual quality."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Review(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.n = 0
        for file in ("说明.md", "art.png", "full.png", "side.png", "extra.png", "motion.mp4"):
            (self.root / file).write_text(file, encoding="utf-8")

    def cli(self, *args, fail=False):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT/"dream.py"),
                                 "review-loop", args[0], "run", *args[1:]],
                                cwd=self.root, capture_output=True, encoding="utf-8")
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def init(self, mode="model", limit=4, reviewer="art", fail=False):
        return self.cli("init", "--mode", mode, "--brief", "说明.md", "--reference", "art.png",
                        "--maker", "build", "--reviewer", reviewer, "--rounds", str(limit), fail=fail)

    def submit(self, motion=False, fail=False, holdout="extra.png"):
        self.n += 1
        asset = f"v{self.n}.blend"
        (self.root / asset).write_bytes(asset.encode())
        args = ("--motion", "motion.mp4") if motion else ()
        return self.cli("submit", "--by", "build", "--change", "形状复查", "--asset", asset,
                        "--overall", "full.png", "--detail", "side.png", "--holdout", holdout,
                        *args, fail=fail)

    def rating(self, submitted, verdict="approve"):
        return dict(ticket=submitted["pending"]["ticket"], verdict=verdict,
                    scores=dict(overall=9, structure=9, detail=9, generalization=9, technical=9),
                    checks=dict(viewed=True, matched=True, frozen=True, holdout=True, reopened=True),
                    reason="斜视与局部实拍", keep="剪影", issues=[], resolved={})

    @staticmethod
    def issue(priority="P1"):
        return dict(id="A01", priority=priority, where="F015", observed="跳变", target="平顺", retest="回落")

    def decide(self, report, actor="art", fail=False):
        (self.root / "report.json").write_text(json.dumps(report), encoding="utf8")
        return self.cli("decide", "--by", actor, "--report", "report.json", fail=fail)

    def test_feedback_and_retest(self):
        self.init(reviewer="build", fail=True)
        self.init()
        self.init(fail=True)
        self.submit(holdout="side.png", fail=True)
        first = self.rating(self.submit())
        self.submit(fail=True)
        self.decide(first, "build", fail=True)
        first["issues"] = [self.issue()]
        first["scores"] = {k:10 for k in first["scores"]}
        r = self.decide(first)
        self.assertEqual((r["phase"], r["last"]["total"]), ("make", 100))
        next_report = self.rating(self.submit())
        self.decide(first, fail=True)
        self.decide(next_report, fail=True)
        next_report["resolved"] = {"A01":"回落已核对"}
        self.assertEqual(self.decide(next_report)["phase"], "pass")
        self.submit(fail=True)
        self.assertEqual(self.cli("status")["best"]["round"], 2)

    def test_blind_packet(self):
        self.init()
        self.cli("status", "--blind", fail=True)
        self.submit(holdout="art.png", fail=True)
        self.submit(holdout="full.png", fail=True)
        first = self.rating(self.submit(), "revise")
        first["issues"] = [self.issue()]
        self.decide(first)
        second = self.submit()
        packet = self.cli("status", "--blind")
        self.assertEqual(set(packet), {"mode", "target", "floor", "inputs", "pending"})
        self.assertEqual(set(packet["pending"]), {"round", "ticket", "files"})
        self.assertEqual(packet["pending"]["ticket"], second["pending"]["ticket"])
        self.assertEqual(packet["pending"]["round"], 2)
        self.assertIn("A01", self.cli("status")["last"]["reasons"])

    def test_rig_and_missing_evidence(self):
        self.init("rig")
        self.submit(fail=True)
        r = self.rating(self.submit(True), "evidence")
        r["scores"] = None
        r["checks"]["viewed"] = False
        r["issues"] = [self.issue("P0")]
        self.assertIsNone(self.decide(r)["best"])
        r = self.rating(self.submit(True))
        r["resolved"] = {"A01":"确认"}
        r["scores"]["technical"] = True
        self.decide(r, fail=True)
        r["scores"]["technical"] = 9
        r["checks"]["frozen"] = False
        r["issues"] = [dict(self.issue("P0"), id="A02")]
        self.assertIn("frozen", self.decide(r)["last"]["reasons"])

    def test_floor_total_and_stall(self):
        self.init()
        for i in range(3):
            r = self.rating(self.submit(), "revise")
            r["issues"] = [self.issue()]
            r["scores"] = dict(overall=10, structure=10, detail=10, generalization=7, technical=10)
            if i:
                r["scores"]["overall"] = 7
            response = self.decide(r)
            self.assertIn("floor:generalization", response["last"]["reasons"])
            if i:
                self.assertIn("total", response["last"]["reasons"])
        self.assertEqual(response["stop_reason"], "stalled")
        self.assertEqual(response["best"]["round"], 1)

    def test_veto_and_budget(self):
        self.init(limit=1)
        r = self.rating(self.submit(), "revise")
        r["issues"] = [self.issue("P2")]
        status = self.decide(r)
        self.assertEqual((status["phase"], status["stop_reason"]), ("stop", "round_limit"))
        self.submit(fail=True)

    def test_changed_asset_or_evidence(self):
        self.init()
        r = self.rating(self.submit())
        for file in ("v1.blend", "side.png", "说明.md", "art.png"):
            path = self.root / file
            old = path.read_bytes()
            path.write_bytes(b"changed")
            self.decide(r, fail=True)
            path.write_bytes(old)
        self.assertEqual(self.decide(r)["phase"], "pass")
        (self.root / "extra.png").unlink()
        self.cli("status", fail=True)


if __name__ == "__main__":
    unittest.main()
