"""Exercise the real legacy writer on fictitious material in temporary directories."""
import hashlib
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_loop as loop
from vault_reader import read_context


class VaultReaderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.card = self.base / "测试卡.md"
        self.workspace = self.base / "old"
        self.manifest = self.workspace / "manifest.json"

    def write_card(self, aliases="['样例', “甲，乙”, Sample]", **extra):
        fields = dict(project_card="true", name='"示例：春天"', aliases=aliases,
                      current_stage="‘复核’", next_action="看原图")
        fields.update(extra)
        lines = ["---", *(f"{k}: {v}" for k, v in fields.items()), "---", "正文不可见"]
        self.card.write_bytes("\r\n".join(lines).encode("utf-8-sig"))

    def read_card(self, project="样例"):
        return read_context(project=project, card=str(self.card))

    def ingest(self, filename="fixture.txt", text="第一行\n样例与摄影\n", decision="approve", *, newline=None):
        source = self.base / filename
        source.write_text(text, encoding="utf-8", newline=newline)
        parser = loop.parser()
        common = ["--workspace", str(self.workspace)]
        result = loop.ingest(parser.parse_args(["ingest", *common, "--source", str(source)]))
        if decision:
            loop.review(parser.parse_args([
                "review", *common, "--candidate", result["candidates"][0], "--decision",
                decision, "--summary", "未经独立校验的摘要",
            ]))
        return json.loads(self.manifest.read_bytes())["entries"][-1]

    def read_old(self, **kwargs):
        return read_context(project="样例", legacy=str(self.workspace), **kwargs)

    def snapshot(self):
        return {p: (p.stat().st_mtime_ns, p.stat().st_mode, p.read_bytes() if p.is_file() else None)
                for p in self.base.rglob("*")}

    def test_aliases_revision_and_no_commands(self):
        self.write_card(resume_command=f"touch {self.base / 'executed'}")
        before = self.snapshot()
        for name in ("示例：春天", "样例", "甲，乙", "Sample"):
            card = self.read_card(name)["card"]
            self.assertEqual(card["name"], "示例：春天")
            self.assertEqual(card["revision"], hashlib.sha256(self.card.read_bytes()).hexdigest())
            self.assertEqual(card["current_stage"], "复核")
            self.assertEqual(card["next_action"], "看原图")
            self.assertNotIn("resume_command", card)
        self.assertEqual(before, self.snapshot())
        for wrong in ("示例", "测试卡", "样", "正文不可见"):
            self.assertIsNone(self.read_card(wrong)["card"])

    def test_block_aliases_and_incomplete_fields(self):
        self.write_card("\n  - '样例'\n  - Other", next_action=">-\n  下一步\n  看照片")
        self.assertEqual(self.read_card()["card"]["next_action"], "下一步 看照片")
        self.write_card(current_stage="长" * 2000, next_action="password=fictional-only")
        result = self.read_card()
        self.assertFalse(result["card"]["complete"])
        self.assertIn("不完整", result["card"]["current_stage"])
        self.assertNotIn("fictional", str(result))
        self.assertTrue(result["warnings"])

    def test_bad_cards_and_missing_workspace(self):
        for marker in ("false", "true-ish", "true\nproject_card: false"):
            self.write_card(project_card=marker)
            self.assertIsNone(self.read_card()["card"])
        self.card.write_text("---\nname: 样例\n---\nproject_card: true", encoding="utf-8")
        self.assertIsNone(self.read_card()["card"])
        self.assertTrue(self.read_old()["warnings"])
        self.assertFalse(self.workspace.exists())

    def test_reject_links_and_parent_traversal(self):
        self.write_card()
        link = self.base / "alias.md"
        link.symlink_to(self.card)
        linked_dir = self.base / "linked"
        linked_dir.symlink_to(self.base, target_is_directory=True)
        for path in (link, linked_dir / self.card.name, self.base / ".." / self.base.name / self.card.name):
            self.assertIsNone(read_context(project="样例", card=str(path))["card"])

    def test_portable_reviewed_paths_preserve_crlf_and_original_metadata(self):
        initial = self.ingest(newline="\r\n")
        raw = self.workspace / initial["raw_path"]
        asset = self.workspace / initial["knowledge_path"]
        text = raw.read_bytes().decode("utf-8")
        self.assertIn("\r\n", text)
        data = json.loads(self.manifest.read_bytes())
        entry = data["entries"][0]
        for separator in ("\\", "/"):
            with self.subTest(separator=separator):
                entry["raw_path"] = "raw" + separator + raw.name
                entry["knowledge_path"] = "knowledge" + separator + asset.name
                self.manifest.write_bytes(json.dumps(data).encode())
                markdown = loop.knowledge_markdown(entry, text, "已审核")
                asset.write_bytes(markdown.encode())
                before = self.snapshot()
                result = self.read_old()
                self.assertEqual(len(result["approved"]), 1, result)
                hit = result["approved"][0]
                self.assertEqual(hit["snippet"], "样例与摄影")
                self.assertEqual(markdown.splitlines()[hit["line"] - 1], hit["snippet"])
                self.assertEqual(hit["knowledge_path"], "knowledge/" + asset.name)
                self.assertTrue(hit["citation"].startswith(f"knowledge/{asset.name}:{hit['line']}#"))
                self.assertEqual(before, self.snapshot())

        for prefix in ("knowledge//", "knowledge\\/", "knowledge/./", "knowledge\\..\\knowledge\\",
                       "knowledge/nested/", "C:\\knowledge\\", "\\knowledge\\", "knowledge/C:"):
            with self.subTest(prefix=prefix):
                entry["knowledge_path"] = prefix + asset.name
                self.manifest.write_bytes(json.dumps(data).encode())
                self.assertEqual(self.read_old()["legacy_skipped"], 1)

    def test_043_markdown_requires_exact_historical_metadata(self):
        entry = self.ingest(newline="\r\n")
        asset = self.workspace / entry["knowledge_path"]
        old = "\n".join(line for line in asset.read_bytes().decode("utf-8").split("\n")
                        if not line.startswith(("source_kind:", "privacy_scope:", "category:")))
        asset.write_bytes(old.encode())
        self.assertFalse(self.read_old()["approved"])
        metadata = json.loads(self.manifest.read_bytes())
        for key in ("source_kind", "privacy_scope", "category_candidate", "classification_reasons"):
            metadata["entries"][0].pop(key)
        self.manifest.write_text(json.dumps(metadata), encoding="utf-8")
        self.assertIn("样例与摄影", self.read_old()["approved"][0]["snippet"])
        asset.write_bytes(old.replace("样例与摄影", "样例与其他").encode())
        self.assertFalse(self.read_old()["approved"])

    def test_approved_only_with_citation_no_mutation(self):
        self.ingest("pending.md", decision=None)
        self.ingest("conflict.md", decision="contradictory")
        self.ingest("rejected.md", decision="reject")
        self.ingest("unrelated.md", text="其他项目")
        entry = self.ingest()
        self.ingest("later.md")
        before = self.snapshot()
        result = self.read_old(limit=1)
        self.assertEqual(len(result["approved"]), 1, result)
        hit = result["approved"][0]
        self.assertEqual(hit["source_refs"], [entry["source_id"]])
        asset = self.workspace / hit["knowledge_path"]
        self.assertEqual(hit["snippet"], asset.read_text(encoding="utf-8").splitlines()[hit["line"] - 1])
        self.assertIn(f":{hit['line']}#", hit["citation"])
        self.assertNotIn("未经独立校验", str(result))
        self.assertEqual(len(self.read_old()["approved"]), 2)
        self.assertEqual(before, self.snapshot())

    def test_legacy_revision_and_read_budgets(self):
        self.assertNotIn("legacy_revision", self.read_old())
        self.ingest()
        self.ingest("second.md")
        result = self.read_old()
        self.assertEqual(result["legacy_revision"], hashlib.sha256(self.manifest.read_bytes()).hexdigest())
        self.assertFalse(result["legacy_truncated"])
        self.assertTrue(self.read_old(limit=1)["legacy_truncated"])
        with patch("vault_reader.MAX_ENTRIES", 1):
            result = self.read_old()
            self.assertTrue(result["legacy_truncated"])
            self.assertEqual(len(result["approved"]), 1)
        with patch("vault_reader.MAX_READ_BYTES", 2 * self.manifest.stat().st_size):
            result = self.read_old()
            self.assertTrue(result["legacy_truncated"])
            self.assertFalse(result["approved"])
        with patch("vault_reader.MAX_READ_BYTES", 0):
            self.assertNotIn("legacy_revision", self.read_old())

    def test_reingest_revocation_and_sensitive(self):
        self.ingest()
        self.ingest(text="样例更新", decision=None)
        self.ingest("sensitive.md", text="样例 token=fictional-private")
        self.ingest("revoked.md")
        data = json.loads(self.manifest.read_bytes())
        data["entries"][-1]["revoked_at"] = "today"
        self.manifest.write_text(json.dumps(data), encoding="utf-8")
        result = self.read_old()
        self.assertEqual(result["approved"], [])
        self.assertNotIn("fictional-private", str(result))

    def test_independent_inputs_duplicate_source_and_long_snippet(self):
        self.write_card()
        self.ingest(text="起" * 1000 + "示例：春天 可核对")
        args = dict(project="样例", legacy=str(self.workspace), card=str(self.card))
        result = read_context(**args)
        self.assertIn("示例：春天", result["approved"][0]["snippet"])
        self.assertTrue(result["approved"][0]["snippet_truncated"])
        data = json.loads(self.manifest.read_bytes())
        data["entries"].append(dict(data["entries"][0], review_status="unreviewed"))
        self.manifest.write_text(json.dumps(data), encoding="utf-8")
        result = read_context(**args)
        self.assertTrue(result["card"])
        self.assertFalse(result["approved"])
        self.assertTrue(result["warnings"])

    def test_reject_changed_assets_and_invalid_paths(self):
        entry = self.ingest()
        for key in ("raw_path", "knowledge_path"):
            path = self.workspace / entry[key]
            content = path.read_bytes()
            path.write_bytes(content + b"tampered")
            self.assertFalse(self.read_old()["approved"])
            path.unlink()
            target = self.base / key
            target.write_bytes(content)
            path.symlink_to(target)
            self.assertFalse(self.read_old()["approved"])
            path.unlink()
            path.write_bytes(content)
        data = json.loads(self.manifest.read_bytes())
        for value in ("../raw_path", "/tmp/fake", None, {"bad": True}):
            data["entries"][0]["raw_path"] = value
            self.manifest.write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(self.read_old()["approved"])
        self.manifest.write_text("{", encoding="utf-8")
        self.assertTrue(self.read_old()["warnings"])


if __name__ == "__main__":
    unittest.main()
