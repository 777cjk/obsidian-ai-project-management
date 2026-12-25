"""End-to-end checks with isolated homes and one new interpreter per operation."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import test_friend_workflow as friend


class UnifiedTests(unittest.TestCase):
    cli = friend.FriendWorkflowTests.cli
    project = "小满约拍"
    new_time = "小满约拍已确认改到周日上午十一点。取消周六安排。"

    def setUp(self):
        friend.FriendWorkflowTests.setUp(self)
        self.cli("init")
        self.script = self.workspace / ".tools" / "assistant.py"
        self.matter = ["--project", self.project]
        self.early = self.source / "初稿.md"
        self.early.write_text("小满约拍，周六下午三点，等待确认。", encoding="utf-8")
        self.later = self.home / "追加材料"
        self.later.mkdir()
        self.reply = self.later / "时间确认.txt"
        self.reply.write_text(self.new_time, encoding="utf-8")
        self.artifact = self.vault / "成果" / "通知.md"
        self.artifact.write_text("暂定周六", encoding="utf-8")
        self.save = ["save", *self.matter, "--artifact", "成果/通知.md", "--result", "已起草",
                     "--evidence", "模拟来信", "--next", "等小满确认时间"]

    def collect(self, *options):
        preview = self.cli("plan", *self.matter, *options)
        return self.cli("build", "--confirm", preview["confirm"])

    def start(self):
        self.collect("--source", self.source)
        initial = self.cli("resume", *self.matter)
        self.cli(*self.save, "--ref", initial["hits"][0]["ref"], "--revision", initial["revision"])
        return self.cli("resume", *self.matter)

    def manifest(self, path):
        data = path.read_bytes()
        manifest = self.root / "manifest.json"
        sid = "local:files:" + path.name
        entry = {"provider": "local", "source_id": sid, "revision_id": sid + "@v1",
                 "version": 1, "permissions": "local_read", "retrieval_status": "metadata_only",
                 "relative_path": path.name, "locator": str(path), "content_sha256": hashlib.sha256(data).hexdigest(),
                 "size_bytes": len(data)}
        manifest.write_text(json.dumps({"manifest_version": 1, "root_label": "files", "entries": [entry]}),
                            encoding="utf-8")
        return ["--manifest", manifest, "--root", path.parent]

    def test_clear_change_across_folders_and_second_ai(self):
        first = self.start()
        self.assertIn("等小满确认时间", first["handoff"])
        (self.later / "不在清单.txt").write_text("小满约拍改到周五", encoding="utf-8")
        report = self.collect(*self.manifest(self.reply))
        self.assertEqual(report["from_manifest"], 1)
        result = self.cli("resume", *self.matter)
        self.assertEqual(result["total_matches"], 2)
        self.assertFalse(result["handoff"])
        self.assertTrue(result["requires_review"])
        self.assertEqual(result["hits"][0]["origin"]["provider"], "local")
        self.assertEqual(result["draft"]["source"], str(self.reply))
        self.assertIn("周日上午十一点", result["draft"]["text"])
        self.assertNotIn("等小满确认时间", str(result))
        self.assertNotIn("周五", str(result))
        page = self.cli("brief", *self.matter)["page"]
        self.assertIn("改期草稿", (self.vault / page).read_text(encoding="utf-8"))
        self.cli(*self.save, "--revision", first["revision"], fail=True)
        self.cli(*self.save, fail=True)
        revised = self.vault / "成果" / "第二版.md"
        revised.write_text(result["draft"]["text"], encoding="utf-8")
        self.cli("save", *self.matter, "--artifact", "成果/第二版.md", "--evidence", "确认原话",
                 "--result", "已改为周日上午十一点", "--next", "核对雨天方案",
                 "--ref", result["draft"]["ref"], "--revision", result["revision"])
        final = self.cli("resume", *self.matter)
        self.assertFalse(final["requires_review"])
        self.assertIn("核对雨天方案", final["handoff"])
        self.assertNotIn("等小满确认时间", final["handoff"])
        self.assertEqual(self.artifact.read_text(encoding="utf-8"), "暂定周六")

    def test_ambiguous_and_missing_attachments_never_produce_draft(self):
        self.start()
        (self.later / "另一时间.txt").write_text("小满约拍已确认改为周五下午三点", encoding="utf-8")
        (self.later / "未读.pdf").write_bytes(b"%PDF-1.0")
        self.collect("--source", self.later)
        result = self.cli("resume", *self.matter, "--limit", "1")
        self.assertTrue(result["truncated"])
        self.assertEqual(result["changed_count"], 2)
        self.assertTrue(result["coverage"])
        self.assertFalse(result["draft"])
        self.assertFalse(result["handoff"])
        self.cli("plan", *self.matter, "--refresh")
        self.assertTrue(self.cli("resume", *self.matter)["coverage"])

    def test_explicit_scope_isolates_same_name_and_cross_references(self):
        base = self.start()
        plan = self.cli("plan", "--project", "小满约拍第二场", "--source", self.later)
        self.cli("build", "--confirm", plan["confirm"])
        first = self.cli("resume", *self.matter)
        self.assertEqual(first["revision"], base["revision"])
        self.assertNotIn("周日", str(first))
        second = self.cli("resume", "--project", "小满约拍第二场")
        self.cli(*self.save, "--ref", second["hits"][0]["ref"], "--revision", first["revision"], fail=True)
        self.cli("plan", *self.matter, "--source", self.later, fail=True)

    def test_alias_and_card_rechecked_on_next_process(self):
        card = self.root / "主卡.md"
        text = "---\nproject_card: true\nname: 小满约拍\ncurrent_stage: 约时间\nnext_action: 等确认\n---\n"
        card.write_text(text, encoding="utf-8")
        self.cli("bind", *self.matter, "--card", card, "--alias", "小满", "--confirm")
        first = self.start()
        rev = first["external"]["card"]["revision"]
        self.assertEqual(self.cli("resume", "--project", "小满")["revision"], first["revision"])
        changed = text.replace("等确认", "先查场地")
        card.write_text(changed, encoding="utf-8")
        current = self.cli("resume", "--project", "小满")
        self.assertNotEqual(rev, current["external"]["card"]["revision"])
        self.assertIn("先查场地", str(current))
        self.assertFalse(current["handoff"])
        self.cli(*self.save, "--revision", first["revision"], fail=True)
        proposal = self.cli(*self.save, "--revision", current["revision"])["master_proposal"]
        self.assertFalse(proposal["applied"])
        self.assertEqual(proposal["expected_card_sha256"], hashlib.sha256(card.read_bytes()).hexdigest())
        self.assertEqual(card.read_text(encoding="utf-8"), changed)
        self.cli("bind", "--project", "另一场", "--alias", "小满", "--confirm", fail=True)
        self.cli("bind", *self.matter, "--unlink", "--confirm")
        self.assertFalse(self.cli("resume", *self.matter)["external"]["card"])

    def test_read_existing_approval_in_place_without_receipts(self):
        old = self.home / "旧知识库"
        def run(*args):
            output = subprocess.check_output(
                [sys.executable, "-B", "-X", "utf8", str(self.script.parent / "knowledge_loop.py"),
                 args[0], "--workspace", str(old), *map(str, args[1:])],
                env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))
            return json.loads(output)
        run("init")
        row = run("ingest", "--source", self.early)
        run("review", "--candidate", row["candidates"][0], "--decision", "approve", "--summary", "核对过")
        run("ingest", "--source", self.reply)
        def snapshot():
            return {p: p.read_bytes() for p in old.rglob("*") if p.is_file()}
        before = snapshot()
        self.cli("bind", *self.matter, "--legacy", old, "--confirm")
        result = self.cli("resume", *self.matter)
        self.assertEqual(len(result["external"]["approved"]), 1)
        self.assertNotIn("十一点", str(result))
        self.assertEqual(result["total_matches"], 0)
        self.assertEqual(snapshot(), before)
        self.cli(*self.save, "--revision", result["revision"])
        saved = self.cli("resume", *self.matter)
        (old / result["external"]["approved"][0]["knowledge_path"]).unlink()
        lost = self.cli("resume", *self.matter)
        self.assertTrue(lost["requires_review"])
        self.assertFalse(lost["handoff"])
        self.assertNotEqual(saved["revision"], lost["revision"])
        self.cli(*self.save, "--revision", saved["revision"], fail=True)

    def test_alias_reserved_before_first_handoff(self):
        self.cli("plan", *self.matter, "--source", self.source)
        overlap = ["bind", "--project", "读书会", "--alias", self.project, "--confirm"]
        self.cli(*overlap, fail=True)
        self.collect("--source", self.source)
        self.cli(*overlap, fail=True)
        self.assertEqual(self.cli("resume", *self.matter)["project"], self.project)

    def test_long_record_keeps_both_ends_and_every_match_is_recoverable(self):
        lines = [f"镜头紧张 {i}" for i in range(12)]
        lines.insert(3, "不相干的旁注")
        lines.insert(6, "与这个问题无关的旁注")
        lines[-1] += " 最后一次反馈"
        self.early.write_text("\n".join(lines), encoding="utf-8")
        self.collect("--source", self.source)
        args = [*self.matter, "--query", "镜头紧张"]
        result = self.cli("resume", *args)
        hit, = result["hits"]
        self.assertEqual([n for n, _ in hit["lines"]], [1, 2, 3, 13, 14])
        self.assertIn("最后一次反馈", hit["lines"][-1][1])
        self.assertEqual((hit["matching_lines"], hit["omitted_lines"]), (12, 7))
        self.assertTrue(result["truncated"])
        self.assertFalse(result["documents_truncated"])
        self.assertNotIn("无关的旁注", str(result))
        pages = [self.cli("resume", *args, "--match-page", i) for i in (1, 2, 3)]
        self.assertTrue(all(p["revision"] == result["revision"] for p in pages))
        self.assertEqual([n for p in pages for n, _ in p["hits"][0]["lines"]],
                         [n for n in range(1, 15) if n not in (4, 7)])
        self.assertFalse(self.cli("resume", *args, "--match-page", 4)["hits"][0]["lines"])
        self.cli("resume", *args, "--match-page", 0, fail=True)
        report = self.cli("brief", *args)
        page = (self.vault / report["page"]).read_text(encoding="utf-8")
        self.assertIn("另有 7 行", page)
        self.assertIn("最后一次反馈", page)
        self.assertIn("L14", page)
        self.assertNotIn("无关的旁注", page)
        self.early.write_text("改稿", encoding="utf-8")
        stale = self.cli("resume", *args, "--match-page", 2)
        self.assertTrue(stale["requires_review"])
        self.assertFalse(stale["hits"])

    def test_fourth_match_and_clipped_line_are_visible(self):
        self.early.write_text("站姿 1\n站姿 2\n站姿 3\n站姿 后来改变想法", encoding="utf-8")
        self.reply.write_text("站姿 " + "很" * 300 + "长", encoding="utf-8")
        self.collect("--source", self.source)
        args = [*self.matter, "--query", "站姿"]
        result = self.cli("resume", *args)
        self.assertFalse(result["truncated"])
        self.assertIn("后来改变想法", result["hits"][0]["lines"][-1][1])
        self.collect("--source", self.later)
        longer = self.cli("resume", *args)
        self.assertTrue(longer["truncated"])
        self.assertEqual([h["clipped_lines"] for h in longer["hits"] if h["clipped_lines"]], [[1]])
        report = self.cli("brief", *args)
        self.assertIn("仅显示部分文字", (self.vault / report["page"]).read_text(encoding="utf-8"))

    def test_unscoped_keyword_page_warns_when_source_changes(self):
        self.early.write_text("旁注\n" + "人像练习\n" * 7, encoding="utf-8")
        plan = self.cli("plan", "--source", self.source)
        self.cli("build", "--confirm", plan["confirm"])
        args = ["resume", *self.matter, "--query", "人像练习", "--match-page"]
        first = self.cli(*args, 1)
        self.assertEqual(first["hits"][0]["matching_lines"], 7)
        self.early.write_text("已改稿", encoding="utf-8")
        second = self.cli(*args, 2)
        self.assertTrue(second["requires_review"])
        self.assertFalse(second["hits"])
        self.assertEqual(second["stale"][0][0], first["hits"][0]["id"])

    def test_project_name_paging_keeps_source_and_revision(self):
        self.early.write_text((self.project + " 已确认\n") * 6, encoding="utf-8")
        self.collect("--source", self.source)
        preview = self.cli("resume", *self.matter)
        end = self.cli("resume", *self.matter, "--match-page", 2)
        self.assertEqual(preview["revision"], end["revision"])
        self.assertEqual(end["hits"][0]["lines"], [[6, self.project + " 已确认"]])
        report = self.cli("brief", *self.matter)
        page = (self.vault / report["page"]).read_text(encoding="utf-8")
        self.assertIn("另有 1 行未纳入摘录", page)
        self.assertIn("--limit 10 --match-page 1", page)

    def test_refresh_checks_all_prior_roots_without_reading_new_files_early(self):
        sub = self.source / "深层目录"
        sub.mkdir()
        self.collect("--source", self.source)
        self.collect("--source", self.later)
        self.cli(*self.save, "--revision", self.cli("resume", *self.matter)["revision"])
        extra = sub / "新答复.txt"
        extra.write_text("小满约拍撤回了改期，改到周五。", encoding="utf-8")
        before = self.cli("resume", *self.matter)
        self.assertFalse(before["handoff"])
        self.assertNotIn("周五", str(before))
        self.assertTrue(before["coverage"])
        self.assertEqual(self.collect("--refresh")["counts"]["imported"], 1)
        after = self.cli("resume", *self.matter)
        self.assertFalse(after["handoff"])
        self.assertIn("周五", str(after))
        self.assertFalse(after["draft"])

    def test_same_card_cannot_be_linked_twice_using_alternate_name(self):
        card = self.root / "协作.md"
        card.write_text("---\nproject_card: true\nname: 小满约拍\naliases: [别名]\ncurrent_stage: 待询问\nnext_action: 复核\n---\n", encoding="utf-8")
        self.cli("bind", *self.matter, "--card", card, "--confirm")
        self.cli("bind", "--project", "别名", "--card", card, "--confirm", fail=True)

    def test_personal_profile_requires_separate_approval_and_excludes_old_map(self):
        old = self.home / "旧背景"
        def profile(command, *args):
            subprocess.check_output(
                [sys.executable, "-B", "-X", "utf8", str(self.script.parent / "profile_scan.py"),
                 command, "--workspace", str(old), *map(str, args)],
                env=dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))
        self.early.write_text("我希望所有通知注明集合时间。", encoding="utf-8")
        profile("plan", "--source", self.source, "--only-sources")
        profile("collect", "--confirm-scope")
        bind = ["bind", *self.matter, "--profile", old, "--confirm"]
        self.cli(*bind, fail=True)
        profile("review-profile", "--decision", "approve", "--confirm")
        self.cli(*bind)
        local = self.cli("resume", *self.matter)
        self.assertIn("集合时间", local["external"]["profile"]["excerpt"])
        self.assertNotIn("集合时间", str(self.cli("resume", "--project", "其他")))
        (old / "knowledge/profile-context.md").write_text("未经确认的修改", encoding="utf-8")
        changed = self.cli("resume", *self.matter)
        self.assertFalse(changed["external"]["profile"])
        self.assertTrue(changed["requires_review"])

    def test_changed_manifest_and_replaced_source_blocked_before_snapshot(self):
        params = self.manifest(self.reply)
        preview = self.cli("plan", *params, *self.matter)
        params[1].write_text("{}", encoding="utf-8")
        self.cli("build", "--confirm", preview["confirm"], fail=True)
        self.assertFalse((self.workspace / ".sources" / "manifest.json").exists())
        params = self.manifest(self.reply)
        preview = self.cli("plan", *params, *self.matter)
        stamp = self.reply.stat()
        self.reply.write_text(self.new_time.replace("十一", "十二"), encoding="utf-8")
        os.utime(self.reply, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.cli("build", "--confirm", preview["confirm"], fail=True)

    @unittest.skipUnless(importlib.util.find_spec("pypdf") and importlib.util.find_spec("reportlab"),
                         "requires optional local PDF test packages")
    def test_real_text_pdf_provenance_and_missing_page(self):
        from reportlab.pdfgen import canvas
        pdf = self.source / "booking.pdf"
        doc = canvas.Canvas(str(pdf))
        doc.drawString(40, 700, "Meeting confirmed at 11 AM.")
        doc.save()
        self.assertTrue(self.collect("--source", self.source)["coverage"])
        self.assertFalse(self.collect("--refresh", "--pdf")["coverage"])
        result = self.cli("resume", *self.matter, "--query", "Meeting")
        self.assertEqual(result["hits"][0]["pages"], {"2": 1})
        doc = canvas.Canvas(str(pdf))
        doc.drawString(40, 700, "Meeting")
        doc.showPage()
        doc.showPage()
        doc.save()
        self.assertIn("OCR", str(self.collect("--refresh")["coverage"]))
        self.assertNotIn("11 AM", str(self.cli("resume", *self.matter)))
