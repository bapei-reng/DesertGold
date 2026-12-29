"""Exercise the recorded files after a restart, including the shared 0..99 control."""
import gzip
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from ai.reinforcement.audit import audit, audit_training, rows
from ai.reinforcement.recording import TEMPLATES, load
from ai.reinforcement.report import build
from ai.reinforcement.train import Config, train


class RecordingTests(unittest.TestCase):
    def setUp(self):
        stack = tempfile.TemporaryDirectory()
        self.addCleanup(stack.cleanup)
        self.folder = Path(stack.name) / "risk"
        self.cfg = Config(updates=120, validate_every=60, validation_games=20)

    def test_resume_with_superseded_updates_and_torn_line(self):
        p = self.folder
        with redirect_stdout(io.StringIO()):
            train(p, self.cfg, stop_after=1)
            self.assertEqual(load(p / "first.json")["step"], 1)
            with (p / "updates.jsonl").open("a", encoding="utf-8") as log:
                log.write('{"step":2,"session":"orphan"}\n{"step":3')
            train(p, self.cfg, resume=True)
        meta = load(p / "manifest.json")
        self.assertEqual(audit_training(p, meta)["skipped_log_lines"], 2)
        self.assertEqual([s["through_step"] for s in meta["sessions"]], [1, 120])
        logs = (p / "updates.jsonl").read_text(encoding="utf-8").splitlines()
        actual = [json.loads(line) for line in logs[:1] + logs[3:]]
        for r in rows(p / "rl_diagnostics.csv"):
            subset = actual[int(r["step_start"]) - 1:int(r["step_end"])]
            self.assertEqual(r["session"], subset[0]["session"])
            self.assertEqual(float(r["epsilon_start"]), subset[0]["epsilon"])
            self.assertEqual(float(r["lr_end"]), subset[-1]["lr"])
            optional = [u for u in subset if not u["forced"]]
            for action in ("mine", "return"):
                if optional:
                    self.assertAlmostEqual(float(r["mean_q_" + action]),
                                           sum(u["q_" + action] for u in optional) / len(optional))
        (p / "updates.jsonl").write_text("\n".join(logs[:-1]), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Missing update"):
            audit_training(p, meta)

    def test_full_report_and_rejection_of_bad_data(self):
        p = self.folder
        with redirect_stdout(io.StringIO()):
            train(p, self.cfg)
            folder = build(p, split="train", limit=100, plots=False)
        self.assertFalse((folder / "INCOMPLETE").exists())
        checks = load(folder / "audit.json")
        self.assertEqual(checks["paired_games"], 100)
        self.assertEqual(checks["fixed"]["reached"], 86)
        self.assertEqual(checks["fixed"]["gold"], 10)
        self.assertEqual(load(folder / "fixed/summary.json")["mean_score"], -7950)
        self.assertEqual(checks["training"]["last_update"], 120)
        self.assertGreater(checks["agent_a"]["feature_rows"], 0)
        with gzip.open(folder / "training_samples.jsonl.gz", "rt", encoding="utf-8") as f:
            self.assertEqual(json.loads(next(f))["episode"], 1)
        for name, template in [("trajectories", "trajectory_record"), ("decisions", "decision_record")]:
            with gzip.open(folder / (name + ".jsonl.gz"), "rt", encoding="utf-8") as f:
                self.assertEqual(json.loads(next(f)).keys(), load(TEMPLATES / (template + ".json")).keys())
        with self.assertRaises(FileExistsError):
            build(p, split="train", limit=100, plots=False)
        pair = folder / "paired.csv"
        pair.write_bytes(pair.read_bytes().splitlines(keepends=True)[0])
        with self.assertRaisesRegex(ValueError, "Unpaired games"):
            audit(folder)
        (p / "best.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            build(p, split="validation", plots=False)
