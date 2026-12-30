"""Black-box tests of the portable assistant using only fictional local files."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "assistant.py"


class FriendWorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path.home() if os.name == "nt" else None)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.home = self.root / "空白用户"
        self.workspace = self.home / "我的 助理"
        self.vault = self.workspace / "我的知识库"
        self.source = self.home / "指定资料"
        self.source.mkdir(parents=True)
        self.desktop = self.home / "Desktop"
        self.desktop.mkdir()
        (self.desktop / "未授权.md").write_text("默认目录中的青苔", encoding="utf-8")
        self.script = SCRIPT

    def cli(self, *args, fail=False, stdin=None):
        # Both POSIX and Windows home resolution must point at our fixture.
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(self.script),
                "--workspace",
                str(self.workspace),
                *map(str, args),
            ],
            cwd=self.root,
            input=stdin,
            env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), PYTHONPATH=""),
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(result.returncode, 2 if fail else 0, result.stdout + result.stderr)
        reply = json.loads(result.stdout)
        if fail:
            self.assertTrue(reply["error"])
        return reply

    def build(self, *extra):
        plan = self.cli("plan", "--source", self.source, *extra)
        return self.cli("build", "--confirm", plan["confirm"])

    def test_workspace_stands_alone_and_reopening_preserves_personal_notes(self):
        first = self.cli("init")
        self.assertEqual(Path(first["vault"]), self.vault)
        start = Path(first["start"])
        self.assertIn(first["readback"], start.read_text(encoding="utf-8"))
        start.write_text("# 自己改的首页", encoding="utf-8")
        self.cli("init")
        self.assertEqual(start.read_text(encoding="utf-8"), "# 自己改的首页")
        self.script = self.workspace / ".tools" / "assistant.py"
        self.assertTrue((self.script.parent / "FIRST_RUN.md").is_file())
        (self.source / "日程.txt").write_text("青苔拍摄", encoding="utf-8")
        self.build()
        self.assertEqual(self.cli("resume", "--project", "青苔")["total_matches"], 1)
        self.assertEqual(start.read_text(encoding="utf-8"), "# 自己改的首页")

    def test_existing_unmarked_workspace_is_left_intact(self):
        self.workspace.mkdir()
        original = self.workspace / "旧笔记.md"
        original.write_text("保留", encoding="utf-8")
        self.cli("init", fail=True)
        self.assertEqual(list(self.workspace.iterdir()), [original])
        self.assertEqual(original.read_text(encoding="utf-8"), "保留")

    def test_consent_is_bound_to_preview_and_no_common_folders_are_added(self):
        self.cli("init")
        self.cli("plan", fail=True)
        for path in (self.home, self.vault, self.root / "缺失"):
            self.cli("plan", "--source", path, fail=True)
        one = self.source / "方案.md"
        one.write_text("青苔旧计划", encoding="utf-8")
        before = self.cli("plan", "--source", self.source)
        self.assertEqual([Path(r["path"]) for r in before["roots"]], [self.source])
        self.assertEqual(before["counts"]["selected"], 1)
        self.assertFalse(before["scope_confirmed"])
        self.assertFalse((self.workspace / ".sources" / "manifest.json").exists())
        one.write_text("青苔的最新计划", encoding="utf-8")
        after = self.cli("plan", "--source", self.source)
        self.cli("build", "--confirm", before["confirm"], fail=True)
        self.assertFalse((self.workspace / ".sources" / "manifest.json").exists())
        self.cli("build", "--confirm", after["confirm"])
        hit = self.cli("resume", "--project", "青苔")
        self.assertEqual([Path(h["source"]) for h in hit["hits"]], [one])
        self.assertNotIn("默认目录", str(hit))

    def test_changed_source_between_preview_and_build_is_not_imported(self):
        self.cli("init")
        path = self.source / "记录.md"
        path.write_text("初稿", encoding="utf-8")
        plan = self.cli("plan", "--source", self.source)
        path.write_text("青苔替换稿", encoding="utf-8")
        reply = self.cli("build", "--confirm", plan["confirm"])
        self.assertTrue(reply["partial"])
        self.assertEqual(reply["library"], 0)
        self.assertFalse(self.cli("resume", "--project", "青苔")["hits"])

    def test_unsupported_sensitive_and_other_private_workspaces_are_skipped(self):
        self.cli("init")
        for name, value in [
            ("图纸.pdf", "模拟图纸"),
            ("credentials.txt", "不允许收录"),
            ("记录.txt", "password=fictional-test-only"),
            ("正常.md", "青苔计划"),
        ]:
            (self.source / name).write_text(value, encoding="utf-8")
        other = self.source / "另一个工作区"
        other.mkdir()
        (other / ".assistant-home").touch()
        (other / "青苔.md").write_text("不允许收录", encoding="utf-8")
        self.cli("plan", "--source", other / "青苔.md", fail=True)
        reply = self.build()
        self.assertEqual(reply["library"], 1)
        self.assertEqual(reply["counts"]["errors"], 1)
        self.assertTrue(reply["partial"])
        for reason in (
            "metadata_only_or_unsupported_format",
            "credential_or_secret_pattern",
            "assistant_workspace",
        ):
            self.assertIn(reason, reply["skipped"])
        for path in self.workspace.rglob("*"):
            if path.is_file() and ".tools" not in path.parts:
                self.assertNotIn(b"fictional-test-only", path.read_bytes(), path)
                self.assertNotIn("不允许收录".encode(), path.read_bytes(), path)

    def test_links_cannot_import_or_save_outside_files(self):
        self.cli("init")
        link = self.source / "链接.md"
        try:
            link.symlink_to(self.desktop / "未授权.md")
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"Cannot create a symlink on this host: {exc}")
        self.cli("plan", "--source", link, fail=True)
        self.assertEqual(self.build()["library"], 0)
        (self.vault / "成果" / "外链.md").symlink_to(self.desktop / "未授权.md")
        self.cli(
            "save",
            "--project",
            "青苔",
            "--artifact",
            "成果/外链.md",
            "--result",
            "草稿",
            "--evidence",
            "口述",
            "--next",
            "确认",
            fail=True,
        )
        self.assertFalse(list((self.vault / "事项").iterdir()))

    def test_cross_folder_search_retains_both_origins_and_deduplicates_excerpts(self):
        self.cli("init")
        more = self.home / "另一个来源"
        more.mkdir()
        files = [self.source / "项目 (旧).md", more / "副本.md"]
        for path in files:
            path.write_text("青苔计划东门集合", encoding="utf-8")
        (more / "会议.md").write_text("会议\n青苔决定改为南门", encoding="utf-8")
        built = self.build("--source", more, "--source", files[0])
        self.assertEqual(built["library"], 3)
        page = (self.vault / built["map"]).read_text(encoding="utf-8")
        self.assertEqual(page.count("青苔计划东门集合"), 1)
        self.assertIn("青苔决定改为南门", page)
        self.assertIn("%28", page)
        hits = self.cli("resume", "--project", "拍摄", "--query", "青苔")["hits"]
        self.assertEqual(len(hits), 2)
        ids = {sid for h in hits for sid in (h["id"], *h["other_sources"])}
        self.assertEqual(len(ids), 3)
        for sid in ids:
            self.assertIn(sid, page)
        self.assertEqual(len({h["version"] for h in hits}), 2)
        self.assertIn([2, "青苔决定改为南门"], next(h["lines"] for h in hits if h["lines"][0][0] == 2))
        self.assertEqual(self.build("--source", more)["counts"]["imported"], 0)
        self.assertEqual(self.build("--source", more, "--full")["counts"]["imported"], 3)

    def test_refresh_avoids_stale_evidence_and_preserves_hand_edited_map(self):
        self.cli("init")
        file = self.source / "青苔.md"
        file.write_text("青苔旧计划", encoding="utf-8")
        page = self.vault / self.build()["map"]
        page.write_text("自己的索引", encoding="utf-8")
        self.cli("init")
        file.write_text("青苔改为南门集合", encoding="utf-8")
        stale = self.cli("resume", "--project", "青苔")
        self.assertFalse(stale["hits"])
        self.assertTrue(stale["stale"])
        reply = self.build()
        self.assertEqual(reply["library"], 1)
        self.assertEqual(page.read_text(encoding="utf-8"), "自己的索引")
        refreshed = (self.vault / reply["map"]).read_text(encoding="utf-8")
        self.assertIn("青苔改为南门集合", refreshed)
        self.assertNotIn("青苔旧计划", refreshed)
        current = self.cli("resume", "--project", "青苔")["hits"][0]
        self.assertIn("南门", str(current["lines"]))
        file.unlink()
        missing = self.cli("resume", "--project", "青苔")
        self.assertFalse(missing["hits"])
        self.assertTrue(missing["stale"])
        (self.vault / "成果" / "通知.md").write_text("草稿", encoding="utf-8")
        self.cli(
            "save",
            "--project",
            "青苔",
            "--artifact",
            "成果/通知.md",
            "--result",
            "草稿",
            "--evidence",
            "原文",
            "--next",
            "确认",
            "--ref",
            current["id"],
            "--revision",
            missing["revision"],
            fail=True,
        )

    def test_only_latest_handoff_and_explicitly_confirmed_standard_are_reused(self):
        self.cli("init")
        save = ["save", "--project", "青苔", "--evidence", "本人口述", "--kind", "通知"]
        def reviewed():
            read = self.cli("resume", "--project", "青苔", "--kind", "通知")
            return ["--revision", read["revision"]]
        first = [*save, "--artifact", "成果/初稿.md", "--result", "东门集合", "--next", "通知摄影师"]
        self.cli(*first, fail=True)
        self.cli(*save, "--artifact", "../AGENTS.md", "--result", "初稿", "--next", "确认", fail=True)
        (self.vault / "成果" / "初稿.md").write_text("东门集合", encoding="utf-8")
        self.cli(*first, "--standard", "先写地点", fail=True)
        self.assertFalse(list((self.vault / "工作标准").iterdir()))
        self.cli(*first, "--standard", "先写地点", "--confirm-standard", *reviewed())
        (self.vault / "成果" / "修订.md").write_text("南门集合，摄影师已收到", encoding="utf-8")
        updated = [
            *save,
            "--artifact",
            "成果/修订.md",
            "--result",
            "南门集合，摄影师已收到",
            "--next",
            "确认雨天方案",
            "--standard",
            "未定事项单列",
            "--confirm-standard",
        ]
        reply = self.cli(*updated, *reviewed())
        self.assertTrue(reply["readback"])
        card = Path(reply["project"])
        historical = card.read_bytes()
        self.assertIn("东门集合".encode(), historical)
        self.cli(*updated, *reviewed())
        self.assertEqual(card.read_bytes(), historical)
        current = self.cli("resume", "--project", "青苔", "--kind", "通知")
        self.assertIn("南门集合", current["handoff"])
        self.assertIn("确认雨天方案", current["handoff"])
        self.assertNotIn("东门集合", current["handoff"])
        self.assertNotIn("通知摄影师", current["handoff"])
        other = self.cli("resume", "--project", "小溪", "--kind", "通知")
        self.assertFalse(other["handoff"])
        self.assertIn("未定事项单列", other["standards"])
        self.assertNotIn("先写地点", other["standards"])
        self.assertNotIn("南门", other["standards"])
        self.assertFalse(self.cli("resume", "--project", "小溪", "--kind", "周报")["standards"])

    def test_compare_tasks_preserves_manual_theme_and_exposes_conflicts(self):
        self.cli("init")
        for name, flag in [("旧计划", " "), ("变更", "x")]:
            (self.source / (name + ".md")).write_text(
                "青苔\n- [" + flag + "] 通知摄影师。", encoding="utf-8"
            )
        self.build()
        self.assertEqual(len(self.cli("resume", "--project", "青苔")["task_conflicts"]), 1)
        result = self.cli("brief", "--project", "青苔")
        self.assertTrue(result["readback"])
        page = self.vault / result["page"]
        self.assertIn("完成状态有出入", page.read_text(encoding="utf-8"))
        self.assertEqual(page.read_text(encoding="utf-8").count("通知摄影师。"), 1)
        page.write_text("手改", encoding="utf-8")
        new = self.cli("brief", "--project", "青苔")
        self.assertIn("待合并", new["page"])
        self.assertEqual(page.read_text(encoding="utf-8"), "手改")

    def test_drift_of_sources_or_artifact_requires_review_and_properties_survive(self):
        self.cli("init")
        source = self.source / "安排.md"
        source.write_text("青苔计划", encoding="utf-8")
        self.build()
        read = ["resume", "--project", "青苔"]
        ref = self.cli(*read)["hits"][0]["ref"]
        artifact = self.vault / "成果" / "提醒 (新).md"
        artifact.write_text("本周拍摄", encoding="utf-8")
        save = [
            "save",
            "--project",
            "青苔",
            "--ref",
            ref,
            "--artifact",
            "成果/提醒 (新).md",
            "--result",
            "已整理",
            "--evidence",
            "计划",
            "--next",
        ]
        card = Path(self.cli(*save, "通知", "--revision", self.cli(*read)["revision"])["project"])
        props = "---\ntags: [shooting]\n---\n"
        card.write_text(props + card.read_text(encoding="utf-8"), encoding="utf-8")
        self.cli(*save, "等确认", "--revision", self.cli(*read)["revision"])
        self.assertTrue(card.read_text(encoding="utf-8").startswith(props))
        self.assertIn("等确认", self.cli(*read)["handoff"])
        artifact.write_text("本人手工调整", encoding="utf-8")
        self.assertFalse(self.cli(*read)["handoff"])
        self.assertIn("修改", str(self.cli(*read)["requires_review"]))
        artifact.unlink()
        self.assertTrue(self.cli(*read)["requires_review"])
        artifact.write_text("本周拍摄", encoding="utf-8")
        source.write_text("青苔下周拍摄", encoding="utf-8")
        self.build()
        self.assertIn("改版", str(self.cli(*read)["requires_review"]))
        self.cli(*save, "旧来源不能替换", "--revision", self.cli(*read)["revision"], fail=True)

    def test_lost_receipt_and_failed_plan_do_not_revive_old_consent(self):
        self.cli("init")
        (self.source / "资料.md").write_text("内容", encoding="utf-8")
        plan = self.cli("plan", "--source", self.source)
        self.cli("plan", "--source", self.home / "不存在", fail=True)
        self.cli("build", "--confirm", plan["confirm"], fail=True)
        page = self.vault / "资料地图.md"
        page.write_text("手工维护内容", encoding="utf-8")
        (self.workspace / ".sources" / "资料地图.md.sha256").unlink()
        self.cli("init")
        self.assertIn("待合并", self.build()["map"])
        self.assertEqual(page.read_text(encoding="utf-8"), "手工维护内容")


class HandoffTests(unittest.TestCase):
    """Check decisions on disk independently of the CLI success flags."""

    cli = FriendWorkflowTests.cli

    def setUp(self):
        FriendWorkflowTests.setUp(self)
        self.cli("init")
        self.script = self.workspace / ".tools" / "assistant.py"
        self.a = self.vault / "成果" / "通知 (甲).md"
        self.b = self.vault / "成果" / "乙.md"
        self.a.write_text("东门", encoding="utf-8")
        self.b.write_text("桥边", encoding="utf-8")

    def read(self, project="甲"):
        return self.cli("resume", "--project", project)

    def save(self, project, path, text, revision, *, fail=False):
        args = ["save", "--project", project, "--artifact", path.relative_to(self.vault),
                "--result", text, "--next", "等回复", "--evidence", "虚构约定"]
        if revision is not None:
            args.extend(["--revision", revision])
        return self.cli(*args, fail=fail)

    def test_shared_name_asks_before_opening_or_creating_a_third_card(self):
        short = "小满约拍"
        early = self.read(short)["revision"]
        first, second = short + "·春日场", short + "·夏夜场"
        for full, path in [(first, self.a), (second, self.b)]:
            self.save(full, path, path.read_text(encoding="utf-8"), self.read(full)["revision"])
        extra = self.a.with_name("待核对.md")
        extra.write_bytes("不应误建第三场".encode())
        folder = self.vault / "事项"
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        with self.subTest("shared name"):
            result = self.read(short)
            self.assertEqual(set(result.get("project_candidates", [])), {first, second})
            self.assertTrue(result["requires_review"])
            for k in ("history", "revision", "handoff", "current_artifact", "hits", "draft"):
                self.assertFalse(result[k], k)
            for value in ("东门", "桥边"):
                self.assertNotIn(value, str(result))
        with self.subTest("early token"):
            refused = self.save(short, extra, "误建", early, fail=True)
            self.assertEqual(refused["code"], "project_ambiguous")
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)
        for full, path in [(first, self.a), (second, self.b)]:
            self.assertEqual(self.read(full)["current_artifact"]["path"], path.relative_to(self.vault).as_posix())

    def test_registered_title_and_confirmed_alias_take_priority_over_prefixes(self):
        short = "晨光"
        self.save(short, self.a, "东门", self.read(short)["revision"])
        for suffix in ("周六", "周日"):
            full = short + suffix
            item = self.a.with_name(full + ".md")
            item.write_bytes(full.encode())
            self.save(full, item, full, self.read(full)["revision"])
        self.assertIn("东门", self.read(short)["handoff"])
        self.cli("bind", "--project", short, "--alias", "晨", "--confirm")
        reviewed = self.read(short)
        self.assertTrue(reviewed["requires_review"])  # Binding changed the scope.
        self.assertEqual(self.read("晨")["revision"], reviewed["revision"])
        self.save(short, self.a, "东门", reviewed["revision"])
        self.assertIn("东门", self.read("晨")["handoff"])

    def test_ambiguous_query_waits_for_scope_before_returning_sources(self):
        prefix = "湖畔"
        for full, path in [("湖畔上午", self.a), ("湖畔下午", self.b)]:
            self.save(full, path, full, self.read(full)["revision"])
        (self.source / "通用.txt").write_bytes("湖畔其他场次的青石桥".encode())
        plan = self.cli("plan", "--source", self.source)
        self.cli("build", "--confirm", plan["confirm"])
        result = self.cli("resume", "--project", prefix, "--query", "青石桥")
        self.assertTrue(result["requires_review"])
        self.assertFalse(result["hits"])
        self.assertIsNone(result["revision"])
        scoped = self.home / "另有独立约定.txt"
        scoped.write_bytes("湖畔独立项目，周二集合".encode())
        refused = self.cli("plan", "--project", prefix, "--source", scoped, fail=True)
        self.assertIn("简称", refused["error"])
        self.assertNotIn("周二", str(refused))
        self.assertFalse((self.workspace / ".sources/scan-plan.json").exists())
        plan = self.cli("plan", "--project", prefix, "--source", scoped, "--new-project")
        self.cli("build", "--confirm", plan["confirm"])
        exact = self.read(prefix)
        self.assertTrue(exact["revision"])
        self.assertIn(str(scoped), [row["source"] for row in exact["hits"]])

    def test_owner_and_revision_are_independent_even_for_old_links(self):
        a, b = self.read("甲")["revision"], self.read("乙")["revision"]
        self.assertNotEqual(a, b)
        self.assertEqual(self.save("甲", self.a, "首稿", None, fail=True)["code"], "revision_required")
        self.assertFalse(list((self.vault / "事项").iterdir()))
        card = Path(self.save("甲", self.a, "首稿", a)["project"])
        self.assertEqual(self.save("乙", self.a, "误挂", b, fail=True)["code"], "artifact_owned")
        self.assertIsNone(self.read("乙")["history"])
        other = Path(self.save("乙", self.b, "初稿", b)["project"])
        a, b = self.read("甲")["revision"], self.read("乙")["revision"]
        before = other.read_bytes()
        for rev, code in ((None, "revision_required"), (a, "revision_changed")):
            self.assertEqual(self.save("乙", self.b, "修订", rev, fail=True)["code"], code)
            self.assertEqual(other.read_bytes(), before)
        self.assertTrue(self.save("乙", self.b, "修订", b)["readback"])
        self.assertIn("修订", self.read("乙")["handoff"])
        updated = other.read_bytes()
        for version in ("首稿", "另稿"):
            if version == "另稿":
                new = self.a.with_name("甲修订.md")
                new.write_text("另稿", encoding="utf-8")
                self.save("甲", new, version, a)
            first = card.read_bytes()
            denied = self.save("乙", self.a, "误挂", self.read("乙")["revision"], fail=True)
            self.assertEqual(denied["code"], "artifact_owned")
            self.assertEqual((card.read_bytes(), other.read_bytes()), (first, updated))

    def test_second_manual_edit_invalidates_review_even_with_same_size_and_time(self):
        card = Path(self.save("甲", self.a, "东门", self.read()["revision"])["project"])
        before = card.read_bytes()
        self.a.write_bytes("南门".encode())
        old = self.read()
        stamp = self.a.stat()
        self.a.write_bytes("西门".encode())
        os.utime(self.a, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        fresh = self.read()
        self.assertTrue(old["requires_review"])
        self.assertEqual(old["requires_review"], fresh["requires_review"])
        self.assertNotEqual(old["revision"], fresh["revision"])
        self.assertEqual(fresh["current_artifact"]["sha256"], hashlib.sha256(self.a.read_bytes()).hexdigest())
        self.assertFalse(fresh["current_artifact"]["matches_record"])
        self.assertEqual(self.save("甲", self.b, "南门", old["revision"], fail=True)["code"], "revision_changed")
        self.assertEqual(card.read_bytes(), before)
        self.b.write_bytes("西门".encode())
        self.assertTrue(self.save("甲", self.b, "西门", fresh["revision"])["readback"])
        self.assertIn("西门", self.read()["handoff"])
        self.assertEqual(self.a.read_bytes(), "西门".encode())

    def test_missing_checksum_does_not_release_another_projects_file(self):
        card = Path(self.save("甲", self.a, "首稿", self.read()["revision"])["project"])
        text, count = re.subn(r"\) · [0-9a-f]{12}", ")", card.read_text(encoding="utf-8"))
        self.assertEqual(count, 1)
        card.write_text(text, encoding="utf-8")
        self.assertTrue(self.read()["requires_review"])
        denied = self.save("乙", self.a, "误挂", self.read("乙")["revision"], fail=True)
        self.assertEqual(denied["code"], "artifact_owned")
        self.assertIsNone(self.read("乙")["history"])

    def test_file_emptied_while_reviewing_cannot_be_committed(self):
        with patch.object(sys, "path", [str(SCRIPT.parent), *sys.path]):
            import assistant
        args = SimpleNamespace(command="save", project="甲", kind=None, standard=None, ref=[],
                               artifact=self.a.relative_to(self.vault), result="初稿", next="等反馈",
                               evidence="虚构", revision=self.read()["revision"])
        original = assistant.resume

        def concurrent_edit(*values):
            result = original(*values)
            self.a.write_bytes(b"")
            return result

        with patch.object(assistant, "resume", concurrent_edit):
            with self.assertRaises(assistant.SaveRejected) as raised:
                assistant.save(args, self.workspace, self.vault, self.workspace / ".sources")
        self.assertEqual(raised.exception.code, "revision_changed")
        self.assertIsNone(self.read()["history"])

    def test_receipt_checks_first_body_even_when_the_marker_and_history_match(self):
        for result in ("原定", "更正", "原定"):
            card = Path(self.save("甲", self.a, result, self.read()["revision"])["project"])
        edited = card.read_bytes().replace("原定".encode(), "手改".encode(), 1)
        card.write_bytes(edited)
        self.assertIn("手改", self.read()["handoff"])
        self.assertTrue(self.save("甲", self.a, "原定", self.read()["revision"])["readback"])
        new = card.read_bytes()
        entries = new.split(b"<!-- entry ")
        self.assertIn("原定".encode(), entries[1])
        self.assertEqual(entries[2:], edited.split(b"<!-- entry ")[1:])
        self.assertNotIn("手改", self.read()["handoff"])
        self.save("甲", self.a, "原定", self.read()["revision"])
        self.assertEqual(card.read_bytes(), new)

    def test_rebuild_index_without_replaying_decision_or_losing_either_edit(self):
        index = self.vault / "继续工作.md"
        index.write_bytes(b"personal")
        first = self.save("甲", self.a, "待定", self.read()["revision"])
        self.assertEqual(first["index_state"], "merge_required")
        merge = self.vault / first["index"]
        merge.write_bytes(b"personal notes")
        result = self.save("甲", self.b, "已取消", self.read()["revision"])
        self.assertEqual([result[k] for k in ("state", "record", "index_state", "retry")],
                         ["partial", "committed", "pending", "index_only"])
        card = Path(first["project"])
        data = card.read_bytes()
        self.assertIn("已取消".encode(), data.split(b"<!-- entry ")[1])
        self.assertIn("已取消", self.read()["handoff"])
        self.cli("reindex", fail=True)
        self.assertEqual(merge.read_bytes(), b"personal notes")
        backup = merge.rename(merge.with_name("保留批注.md"))
        self.assertEqual(self.cli("reindex")["index"], first["index"])
        self.assertEqual((index.read_bytes(), backup.read_bytes(), card.read_bytes()),
                         (b"personal", b"personal notes", data))


if __name__ == "__main__":
    unittest.main()
