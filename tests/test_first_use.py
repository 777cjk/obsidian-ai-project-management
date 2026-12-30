"""First run and handoff. All CLI processes receive the same fictional home."""
from pathlib import Path
import unittest

import test_friend_workflow as friend


class FirstUse(unittest.TestCase):
    cli = friend.FriendWorkflowTests.cli

    def setUp(self):
        friend.FriendWorkflowTests.setUp(self)
        self.created = self.cli("init")
        self.script = self.workspace / ".tools" / "assistant.py"
        self.project = ["--project", "青苔约拍"]

    def test_windows_unicode_after_preview_and_reopen(self):
        folder = self.source / "观鸟 活动[周日]"
        folder.mkdir()
        other = folder / "旧稿.txt"
        other.write_text("不应出现的地点", encoding="utf-8")
        chosen = folder / "领队确认[最终].txt"
        original = b"\xff\xfe" + "南门集合\r\n带上水和帽子\r\n雨天待确认".encode("utf-16-le")
        chosen.write_bytes(original)
        spec = ["--project", "周日观鸟"]
        plan = self.cli("plan", *spec, "--source", chosen)
        self.assertFalse(plan["source_content_read"])
        self.assertNotIn("南门", str(plan))
        self.assertFalse((self.workspace / ".sources/raw").exists())
        built = self.cli("build", "--confirm", plan["confirm"])
        self.assertEqual(built["counts"]["imported"], 1, built)
        self.assertFalse(built["partial"])
        self.assertEqual([p.read_bytes() for p in (self.workspace / ".sources/raw").iterdir()], [original])
        ctx = self.cli("resume", *spec)
        self.assertEqual(len(ctx["hits"]), 1)
        self.assertIn("南门", str(ctx["hits"]))
        self.assertIn("带上水和帽子", str(ctx["hits"][0]["signals"]))
        self.assertNotIn("不应出现", str(ctx))
        first = b"\xff\xfe" + "周日，南门集合。\r\n".encode("utf-16-le")
        for name, content in (("初稿", first), ("新版", "周日，南门集合。记得带水。".encode())):
            path = "成果/" + name + ".md"
            (self.vault / path).write_bytes(content)
            saved = self.cli("save", *spec, "--artifact", path, "--result", name,
                             "--revision", ctx["revision"], "--evidence", "领队确认",
                             "--ref", ctx["hits"][0]["ref"], "--next", "问领队雨天是否改期")
            self.assertTrue(saved["readback"])
            ctx = self.cli("resume", *spec)
            self.assertEqual(ctx["current_artifact"]["path"], path)
            self.assertTrue(ctx["current_artifact"]["matches_record"])
            if name == "初稿":
                self.cli("feedback", *spec, "--outcome", "unused", "--note", "还要改一下",
                         "--revision", ctx["revision"], "--confirm")
                self.assertEqual(self.cli("week")["counts"]["unused"], 1)
                week = self.cli("follow-up", *spec, "--mode", "week")["weekly"]
                self.assertEqual(week["counts"]["unused"], 1)
                ctx = self.cli("resume", *spec)
        back = self.cli("follow-up")["selected"]
        self.assertEqual(back["current_artifact"]["path"], "成果/新版.md")
        self.assertEqual(back["next_action"], "问领队雨天是否改期")
        self.assertEqual((self.vault / "成果/初稿.md").read_bytes(), first)
        self.assertEqual(chosen.read_bytes(), original)

    def test_windows_text_does_not_guess_or_skip_content_checks(self):
        folder = self.source / "编码"
        folder.mkdir()
        samples = {"无标记": b"A\x00B\x00", "不完整": b"\xff\xfeA", "不支持": "例".encode("utf-32"),
                   "需跳过": "password = private-example-0123456789".encode("utf-16"),
                   "确认": b"\xfe\xff" + "已确认日期".encode("utf-16-be")}
        for name, data in samples.items():
            (folder / (name + ".txt")).write_bytes(data)
        plan = self.cli("plan", *self.project, "--source", folder)
        self.assertEqual(plan["counts"]["selected"], len(samples))
        result = self.cli("build", "--confirm", plan["confirm"])
        self.assertTrue(result["partial"])
        self.assertEqual(result["counts"]["imported"], 1, result)
        self.assertEqual([p.read_bytes() for p in (self.workspace / ".sources/raw").iterdir()], [samples["确认"]])
        self.assertIn("已确认日期", str(self.cli("resume", *self.project)["hits"]))

    def test_personal_scope_is_pinned_and_reading_requires_a_new_choice(self):
        self.assertEqual(Path(self.created["workspace"]), self.workspace)
        self.assertEqual(len(self.created["frameworks"]), 3)
        for name in self.created["frameworks"]:
            self.assertTrue((self.vault / "框架" / (name + ".md")).is_file())
        (self.home / "密码").mkdir()
        (self.home / ".config").mkdir()
        (self.home / "新电脑").mkdir()
        (self.home / "新电脑/选片.nef").touch()
        one = self.source / "确认.txt"
        one.write_text("青苔约拍改到西门。", encoding="utf-8")
        first = self.cli("folders")
        self.assertCountEqual(first["folders"], ["指定资料", "新电脑", "Desktop"])
        (self.home / "后接入").mkdir()
        self.cli("catalog", "--personal", first["confirm"], fail=True)
        updated = self.cli("folders")
        self.cli("catalog", "--personal", updated["confirm"], "--common", fail=True)
        index = self.cli("catalog", "--personal", updated["confirm"])
        self.assertEqual(index["index"], "电脑清单.md")
        self.assertEqual(index["counts"], {"图像": 1, "文档": 2})
        self.assertFalse((self.workspace / ".sources/scan-plan.json").exists())
        self.assertFalse((self.workspace / ".sources/raw").exists())
        self.cli("build", "--confirm", updated["confirm"], fail=True)
        preview = self.cli("plan", *self.project, "--source", one)
        self.assertEqual(preview["counts"]["selected"], 1)
        self.cli("build", "--confirm", updated["confirm"], fail=True)
        self.assertFalse((self.workspace / ".sources/raw").exists())
        result = self.cli("build", "--confirm", preview["confirm"])
        self.assertEqual(result["library"], 1)
        self.assertEqual(self.cli("resume", *self.project)["hits"][0]["source"], str(one))

    def test_compact_follows_revision_and_pauses_on_changes(self):
        spec = [*self.project, "--kind", "行前通知"]
        def small():
            return self.cli("resume", *spec, "--compact")
        self.assertEqual(small()["state"], "start")
        for number, gate in enumerate(("东门", "西门")):
            relative = f"成果/通知{number}.md"
            (self.vault / relative).write_text(gate, encoding="utf-8")
            full = self.cli("resume", *spec)
            args = ["--artifact", relative, "--result", gate, "--evidence", "本人更正",
                    "--next", "确认雨天方案", "--revision", full["revision"]]
            if not number:
                self.assertEqual(self.cli("save", *self.project, *args, fail=True)["code"], "revision_changed")
                args.extend(["--goal", "行前通知", "--done-when", "读者能找到集合点"])
            self.assertTrue(self.cli("save", *spec, *args)["readback"])
            current = small()
            self.assertEqual(current["state"], "ready")
            self.assertEqual(current["goal"], "行前通知")
            self.assertEqual(current["done_when"], "读者能找到集合点")
            self.assertEqual(current["current_artifact"]["path"], relative)
            self.assertEqual(current["next_action"], "确认雨天方案")
            self.assertEqual(current["result"], gate)
            self.assertNotIn("revision", current)
        (self.vault / relative).write_text("会议取消", encoding="utf-8")
        alert = small()
        self.assertEqual(alert["state"], "review")
        self.assertNotIn("next_action", alert)
        self.assertNotIn("current_artifact", alert)

    def test_unscoped_keyword_pages_pin_the_whole_list_beyond_top_ten(self):
        for i in range(15):
            (self.source / f"{i}.txt").write_text(f"雨天规则 {i}", encoding="utf-8")
        def collect():
            scope = self.cli("plan", "--source", self.source)
            self.cli("build", "--confirm", scope["confirm"])
        collect()
        ask = ["resume", *self.project, "--query", "雨天规则", "--limit", "10"]
        first = self.cli(*ask)
        self.assertEqual(first["next_doc_page"], 2)
        self.assertEqual(first["total_matches"], 15)
        self.cli(*ask, "--doc-page", "2", fail=True)
        second = ["--doc-page", "2", "--snapshot", first["snapshot"]]
        more = self.cli(*ask, *second)
        self.assertIsNone(more["next_doc_page"])
        self.assertEqual(len({h["ref"] for h in first["hits"] + more["hits"]}), 15)
        self.cli(*ask, *second, "--limit", "9", fail=True)
        (self.source / "新材料.md").write_text("雨天规则 修订", encoding="utf-8")
        collect()
        self.cli(*ask, *second, fail=True)
        self.assertEqual(self.cli(*ask)["total_matches"], 16)
