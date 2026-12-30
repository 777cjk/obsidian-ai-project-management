"""Tests use only synthetic files in a private temporary directory."""
import builtins
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import assistant
import catalog


class CatalogTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path.home() if os.name == "nt" else None)
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.source = self.home / "资料"
        self.source.mkdir()
        self.base, self.vault, self.stage = assistant.workspace(
            SimpleNamespace(command="init", workspace=str(self.home / "助理")))
        self.vault.mkdir()
        self.stage.mkdir()

    def inventory(self, *sources, common=False):
        args = SimpleNamespace(common=common, source=[str(p) for p in sources])
        with patch.object(Path, "home", return_value=self.home):
            return catalog.run(args, self.base, self.vault, self.stage, local=assistant.local,
                               put=assistant.put, clean=assistant.clean,
                               publish_generated=assistant.publish_generated)

    def pages(self, result):
        return "\n".join((self.vault / name).read_text(encoding="utf-8")
                         for name in result["pages"])

    def test_metadata_only_and_overlapping_sources(self):
        nested = self.source / "学习"
        nested.mkdir()
        for name in ("abc.md", "账单.xlsx", "照片.CR3", "风景.nef", "讲话.m4a", "电影.mov",
                     "课件.pptx", "备份.zip", "程序.py", "未知.xyz", "无后缀"):
            (nested / name).write_text("虚构内容", encoding="utf-8")
        with (self.source / "大图.dng").open("wb") as handle:
            handle.truncate(catalog.loop.MAX_FILE_BYTES + 1)
        for file in ("scan-plan.json", "library.json"):
            (self.stage / file).write_bytes(b"untouched")
        stamps = {p: p.stat() for p in self.source.rglob("*")}

        def guard(original):
            def checked(path, *args, **kwargs):
                if isinstance(path, (str, os.PathLike)) and Path(path).is_relative_to(self.source):
                    raise AssertionError("不得打开源文件")
                return original(path, *args, **kwargs)
            return checked

        with patch("io.open", guard(io.open)), patch("builtins.open", guard(builtins.open)), \
                patch("os.open", guard(os.open)):
            result = self.inventory(nested, self.source, nested / "程序.py", self.source)
        self.assertEqual(stamps, {p: p.stat() for p in self.source.rglob("*")})
        for file in ("scan-plan.json", "library.json"):
            self.assertEqual((self.stage / file).read_bytes(), b"untouched")
        self.assertEqual(result["counts"], {"文档": 1, "表格": 1, "图像": 3, "演示": 1, "视频": 1,
                                            "音频": 1, "压缩包": 1, "代码": 1, "其他": 2})
        self.assertEqual(result["files"], 12)
        self.assertEqual(result["large_files"], 1)
        self.assertEqual(result["skipped"]["duplicate_nested_root"], 3)
        self.assertTrue(result["complete"] and result["metadata_only"])
        self.assertNotIn(str(self.source), json.dumps(result, ensure_ascii=False))
        self.assertNotIn("abc.md", json.dumps(result, ensure_ascii=False))
        text = self.pages(result)
        self.assertIn("学习/abc.md", text)
        self.assertIn("知识与学习", text)
        self.assertIn("大文件", text)
        self.assertNotIn("虚构内容", text)

    def test_exclusions_and_scope(self):
        for name in ("密钥列表", "资料密码.txt", "private_key.txt", "auth.json", ".env", "backup.db",
                     ".ssh/backup", "微信文件/secret-copy.txt", "客户凭证/名单.txt", "token.txt",
                     "旧助理/.assistant-home", "旧助理/一般.txt", "node_modules/code.js"):
            path = self.source / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
        (self.source / "普通.pdf").touch()
        result = self.inventory(self.source)
        self.assertEqual(result["counts"], {"文档": 1})
        self.assertIn("普通.pdf", self.pages(result))
        for selected in ([], [""], [self.home], [self.base], [self.vault], [self.source / ".ssh"],
                         [self.source / "客户凭证" / "名单.txt"], [Path(self.home.anchor)]):
            with self.subTest(source=selected), self.assertRaises(ValueError):
                self.inventory(*selected)

    @unittest.skipIf(os.name == "nt", "Windows may require symlink privileges")
    def test_links_and_hostile_names(self):
        outside = self.home / "外部"
        outside.mkdir()
        (outside / "外部.txt").touch()
        (self.source / "链接").symlink_to(outside, target_is_directory=True)
        (self.source / "软链.txt").symlink_to(outside / "外部.txt")
        name = "![[嵌入]]`|<img>\n换  行.md"
        (self.source / name).touch()
        result = self.inventory(self.source)
        self.assertEqual(result["files"], 1)
        text = self.pages(result)
        for forbidden in ("外部.txt", "![[", "<img>", "\n换"):
            self.assertNotIn(forbidden, text)
        self.assertEqual(json.loads(catalog.literal(name)[1:-1]), name)
        with self.assertRaises(ValueError):
            self.inventory(self.source / "链接" / "外部.txt")

    def test_common_and_explicit(self):
        for d in ("Documents", "Music", "Movies", "Videos"):
            (self.home / d).mkdir()
            (self.home / d / "example.bin").touch()
        (self.source / "custom.raw").touch()
        self.assertEqual(self.inventory(common=True)["files"], 4)
        self.assertEqual(self.inventory(self.source, common=True)["files"], 5)
        self.assertEqual(self.inventory(self.source / "custom.raw")["files"], 1)

    def test_paging_repeat_and_preserve_edits(self):
        for i in range(7):
            (self.source / f"{i}.txt").touch()
        with patch.object(catalog, "PAGE_SIZE", 2), patch.object(catalog, "LINKS_PER_PAGE", 2):
            result = self.inventory(self.source)
            self.assertEqual(len(result["pages"]), 6)
            self.assertIn("下一批页码", self.pages(result))
            old = {self.vault / p for p in [result["index"], *result["pages"]]}
            stamps = {p: p.stat().st_mtime_ns for p in old}
            self.assertEqual(result, self.inventory(self.source))
            self.assertEqual(stamps, {p: p.stat().st_mtime_ns for p in old})
            index = self.vault / result["index"]
            page = self.vault / result["pages"][0]
            for p in (page, index):
                p.write_text("手工笔记", encoding="utf-8")
            updated = self.inventory(self.source)
            for p in (page, index):
                self.assertEqual(p.read_text(encoding="utf-8"), "手工笔记")
            self.assertIn("待合并", updated["index"])
            self.assertIn("待合并", updated["pages"][0])
            self.assertIn(updated["pages"][0][:-3],
                          (self.vault / updated["index"]).read_text(encoding="utf-8"))

    def test_unreadable_and_large_walk(self):
        path = self.source / "a.jpg"
        path.touch()

        def fake_walk(root, on_skip, on_directory):
            on_skip(root / "拒绝", "unreadable_directory")
            for i in range(20001):
                yield path, Path(f"照片-{i}.jpg")

        with patch.object(catalog.scan, "iter_files", fake_walk):
            result = self.inventory(self.source)
        self.assertEqual(result["files"], 20001)
        self.assertIn("照片-20000.jpg", self.pages(result))
        self.assertFalse(result["truncated"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["skipped"]["unreadable_directory"], 1)


if __name__ == "__main__":
    unittest.main()
