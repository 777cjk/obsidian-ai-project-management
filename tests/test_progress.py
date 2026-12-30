"""Progress-only saves through the installed assistant in fictional workspaces."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import test_follow_up as visits


class Progress(unittest.TestCase):
    setUp = visits.FollowUp.setUp
    cli = visits.FollowUp.cli
    draft = visits.FollowUp.draft
    visit_on = visits.FollowUp.visit_on
    feedback = visits.FollowUp.feedback
    name = "布展"

    def resume(self):
        return self.cli("resume", "--project", self.name)

    def progress(self, action, *extra, revision=None, fail=False):
        if revision is None:
            revision = self.resume()["revision"] or "not-available"
        return self.cli("save", "--project", self.name, "--keep-current",
                        "--result", "已核对场地", "--evidence", "现场记录",
                        "--next", action, "--revision", revision, *extra, fail=fail)

    def test_day_ten_progress_preserves_draft_and_feedback_without_new_writing(self):
        first = self.draft(self.name, "展板清单", "带三块展板", "核对场地")
        self.visit_on(first, 10)
        self.feedback(self.name, "used", "照着清单装车了")
        draft = Path(first["artifact"])
        original = draft.read_bytes()
        before = self.resume()
        self.assertEqual(self.cli("week")["counts"]["written"], 0)
        self.progress("确认货梯尺寸", revision=before["revision"])
        after = self.resume()
        self.assertIn("已核对场地", after["handoff"])
        self.assertEqual(after["current_artifact"]["path"], "成果/展板清单.md")
        self.assertEqual(draft.read_bytes(), original)
        self.assertEqual(after["usage"], before["usage"])
        self.assertEqual(after["usage"]["note"], "照着清单装车了")
        weekly = self.cli("week")
        self.assertEqual(weekly["counts"]["written"], 0)
        self.assertEqual(weekly["progress_total"], 1)
        self.assertEqual(weekly["progress"][0]["result"], "已核对场地")
        self.assertEqual(self.cli("follow-up", "--mode", "week")["weekly"]["progress"], weekly["progress"])

    def test_changed_next_step_keeps_waiting_until_explicitly_reopened(self):
        self.draft(self.name, "清单", "需要货梯", "核对场地", "--status", "waiting")
        self.progress("确认货梯尺寸")
        self.assertEqual(self.cli("day")["groups"]["waiting"], [self.name])
        self.assertEqual(self.cli("follow-up", "--project", self.name)["mode"], "quiet")
        self.progress("确认货梯尺寸", "--status", "open")
        visit = self.cli("follow-up", "--project", self.name)
        self.assertEqual(visit["selected"]["next_action"], "确认货梯尺寸")

    def test_latest_handoff_keeps_the_versioned_source(self):
        source = self.source / "进场须知.md"
        source.write_text("布展时从西门进场", encoding="utf-8")
        plan = self.cli("plan", "--source", source, "--project", self.name)
        self.cli("build", "--confirm", plan["confirm"])
        ref = self.resume()["hits"][0]["ref"]
        self.draft(self.name, "路线", "从西门进场", "核对场地", "--ref", ref)
        self.progress("确认货梯尺寸")
        handoff = self.resume()["handoff"]
        self.assertIn("确认货梯尺寸", handoff)
        self.assertIn(ref.replace("@", " · "), handoff)
        self.assertIn(source.name, handoff)

    def test_remounted_source_preserves_only_verified_local_pointer(self):
        source = self.source / "进场说明.md"
        source.write_text("布展的原始依据，未获重读许可", encoding="utf-8")
        plan = self.cli("plan", "--project", self.name, "--source", source)
        self.assertFalse(plan["source_content_read"])
        self.assertNotIn("原始依据", str(plan))
        self.assertFalse((self.workspace / ".sources/raw").exists())
        self.cli("build", "--confirm", plan["confirm"])
        ref = self.resume()["hits"][0]["ref"]
        saved = self.draft(self.name, "现场清单", "清单内容", "去问老师", "--ref", ref)
        ledger = self.workspace / ".sources/library.json"
        initial = ledger.read_text(encoding="utf-8")
        data = json.loads(initial)
        # Simulate the same file under a new device number, without remounting a disk.
        next(iter(data.values()))["stamp"][2] += 1
        ledger.write_text(json.dumps(data), encoding="utf-8")
        self.assertFalse(self.resume()["hits"])
        for view in (self.cli("resume", "--project", self.name, "--compact"), self.cli("follow-up")):
            self.assertEqual(view["review_type"], "source_identity")
            self.assertEqual(view["current_artifact"]["path"], "成果/现场清单.md")
            self.assertNotIn("原始依据", str(view))
            self.assertNotIn("去问老师", str(view))
            self.assertIsNone(view.get("selected"))
        self.assertEqual(self.progress("改进度", fail=True)["code"], "review_required")
        original = Path(saved["artifact"]).read_bytes()
        Path(saved["artifact"]).write_text("未核对手改", encoding="utf-8")
        self.assertNotIn("current_artifact", self.cli("follow-up"))
        Path(saved["artifact"]).write_bytes(original)
        refresh = self.cli("plan", "--project", self.name, "--source", source)
        self.assertFalse(refresh["source_content_read"])
        self.assertFalse(self.resume()["hits"])
        self.cli("build", "--confirm", refresh["confirm"])
        self.assertEqual(self.resume()["hits"][0]["ref"], ref)
        self.assertEqual(self.cli("follow-up")["mode"], "today")

    def test_missing_conflicting_stale_and_changed_drafts_cannot_be_kept(self):
        self.progress("确认货梯尺寸", fail=True)
        self.assertEqual(self.cli("day")["registered"], 0)
        first = self.draft(self.name, "清单", "需要货梯", "核对场地")
        card, draft = Path(first["project"]), Path(first["artifact"])
        other = self.vault / "成果/另一稿.md"
        other.write_text("改用楼梯", encoding="utf-8")
        initial = card.read_bytes()
        stale = self.resume()["revision"]
        # argparse can reject mutually exclusive options before JSON output.
        conflict = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", self.script, "--workspace", self.workspace,
             "save", "--project", self.name, "--keep-current", "--artifact", "成果/另一稿.md",
             "--result", "换稿", "--next", "核对", "--evidence", "口述", "--revision", stale],
            cwd=self.root, env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                                    PYTHONPATH=""), capture_output=True, timeout=30)
        self.assertEqual(conflict.returncode, 2, conflict.stdout + conflict.stderr)
        self.assertEqual(card.read_bytes(), initial)
        self.progress("确认货梯尺寸", revision=stale)
        saved = card.read_bytes()
        self.progress("用过期进度覆盖", revision=stale, fail=True)
        self.assertEqual(card.read_bytes(), saved)
        draft.write_text("手动改为一楼", encoding="utf-8")
        self.progress("沿用旧稿", fail=True)
        self.assertEqual(card.read_bytes(), saved)
        self.assertEqual(draft.read_text(encoding="utf-8"), "手动改为一楼")
