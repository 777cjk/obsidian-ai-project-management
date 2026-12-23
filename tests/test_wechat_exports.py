"""Exercise the embedded tool on fictional exports only."""
import json
import os
import unittest
import zipfile

import test_friend_workflow as friend


class WechatTests(unittest.TestCase):
    cli = friend.FriendWorkflowTests.cli
    project = ("--project", "河边试拍")

    def setUp(self):
        friend.FriendWorkflowTests.setUp(self)
        self.cli("init")
        self.script = self.workspace / ".tools" / "assistant.py"
        self.txt = self.source / "约定.txt"
        self.text = "·小雨\n2026年6月1日 09:01\n先前的约定\n·阿光\n2026年6月1日 09:03\n试拍在东门\n记得伞\n"
        self.txt.write_bytes(self.text.encode())
        self.note = self.source / "更正.md"
        self.md = ("---\nsource: WeChat\nmessages: 2\n---\n## 聊天记录\n\n"
                   "**小雨** · 2026-06-02 10:00\n试拍改到西门\n\n**阿光** · 2026-06-02 10:02\n看天气\n")
        self.note.write_bytes(self.md.encode())

    def link(self, *args):
        preview = self.cli("wechat", *self.project, *args)
        self.assertTrue(preview["preview"])
        return self.cli("wechat", *self.project, *args, "--confirm", preview["confirm"])

    def read(self, *args, **kwargs):
        return self.cli("resume", *self.project, *args, **kwargs)

    def test_archive_and_note_reopen_without_importing_messages(self):
        archive = self.source / "合并.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("目录/聊天记录.txt", self.text)
            z.writestr("videos/clip.mp4", b"unused")
        selection = ("--source", archive, "--source", self.note)
        preview = self.cli("wechat", *self.project, *selection)
        self.assertEqual(preview["messages"], 4)
        self.assertNotIn("西门", str(preview))
        self.assertIsNone(self.read()["wechat"])
        self.link(*selection)
        self.assertEqual(self.read()["wechat"]["hits"], [])
        result = self.read("--query", " 试拍 ")
        self.assertEqual(result["total_matches"], 0)
        first, last = result["wechat"]["hits"]
        self.assertEqual(first["message"]["at"], "2026-06-02 10:00")
        self.assertEqual(first["message"]["sender"], "小雨")
        self.assertEqual(first["after"]["text"], "看天气")
        self.assertIsNone(first["before"])
        self.assertEqual(last["message"]["text"], "试拍在东门\n记得伞")
        self.assertEqual(last["before"]["number"], 1)
        self.assertIsNone(last["after"])
        self.assertNotEqual(first["batch"], last["batch"])
        self.cli("brief", *self.project, "--query", "试拍")
        for path in self.workspace.rglob("*"):
            if path.is_file():
                self.assertNotIn("试拍改到西门".encode(), path.read_bytes())
                self.assertNotEqual(path.name, "clip.mp4")

    def test_scope_and_alias_cannot_override_wechat_only_project(self):
        self.cli("wechat", "--project", "", "--source", self.txt, fail=True)
        self.link("--source", self.txt)
        self.cli("bind", "--project", "另一个项目", "--alias", "河边试拍", "--confirm", fail=True)
        self.assertIsNone(self.cli("resume", "--project", "另一个项目", "--query", "东门")["wechat"])
        self.assertEqual(self.read("--query", "东门")["wechat"]["total_matches"], 1)

    def test_modified_after_preview_and_after_link(self):
        args = ("--source", self.txt)
        old = self.cli("wechat", *self.project, *args)
        self.txt.write_bytes(self.text.replace("东门", "南门").encode())
        self.cli("wechat", *self.project, *args, "--confirm", old["confirm"], fail=True)
        self.link(*args)
        self.txt.write_bytes(self.text.encode())
        result = self.read("--query", "南门")
        self.assertTrue(result["requires_review"])
        self.assertTrue(result["wechat"]["unavailable"])
        self.assertEqual(result["wechat"]["hits"], [])
        self.assertEqual(self.read()["today"]["status"], "review")
        self.link(*args)
        self.assertEqual(self.read("--query", "东门")["wechat"]["total_matches"], 1)

    def test_scope_change_invalidates_handoff_and_unavailable_cannot_save(self):
        (self.vault / "成果/观察.md").write_bytes("观察".encode())
        save = ("save", *self.project, "--artifact", "成果/观察.md", "--result", "完成",
                "--evidence", "现场观察", "--next", "再看")
        old = self.read()["revision"]
        batch = self.link("--source", self.txt)["batches"][0]["batch"]
        self.cli(*save, fail=True)
        self.cli(*save, "--revision", old, fail=True)
        self.cli(*save, "--revision", self.read()["revision"])
        self.assertFalse(self.read()["requires_review"])
        self.link("--source", self.note)
        self.assertTrue(self.read()["requires_review"])
        self.txt.unlink()
        self.cli(*save, "--revision", self.read()["revision"], fail=True)
        self.link("--remove", batch)
        self.assertEqual(self.read()["wechat"]["messages"], 2)
        self.assertEqual(self.note.read_bytes(), self.md.encode())

    def test_duplicate_batches_and_invalid_files_rejected(self):
        self.link("--source", self.txt)
        bad = self.source / "副本.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("聊天记录.txt", self.text.replace("\n", "\r\n"))
        self.cli("wechat", *self.project, "--source", bad, fail=True)
        with zipfile.ZipFile(bad, "a") as z:
            z.writestr("二/聊天记录.txt", self.text)
        self.cli("wechat", *self.project, "--source", bad, fail=True)
        bad.write_bytes(b"invalid")
        self.cli("wechat", *self.project, "--source", bad, fail=True)
        self.note.write_bytes(self.md.replace("messages: 2", "messages: 3").encode())
        self.cli("wechat", *self.project, "--source", self.note, fail=True)

    @unittest.skipIf(os.name == "nt", "Windows symlinks require special privileges")
    def test_rejects_link_and_workspace_overlap(self):
        linked = self.source / "链接.txt"
        linked.symlink_to(self.txt)
        copy = self.vault / "自己.txt"
        copy.write_bytes(self.txt.read_bytes())
        for path in [linked, copy]:
            self.cli("wechat", *self.project, "--source", path, fail=True)

    def test_paging_and_withheld_context(self):
        self.txt.write_bytes(("".join(f"·小雨\n2026年6月2日 10:0{i}\n试拍{i}\n" for i in range(6))
                              + "·甲\n2026年6月2日 10:07\npassword=fake-hidden\n"
                              + "·乙\n2026年6月2日 10:08\n" + "问" * 550 + "试拍\n").encode())
        self.link("--source", self.txt)
        first = self.read("--query", "试拍")
        self.assertTrue(first["truncated"])
        self.assertEqual(first["wechat"]["next_page"], 2)
        self.assertTrue(first["wechat"]["hits"][0]["message"]["clipped"])
        self.assertTrue(first["wechat"]["hits"][0]["before"]["withheld"])
        self.assertNotIn("fake-hidden", json.dumps(first))
        second = self.read("--query", "试拍", "--match-page", 2)
        self.assertEqual(len(second["wechat"]["hits"]), 2)
        self.assertIsNone(second["wechat"]["next_page"])
