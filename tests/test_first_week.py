"""Use the portable CLI from a different process at every step. Fictional data only."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
import zipfile

import test_friend_workflow as friend


class FirstWeek(unittest.TestCase):
    cli = friend.FriendWorkflowTests.cli

    def setUp(self):
        friend.FriendWorkflowTests.setUp(self)
        self.cli("init")
        self.script = self.workspace / ".tools/assistant.py"

    def approve(self, *params):
        preview = self.cli(*params)
        self.assertFalse(preview["changed"])
        return self.cli(*params, "--confirm", preview["confirm"])

    def draft(self, project, filename, content, action, *extra, kind=None, fail=False):
        path = "成果/" + filename + ".md"
        (self.vault / path).write_text(content, encoding="utf-8")
        who = ["--project", project]
        if kind:
            who.extend(["--kind", kind])
        token = self.cli("resume", *who)["revision"] or "not-available"
        return self.cli("save", *who, "--artifact", path, "--result", content, "--next", action,
                        "--evidence", "口述", "--revision", token, *extra, fail=fail)

    def test_short_name_new_chat_and_changed_step(self):
        name = "读书分享会"
        self.draft(name, "第一版", "周五七点，地点待定", "核对场地", "--minutes", 15,
                   "--due", "2030-01-01", "--goal", "办一场分享", "--done-when", "写清地点")
        short = self.cli("resume", "--project", "读书分享")
        self.assertEqual(short["project_candidates"], [name])
        self.assertIsNone(short["revision"])
        self.assertEqual(self.draft("读书分享", "其他", "另一场", "去确认", fail=True)["code"],
                         "project_ambiguous")
        self.draft(name, "第二版", "周六七点，地点待定", "核对场地")
        item = self.cli("resume", "--compact", "--project", name)
        self.assertEqual((item["current_artifact"]["path"], item["goal"], item["done_when"],
                          item["minutes"], item["due"]),
                         ("成果/第二版.md", "办一场分享", "写清地点", 15, "2030-01-01"))
        self.assertIn("周五", (self.vault / "成果/第一版.md").read_text(encoding="utf-8"))
        self.draft(name, "第三版", "西门见", "检查人数")
        item = self.cli("resume", "--compact", "--project", name)
        self.assertNotIn("due", item)
        self.assertNotIn("minutes", item)
        self.assertEqual(len(list((self.vault / "事项").glob("*.md"))), 1)

    def test_confirmed_only_concurrent_personal_changes_and_clear(self):
        path = self.vault / "关于我.md"
        initial = path.read_bytes()
        args = ("profile", "--focus", "创作练习", "--minutes", 20, "--preference", "先说结论")
        first = self.cli(*args)
        self.assertEqual(path.read_bytes(), initial)
        path.write_bytes(initial + "暂时想订票\n".encode())
        self.cli(*args, "--confirm", first["confirm"], fail=True)
        self.assertEqual(self.cli("profile")["profile"], {})
        self.approve(*args)
        old = self.cli("resume", "--project", "写作")
        self.assertNotIn("订票", str(old))
        self.assertEqual(old["personal"]["focus"], "创作练习")
        self.approve("profile", "--focus", "读书")
        self.assertNotEqual(old["revision"], self.cli("resume", "--project", "写作")["revision"])
        current = self.approve("profile", "--clear", "focus", "--clear", "preference")
        self.assertEqual(current["profile"], {"minutes": 20})
        self.assertIn("暂时想订票", path.read_text(encoding="utf-8"))
        self.cli("profile", "--minutes", 0, fail=True)
        path.write_bytes(path.read_bytes().replace(b"<!-- assistant:personal:end -->", b""))
        broken = path.read_bytes()
        self.assertTrue(self.cli("day")["personal_warning"])
        self.assertEqual(self.cli("resume", "--project", "写作")["personal"], {})
        self.cli("profile", "--minutes", 10, fail=True)
        self.assertEqual(broken, path.read_bytes())

    def test_morning_checks_scope_and_fits_budget_after_a_hand_edit(self):
        self.approve("profile", "--focus", "上新", "--minutes", 20)
        one = self.draft("上新", "商品", "照片拍好了", "核对定价", "--minutes", 12)
        self.draft("场地", "场地", "问过了", "查收回复", "--minutes", 10, "--status", "waiting")
        self.draft("阅读", "阅读", "读完一章", "读下一章", "--minutes", 20)
        morning = self.cli("day")
        self.assertEqual(morning["selected"]["project"], "上新")
        self.assertEqual(morning["groups"]["waiting"], ["场地"])
        self.assertIsNone(self.cli("day", "--minutes", 10)["selected"])
        self.assertEqual(self.cli("profile")["profile"]["minutes"], 20)
        Path(one["artifact"]).write_text("改变了", encoding="utf-8")
        morning = self.cli("day")
        self.assertEqual(morning["groups"]["review"], ["上新"])
        self.assertEqual(morning["selected"]["project"], "阅读")
        self.assertEqual(self.cli("week")["counts"]["review"], 1)
        self.draft("安排", "安排", "未完成", "向同事确认", "--due", "2030-02-31", fail=True)

    def test_standards_cross_project_no_leak_and_individual_revoke(self):
        first = "未定事项单列"
        second = "先写集合时间"
        self.draft("露营", "露营", "北门集合", "敲定时间", "--standard", first,
                   "--confirm-standard", kind="行前通知")
        change = ("standards", "--kind", "活动通知", "--add", second)
        self.assertEqual(self.approve(*change)["rules"], [first, second])
        self.assertEqual(self.cli("standards")["kinds"], ["行前通知"])
        other = self.cli("resume", "--project", "春游", "--kind", "活动通知", "--compact")
        self.assertEqual(other["standards"].splitlines(), [first, second])
        self.assertNotIn("北门", str(other))
        self.assertEqual(self.cli("resume", "--project", "春游", "--kind", "文案")["standards"], "")
        remove = ("standards", "--kind", "行前通知", "--remove", 1)
        stale = self.cli(*remove)["confirm"]
        self.approve(*remove)
        self.cli(*remove, "--confirm", stale, fail=True)
        self.assertEqual(self.cli("standards", "--kind", "活动通知")["rules"], [second])
        self.approve(*remove)
        self.assertEqual(self.cli("resume", "--project", "春游", "--kind", "活动通知")["standards"], "")
        self.assertIn(first, next((self.vault / "工作标准").glob("*.md")).read_text(encoding="utf-8"))

    def test_week_counts_only_current_draft_with_actual_feedback(self):
        self.draft("开场", "开场", "开场白", "再演练")
        self.draft("结尾", "结尾", "结束语", "核对字数")
        self.assertEqual(self.cli("week")["counts"]["unknown"], 2)
        who = ["--project", "开场"]
        token = self.cli("resume", *who)["revision"]
        say = ["feedback", *who, "--revision", token, "--outcome", "used", "--note", "试讲时用了", "--confirm"]
        self.assertTrue(self.cli(*say)["readback"])
        self.assertEqual(self.cli(*say)["state"], "unchanged")
        self.assertEqual(self.cli("week")["counts"]["used"], 1)
        self.assertEqual(self.cli("resume", *who, "--compact")["usage"]["note"], "试讲时用了")
        self.assertIsNone(self.cli("resume", "--project", "结尾")["usage"])
        self.draft("开场", "新开场", "开场白第二版", "再演练")
        self.assertIsNone(self.cli("resume", *who)["usage"])
        self.cli(*say, fail=True)
        self.assertEqual(self.cli("week")["counts"]["used"], 0)
        self.assertEqual(self.cli("standards")["kinds"], [])
        self.assertEqual(len(list((self.vault / "复盘").rglob("*.md"))), 1)

    def test_empty_package_opens_in_new_home_does_not_copy_old_records(self):
        self.draft("不应打包", "个人稿", "不能带入新包", "检查")
        bundle = self.root / "空白.zip"
        proc = [sys.executable, "-B", "-X", "utf8", str(friend.SCRIPT.with_name("package_workspace.py")), str(bundle)]
        opts = dict(env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), PYTHONPATH=""),
                    cwd=self.root, capture_output=True, timeout=30)
        self.assertEqual(subprocess.run(proc, **opts).returncode, 0)
        before = bundle.read_bytes()
        self.assertNotEqual(subprocess.run(proc, **opts).returncode, 0)
        self.assertEqual(bundle.read_bytes(), before)
        with zipfile.ZipFile(bundle) as archive:
            self.assertIsNone(archive.testzip())
            archive.extractall(self.root)
        self.workspace = self.root / "我的助理"
        self.script = self.workspace / ".tools/assistant.py"
        self.assertEqual(self.cli("day")["registered"], 0)
        self.assertEqual(self.cli("week")["total"], 0)
        version = (self.workspace / ".tools/VERSION").read_text(encoding="utf-8").strip()
        self.assertFalse(list(self.workspace.rglob("*.html")))
        self.assertIn(version, (self.workspace / ".tools/FIRST_RUN.md").read_text(encoding="utf-8"))
        self.assertEqual(self.cli("follow-up")["mode"], "start")

    def test_manual_holds_or_unconfirmed_rules_do_not_enter_new_tasks(self):
        result = self.draft("灯光", "练习", "准备好台灯", "试拍一张", "--standard", "先画草图",
                            "--confirm-standard", kind="拍摄")
        path = Path(result["project"])
        raw = path.read_text(encoding="utf-8")
        for manual in (raw.replace("试拍一张", "先暂停"), raw.replace("<!-- entry ", "暂停\n<!-- entry ")):
            path.write_text(manual, encoding="utf-8")
            self.assertEqual(self.cli("resume", "--project", "灯光", "--compact")["state"], "review")
            self.assertIsNone(self.cli("day")["selected"])
        path.write_text(raw, encoding="utf-8")
        self.approve("standards", "--kind", "拍摄", "--remove", 1)
        self.assertNotIn("先画草图", self.cli("resume", "--project", "灯光")["handoff"])
        self.approve("standards", "--kind", "拍摄", "--add", "先查电池")
        self.draft("灯光", "练习二", "新草图", "复查", "--standard", "整组覆盖",
                   "--confirm-standard", kind="拍摄", fail=True)
        rule = next((self.vault / "工作标准").glob("*.md"))
        changed = rule.read_text(encoding="utf-8").replace("先查电池", "手动写入未确认")
        rule.write_text(changed, encoding="utf-8")
        other = self.cli("resume", "--project", "明暗练习", "--kind", "拍摄")
        self.assertFalse(other["standards"])
        self.assertTrue(other["requires_review"])
        self.cli("standards", "--kind", "拍摄", "--add", "追加", fail=True)
        self.assertEqual(rule.read_text(encoding="utf-8"), changed)
