"""Manifest imports use fictional, offline snapshots in one temporary directory."""

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ingest_bridge as bridge


class IngestBridgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == "nt" else None)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "授权目录"
        self.root.mkdir()
        self.manifest = self.base / "manifest.json"
        self.path = self.root / "主题.md"
        self.body = b"example"
        self.path.write_bytes(self.body)
        self.sha = hashlib.sha256(self.body).hexdigest()
        self.local = {
            "provider": "local", "source_id": "local:notes:主题.md",
            "locator": str(self.path), "relative_path": "主题.md", "version": 1,
            "revision_id": "local:notes:主题.md@v1", "permissions": "local_read",
            "content_sha256": self.sha, "size_bytes": len(self.body), "retrieval_status": "metadata_only",
        }

    def select(self, *entries, root=None, **meta):
        payload = {"manifest_version": 1, "root_label": "notes", "entries": entries, **meta}
        self.manifest.write_text(json.dumps(payload), encoding="utf-8")
        return bridge.select_sources(str(self.manifest), str(root or self.root))

    def test_preview_reads_only_manifest_and_ignores_history(self):
        (self.root / "unlisted.txt").write_bytes(b"unlisted")
        with patch.object(os, "open", wraps=os.open) as opened, patch.object(os, "walk", side_effect=AssertionError):
            result = self.select(self.local, history=[self.local], deleted=[self.local])
        self.assertEqual([call.args[0] for call in opened.call_args_list], [self.manifest])
        self.assertEqual(result["sources"], [str(self.path)])
        self.assertEqual(result["gaps"], [])
        records = json.loads(json.dumps(result["records"]))
        self.assertEqual(records[str(self.path)]["coverage"], "local_file")
        self.assertEqual(records[str(self.path)]["sha256"], self.sha)
        bridge.verify_sources(records)

    def test_missing_denied_and_empty_sources_do_not_trigger_fallback(self):
        self.path.unlink()
        self.assertEqual(self.select(self.local)["sources"], [])
        self.assertTrue(self.select(history=[self.local])["gaps"])
        path = self.root / "credentials.json"
        path.write_bytes(self.body)
        private = {**self.local, "locator": str(path), "relative_path": path.name,
                   "source_id": f"local:notes:{path.name}", "revision_id": f"local:notes:{path.name}@v1"}
        result = self.select(private)
        self.assertEqual(result["records"], {})
        self.assertEqual(len(result["gaps"]), 1)
        self.assertNotIn(path.name, str(result["gaps"]))

    def test_invalid_paths_revisions_sizes_and_duplicate_entries(self):
        for change in ({"locator": str(self.base / self.path.name)}, {"relative_path": "../主题.md"},
                       {"relative_path": "/主题.md"}, {"relative_path": "C:/主题.md"},
                       {"source_id": "local:notes:other.md"}, {"revision_id": "wrong"},
                       {"size_bytes": True}, {"size_bytes": 99}, {"content_sha256": self.sha[:8]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.select({**self.local, **change})
        with self.assertRaises(ValueError):
            self.select(self.local, self.local)
        for value in ("", str(self.root.parent.parent / "..")):
            with self.assertRaises(ValueError):
                bridge.select_sources(str(self.manifest), value)

    def test_hash_is_checked_at_build_even_with_preserved_stamp(self):
        records = self.select(self.local)["records"]
        before = self.path.stat()
        self.path.write_bytes(b"changed")
        os.utime(self.path, ns=(before.st_atime_ns, before.st_mtime_ns))
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            bridge.verify_sources(records)
        self.path.write_bytes(b"short")
        with self.assertRaises(ValueError):
            bridge.verify_sources(records)
        replacement = self.root / "new.md"
        replacement.write_bytes(self.body)
        os.utime(replacement, ns=(before.st_atime_ns, before.st_mtime_ns))
        replacement.replace(self.path)
        with self.assertRaises(ValueError):
            bridge.verify_sources(records)

    @unittest.skipIf(os.name == "nt", "creating symlinks can require Windows developer mode")
    def test_links_in_manifest_root_and_source_are_rejected(self):
        records = self.select(self.local)["records"]
        link = self.base / "link.json"
        link.symlink_to(self.manifest)
        with self.assertRaises(ValueError):
            bridge.select_sources(str(link), str(self.root))
        self.path.rename(self.base / "real.md")
        self.path.symlink_to(self.base / "real.md")
        with self.assertRaises(ValueError):
            self.select(self.local)
        with self.assertRaises(ValueError):
            bridge.verify_sources(records)
        self.path.unlink()
        os.link(self.base / "real.md", self.path)
        with self.assertRaises(ValueError):
            self.select(self.local)
        self.root.rename(self.base / "moved")
        self.root.symlink_to(self.base / "moved")
        with self.assertRaises(ValueError):
            self.select(self.local)

    def test_feishu_requires_matching_source_url_and_confined_transcript(self):
        path = self.base / ".source" / "artifact-Fixture01" / "transcript.txt"
        path.parent.mkdir(parents=True)
        path.write_bytes(self.body)
        url = "https://team.feishu.cn/minutes/Fixture01"
        entry = {
            "provider": "feishu_minutes", "source_id": "feishu_minutes:Fixture01",
            "locator": url, "source_url": url, "version": 2, "permissions": "user_read",
            "revision_id": "feishu_minutes:Fixture01@v2", "retrieval_status": "content_retrieved",
            "content_sha256": self.sha, "size_bytes": len(self.body),
            "transcript_file": path.relative_to(self.base).as_posix(),
        }
        result = self.select(entry, root=self.base / ".source")
        self.assertEqual(result["records"][str(path)]["coverage"], "source_transcript")
        bridge.verify_sources(result["records"])
        with self.assertRaises(ValueError):
            self.select(entry)
        with self.assertRaises(ValueError):
            self.select(entry, root=self.base.parent)
        for other in (url + "X", url + "?q=1", url.replace("feishu.cn", "feishu.cn.invalid")):
            with self.assertRaises(ValueError):
                self.select({**entry, "locator": other, "source_url": other}, root=self.base)
        for other in ("../主题.md", ".source/../主题.md", "candidates/x.md", ".source/history/old.txt"):
            with self.assertRaises(ValueError):
                self.select({**entry, "transcript_file": other}, root=self.base)

    def test_metadata_only_is_a_gap(self):
        entries = [{"provider": "baidu_netdisk", "retrieval_status": status, "snapshot_file": "fake.json"}
                   for status in ("metadata_only", "abstract_only", "platform_segments")]
        result = self.select(*entries, {"provider": "feishu_minutes"}, {"provider": "unknown"})
        self.assertEqual(result["sources"], [])
        self.assertEqual(len(result["gaps"]), 5)

    def test_baidu_full_download_binds_raw_filename_remote_locator_and_digest(self):
        meta = {"provider": "baidu_netdisk", "retrieval": "official_pcs_download"}
        raw = self.base / "raw"
        raw.mkdir()
        for filename in ("text.txt", "doc.pdf"):
            path = raw / f"42-{filename}"
            path.write_bytes(self.body)
            remote = f"/notes/{filename}"
            download = {"status": "downloaded", "remote_path": remote, "local_path": str(path),
                        "sha256": self.sha, "size_bytes": len(self.body)}
            entry = {"source_id": "baidu_netdisk:42", "filename": filename,
                     "remote_path": remote, "download": download}
            result = self.select(entry, root=raw, **meta)
            self.assertEqual(result["records"][str(path)]["coverage"], "full_download")
            bridge.verify_sources(result["records"])
            with self.assertRaises(ValueError):
                self.select({**entry, "remote_path": "/other.txt"}, root=raw, **meta)
            download["local_path"] = str(self.path)
            with self.assertRaises(ValueError):
                self.select(entry, root=self.base, **meta)

    def test_oversized_or_ambiguous_manifest(self):
        with self.assertRaises(ValueError):
            self.select(*([{}] * (bridge.MAX_ENTRIES + 1)))
        for data in (b'{"manifest_version":1,"entries":[],"entries":[]}', b"x" * (bridge.MAX_MANIFEST_BYTES + 1)):
            self.manifest.write_bytes(data)
            with self.assertRaises(ValueError):
                bridge.select_sources(str(self.manifest), str(self.root))


if __name__ == "__main__":
    unittest.main()
