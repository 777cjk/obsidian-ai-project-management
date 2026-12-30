"""First prompts and handoff in the installed workspace, using only fictional information."""
import unittest

import test_first_week as week


class FirstTask(unittest.TestCase):
    setUp = week.FirstWeek.setUp
    cli = week.FirstWeek.cli
    approve = week.FirstWeek.approve
    draft = week.FirstWeek.draft

    def test_one_prompt_at_a_time_without_writes(self):
        def snapshot():
            return {p.relative_to(self.home): p.read_bytes() if p.is_file() else None
                    for p in self.home.rglob("*")}

        initial = snapshot()
        cases = [
            ([], "role"), (["--stuck"], "example"), (["--known", "role"], "need"),
            (["--known", "need"], "output"), (["--materials", "files"], "purpose"),
            (["--known", "output"], "materials"),
            (["--known", "output", "--materials", "files"], "select"),
            (["--known", "output", "--materials", "selected"], "preview"),
            (["--known", "ready", "--materials", "files"], "draft"),
        ]
        for source in ("oral", "private", "provided"):
            cases.append((["--known", "output", "--materials", source], "fact"))
        for args, mode in cases:
            with self.subTest(mode=mode, args=args):
                hint = self.cli("guide", *args)
                self.assertEqual(hint["mode"], mode)
                self.assertTrue((self.workspace / hint["guide"]).is_file())
                if mode in ("preview", "fact", "draft"):
                    self.assertIsNone(hint["question"])
                else:
                    self.assertEqual(hint["question"].count("？"), 1)
                self.assertNotIn("未授权", str(hint))
                self.assertEqual(initial, snapshot())

    def test_only_confirmed_role_changes_opening_and_can_be_cleared(self):
        job = "偶尔帮邻居安排活动"
        args = ("profile", "--role", job)
        before = self.cli("guide")
        self.cli(*args)
        self.assertEqual(before, self.cli("guide"))
        self.approve(*args)
        self.assertEqual(self.cli("profile")["profile"]["role"], job)
        cue = self.cli("guide")
        self.assertEqual(cue["mode"], "need")
        self.assertNotIn(job, str(cue))
        self.assertEqual(self.cli("guide", "--known", "ready")["mode"], "draft")
        self.approve("profile", "--clear", "role")
        self.assertEqual(before, self.cli("guide"))

    def test_return_or_new_task_after_a_saved_result(self):
        self.approve("profile", "--role", "活动志愿者")
        self.draft("社区活动", "报名通知", "周日集合", "确认集合地点")
        self.assertEqual(self.cli("guide")["mode"], "return")
        self.assertEqual(self.cli("guide", "--known", "need")["mode"], "output")
        self.assertEqual(self.cli("guide", "--materials", "provided")["mode"], "purpose")
        task = self.cli("resume", "--project", "社区活动", "--compact")
        self.assertEqual(task["current_artifact"]["path"], "成果/报名通知.md")
        self.assertEqual(task["next_action"], "确认集合地点")
