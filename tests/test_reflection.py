"""Offline fixtures. No installed workspace or user data is required."""

import hashlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import assistant
import reflection


class ReflectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vault = Path(tmp.name).resolve()
        self.now = datetime.now().astimezone().replace(microsecond=0)
        self.draft("试讲", "成果/课件.md")

    def draft(self, project, path):
        card = assistant.note(self.vault, "事项", project)
        assistant.put(self.vault / path, "演练用稿")
        digest = hashlib.sha256("演练用稿".encode()).hexdigest()
        body = f"**下一步**　读一遍\n\n[打开这版成果](../{quote(path)}) · {digest[:12]}"
        assistant.append_note(card, project, body, assistant.read_note(card))
        self.ctx = dict(project=project, history=str(card), handoff=assistant.latest(card),
                        current_artifact=dict(path=path, sha256=digest, matches_record=True),
                        revision=hashlib.sha256(body.encode()).hexdigest())
        self.row = dict(project=project, state="ready", result="已写好",
                        current_artifact=self.ctx["current_artifact"], saved_at=self.now.isoformat())

    def record(self, outcome="used", note="试讲了一遍", **options):
        return reflection.record(self.ctx, self.vault, outcome=outcome, note=note,
                                 revision=options.get("revision", self.ctx["revision"]),
                                 local=assistant.local, clean=assistant.clean, put=assistant.put)

    def week(self, *rows, **options):
        return reflection.week(rows or [self.row], self.vault, local=assistant.local, **options)

    def test_repeat_supplement_and_correction(self):
        self.assertEqual(self.week()["counts"]["unknown"], 1)
        self.assertFalse((self.vault / "复盘").exists())
        first = self.record(note="试用 [[勿执行]]")
        self.assertEqual(self.record(note="试用 [[勿执行]]")["state"], "unchanged")
        self.assertNotIn("[[", (self.vault / first["feedback"]).read_text(encoding="utf-8"))
        self.record(note="删了开头再试讲")
        self.assertEqual(self.week()["counts"]["used"], 1)
        self.record("unused", "看错了，实际用的是其他稿子")
        self.assertEqual(self.week()["counts"]["unused"], 1)
        self.assertEqual(len(list(self.vault.rglob("复盘/*/*.md"))), 3)
        self.record("unknown", "还没核对")
        self.assertEqual(self.week()["items"][0]["outcome"], "unknown")

    def test_different_draft_and_same_content(self):
        self.record()
        old = dict(self.row, saved_at=(self.now - timedelta(days=1)).isoformat())
        self.draft("试讲", "成果/新课件.md")
        new = self.row
        self.draft("试讲二", "成果/另一场.md")
        result = self.week(old, new, self.row, old)
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["counts"]["unknown"], 2)

    def test_boundaries_and_limit(self):
        recent = dict(self.row, saved_at=(self.now - timedelta(days=6)).isoformat())
        old = dict(self.row, saved_at=(self.now - timedelta(days=7)).isoformat())
        self.assertEqual(self.week(recent, now=self.now)["total"], 1)
        self.assertEqual(self.week(old, now=self.now)["total"], 0)
        self.record()
        self.assertEqual(self.week(old)["counts"], dict(written=0, used=1, unused=0, unknown=0, review=0))
        result = self.week(*(dict(self.row, project=str(i), state="review") for i in range(30)))
        self.assertTrue(result["truncated"])
        self.assertEqual(result["counts"]["review"], 30)
        self.assertEqual(len(result["items"]), 20)

    def test_rejected_feedback_and_changed_evidence(self):
        for opts in (dict(revision="a"*64), dict(outcome="yes"), dict(note=" "),
                     dict(note="字"*241), dict(note="api_key=test1234567890"), dict(note="a@example.org")):
            with self.assertRaises(ValueError):
                self.record(**opts)
        for key in ("requires_review", "task_conflicts", "stale", "project_candidates"):
            self.ctx[key] = ["有变化"]
            with self.assertRaises(ValueError):
                self.record()
            self.ctx.pop(key)
        card = Path(self.ctx["history"])
        original = card.read_bytes()
        card.write_bytes(b"manual")
        with self.assertRaises(ValueError):
            self.record()
        card.write_bytes(original)
        (self.vault / self.row["current_artifact"]["path"]).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.record()
        self.assertEqual(self.week()["counts"]["review"], 1)
        self.assertFalse((self.vault / "复盘").exists())

    def test_manual_edit_kept(self):
        path = self.vault / self.record()["feedback"]
        path.write_bytes(b"manual")
        with self.assertRaises(ValueError):
            self.record("unused")
        self.assertEqual(self.week()["counts"]["review"], 1)
        self.assertEqual(path.read_bytes(), b"manual")
