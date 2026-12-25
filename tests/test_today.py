"""Exercise an isolated copy across processes. Only synthetic local works, no network."""
import json
import unittest
from datetime import date, timedelta

import test_creative_recall as creative
import test_friend_workflow as friend


class TodayTests(unittest.TestCase):
    cli = friend.FriendWorkflowTests.cli
    build = friend.FriendWorkflowTests.build
    setUp = creative.CreativeTests.setUp
    write = creative.CreativeTests.write
    project = creative.CreativeTests.project

    def current(self):
        return self.cli("resume", *self.project)["today"]

    def reply(self, id_, decision, *args, **kwargs):
        return self.cli("respond", *self.project, "--suggestion", id_, "--decision", decision, *args, **kwargs)

    def enrich(self, item, fail=False, **updates):
        source = dict(url="https://example.org/fiction", title="虚构练习",
                      captured_at="2025-01-01T10:30:00Z", excerpt="先听一会儿雨。")
        payload = dict(quote="黄伞放在门口", action="写下要问的第一句话。", stop="对方不想答就停止。",
                       gap="缺少第二次观察。", references=[source])
        payload.update(updates)
        return self.reply(item["suggestion"], "enrich", stdin=json.dumps(payload), fail=fail)

    def save(self, ref, step):
        (self.vault / "成果" / "练习.md").write_text(step, encoding="utf-8")
        self.cli("save", *self.project, "--ref", ref, "--artifact", "成果/练习.md",
                 "--result", "写好第一稿", "--evidence", "导出", "--next", step,
                 "--revision", self.cli("resume", *self.project)["revision"])

    def test_enrichment_is_separate_stale_replies_are_rejected_and_source_is_unchanged(self):
        file = self.write(creative.published())
        before = file.read_bytes()
        self.build(*self.project)
        first = self.current()["item"]
        self.assertEqual(first["latest_snapshot"]["values"]["views"], 49)
        self.assertTrue(self.enrich(first)["readback"])
        second = self.current()["item"]
        self.assertEqual((second["quote"], second["offset"]), ("黄伞放在门口", 2))
        self.assertEqual(second["references"][0]["title"], "虚构练习")
        self.assertNotIn("先听", second["quote"])
        self.reply(first["suggestion"], "done", fail=True)
        self.save(second["ref"], "听一遍录音")
        third = self.current()["item"]
        self.assertEqual(third["references"], [])
        self.assertEqual(third["handoff_step"], "听一遍录音")
        self.reply(second["suggestion"], "later", "--until", "2099-01-01", fail=True)
        self.assertEqual(before, file.read_bytes())

    def test_pause_until_local_day_then_close_and_restore(self):
        self.write(creative.published())
        self.build(*self.project)
        token = self.current()["item"]["suggestion"]
        self.reply(token, "later", fail=True)
        self.reply(token, "later", "--until", "2099W011", fail=True)
        self.reply(token, "later", "--until", date.today(), fail=True)
        self.reply(token, "later", "--until", date.today() + timedelta(days=1))
        hidden = self.current()
        self.assertEqual(hidden["status"], "none_due")
        self.assertIsNone(hidden["item"])
        self.assertTrue(self.reply(hidden["hidden"][0]["restore"], "restore")["readback"])
        self.reply(token, "dismiss", fail=True)
        self.reply(self.current()["item"]["suggestion"], "done")
        self.assertEqual(self.current()["status"], "none_due")

    def test_review_and_handoff_outrank_counts_and_other_projects_are_isolated(self):
        self.write(creative.published())
        self.write(creative.review(creative.piece(uid="edit", title="雨声"), "revise"), "修订")
        self.write(creative.review(creative.piece(uid="out", title="禁止引用"), "exclude"), "排除")
        self.write(creative.review(creative.piece(uid="kept"), "keep"), "保留")
        self.build(*self.project)
        self.assertEqual(self.current()["item"]["title"], "雨声")
        self.assertEqual(self.cli("resume", "--project", "无关事项")["today"]["status"], "none_due")
        cited = self.cli("recall", *self.project, "--query", "门前的雨")["hits"][0]
        self.save(cited["ref"], "问问还记得伞放在哪儿吗")
        item = self.current()["item"]
        self.assertEqual(item["title"], "门前的雨")
        self.assertIn("伞放在哪儿", item["handoff_step"])
        self.reply(item["suggestion"], "dismiss")
        self.assertEqual(self.current()["status"], "none_due")

    def test_no_proposals_when_there_is_only_a_draft_or_excluded_work(self):
        self.write(creative.piece())
        self.write(creative.review(creative.piece(uid="out", title="禁止引用"), "exclude"), "排除")
        self.build(*self.project)
        today = self.current()
        self.assertEqual(today["status"], "none_due")
        self.assertNotIn("禁止引用", str(today))

    def test_no_advice_on_stale_artifact_or_changed_source(self):
        file = self.write(creative.published())
        self.build(*self.project)
        self.save(self.current()["item"]["ref"], "读回旧作")
        token = self.current()["item"]["suggestion"]
        note = self.vault / "成果" / "练习.md"
        note.write_text("已经改过", encoding="utf-8")
        self.assertEqual(self.current()["status"], "review")
        note.write_text("读回旧作", encoding="utf-8")
        file.write_text("换了新稿", encoding="utf-8")
        self.assertIsNone(self.current()["item"])
        self.reply(token, "done", fail=True)

    def test_wrong_quote_or_unusable_external_reference_writes_nothing(self):
        self.write(creative.published())
        self.build(*self.project)
        first = self.current()["item"]
        self.enrich(first, fail=True, quote="书里从未出现的句子")
        self.enrich(first, fail=True, references=[dict(url="https://example.org/?id=3", title="测试",
                    captured_at="2025-01-01T10:30:00Z", excerpt="虚构")])
        self.assertEqual(self.current()["item"], first)
        self.assertFalse((self.workspace / ".sources/today").exists())

    def test_conflicting_tasks_pause_the_suggestion(self):
        self.write(creative.published())
        (self.source / "安排.md").write_text("- [ ] 收伞\n" + "- [ ] 晒鞋\n" * 7 + "- [x] 收伞\n", encoding="utf-8")
        self.build(*self.project)
        info = self.cli("resume", *self.project)
        self.assertTrue(info["task_conflicts"])
        self.assertEqual(info["today"]["status"], "review")
        self.assertIsNone(info["today"]["item"])

    def test_finished_or_ambiguous_handoffs_are_not_assigned_to_a_work(self):
        self.write(creative.published())
        self.write(creative.piece(uid="door", title="屋檐"), "门边")
        self.build(*self.project)
        refs = [hit["ref"] for hit in self.cli("resume", *self.project)["hits"]]
        (self.vault / "成果" / "练习.md").write_text("记录", encoding="utf-8")
        for step, status in [("复查两次拍摄", "review"), ("补写《屋檐》的动作", "suggested"),
                             ("已结束，无待办", "none_due")]:
            self.cli("save", *self.project, "--artifact", "成果/练习.md", "--result", "记录",
                     "--ref", refs[0], "--ref", refs[1], "--evidence", "导出", "--next", step,
                     "--revision", self.cli("resume", *self.project)["revision"])
            today = self.current()
            self.assertEqual(today["status"], status)
            if today["item"]:
                self.assertEqual(today["item"]["title"], "屋檐")

    def test_future_observation_does_not_drive_a_suggestion(self):
        work = creative.published()
        work["metrics"][0]["captured_at"] = "2099-06-01T00:00:00Z"
        self.write(work)
        self.build(*self.project)
        self.assertEqual(self.current()["status"], "review")

    def test_due_day_includes_today_and_does_not_change_the_work(self):
        self.write(creative.published())
        self.build(*self.project)
        item = self.current()["item"]
        self.reply(item["suggestion"], "later", "--until", date.today() + timedelta(days=1))
        path, = (self.workspace / ".sources/today").glob("*.json")
        state = json.loads(path.read_text(encoding="utf-8"))
        next(iter(state.values()))["until"] = date.today().isoformat()
        path.write_text(json.dumps(state), encoding="utf-8")
        self.assertEqual(self.current()["item"]["ref"], item["ref"])

    def test_metric_refresh_does_not_cancel_snooze_or_reuse_an_old_suggestion(self):
        row = creative.published()
        self.write(row)
        self.build(*self.project)
        original = self.current()["item"]
        self.reply(original["suggestion"], "later", "--until", date.today() + timedelta(days=1))
        row["metrics"][0]["values"]["views"] = 88
        self.write(row)
        self.build(*self.project)
        updated = self.current()
        self.assertEqual(updated["status"], "none_due")
        self.assertNotEqual(updated["hidden"][0]["ref"], original["ref"])
        self.reply(updated["hidden"][0]["restore"], "restore")
        self.assertEqual(self.current()["item"]["latest_snapshot"]["values"]["views"], 88)
        self.reply(original["suggestion"], "done", fail=True)
