"""Exercise the source entry point from an unrelated directory and a fictional home."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


START = Path(__file__).resolve().parents[1] / "scripts" / "start.py"
PRIVATE = "仅限虚构笔记-92714"


class StartTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.cwd = self.root / "任意 目录"
        self.cwd.mkdir()
        self.home = self.root / "虚构用户"
        self.desktop = self.home / "Desktop"
        self.desktop.mkdir(parents=True)
        (self.desktop / "未选择的资料.md").write_text(PRIVATE, encoding="utf-8")
        self.default = self.home / "我的助理"
        self.custom = self.root / "独立 工作区"
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                        PYTHONPATH="", PYTHONNOUSERSITE="1")

    def cli(self, script, *args, fail=False):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(script), *map(str, args)],
            cwd=self.cwd, env=self.env, capture_output=True, encoding="utf-8", timeout=60,
        )
        output = result.stdout + result.stderr
        self.assertNotIn(PRIVATE, output)
        self.assertEqual(result.returncode, 2 if fail else 0, output)
        reply = json.loads(result.stdout)
        self.assertIsInstance(reply, dict)
        self.assertNotIn(PRIVATE, str(reply))  # Also catch escaped JSON strings.
        if fail:
            self.assertTrue(reply["error"])
        return reply

    def start(self, state, workspace=None, check=False):
        args = [] if workspace is None else ["--workspace", workspace]
        if check:
            args.append("--check")
        reply = self.cli(START, *args)
        target = workspace or self.default
        self.assertEqual(reply["state"], state)
        self.assertEqual(reply["check_only"], check)
        self.assertEqual(reply["sample_check"], "not_run" if check else "passed")
        self.assertEqual(Path(reply["workspace"]), target)
        self.assertEqual(Path(reply["start"]), target / "我的知识库/从这里开始.md")
        if check:
            self.assertIsNone(reply["first_task"])
            self.assertIsNone(reply["return_prompt"])
        else:
            prompt = reply["return_prompt"]
            self.assertIn("AGENTS.md", prompt)
            self.assertIn("不要新建", prompt)
            if target == self.default:
                self.assertIn("个人主目录", prompt)
                self.assertNotIn(str(self.home), prompt)
            else:
                self.assertIn(str(target), prompt)
            guide = reply["first_task"]
            self.assertEqual(guide["guide"], ".tools/FIRST_TASK.md")
            self.assertIn("AGENTS.md", reply["next"])
            self.assertIn("plan", guide["external_files"])
            self.assertTrue((target / guide["guide"]).is_file())
            self.assertEqual(guide["when_unspecified"]["mode"],
                             "role" if state == "created" else "return")
            self.assertEqual(Path(reply["homepage"]), target / "我的知识库/从这里开始.md")

    def snapshot(self):
        # Include empty directories, replacements and transient writes to existing folders.
        entries = {}
        for path in self.root.rglob("*"):
            stat = path.lstat()
            if path.is_symlink():
                content = os.readlink(path)
            elif path.is_file():
                content = hashlib.sha256(path.read_bytes()).hexdigest()
            else:
                content = None
            entries[path.relative_to(self.root)] = (stat.st_ino, stat.st_mtime_ns, content)
        return entries

    def rejected(self, target):
        before = self.snapshot()
        for flags in (("--check",), ()):
            with self.subTest(target=target.name, flags=flags):
                self.cli(START, "--workspace", target, *flags, fail=True)
                self.assertEqual(self.snapshot(), before)

    def test_check_leaves_default_and_explicit_destinations_untouched(self):
        before = self.snapshot()
        for target in (None, self.custom):
            with self.subTest(target=target):
                self.start("would_create", target, check=True)
                self.assertEqual(self.snapshot(), before)

    def test_default_is_blank_and_portable(self):
        self.start("created")
        self.assertFalse(list(self.default.rglob("*.html")))
        for name in ("AGENTS.md", ".tools/assistant.py", ".tools/FOLLOW_UP.md", "我的知识库/从这里开始.md"):
            self.assertTrue((self.default / name).is_file(), name)
        vault = self.default / "我的知识库"
        self.assertCountEqual([p.stem for p in (vault / "框架").glob("*.md")],
                              ["推进一个项目", "整理一个主题", "收工复盘"])
        for name in ("事项", "成果"):
            self.assertEqual(list((vault / name).iterdir()), [])
        for name in ("raw", "library.json", "scan-plan.json"):
            self.assertFalse((self.default / ".sources" / name).exists())
        self.default.rename(self.custom)
        day = self.cli(self.custom / ".tools/assistant.py", "--workspace", self.custom, "day")
        self.assertEqual(day["registered"], 0)

    def test_plain_templates_match_installed_pages_and_init_only_restores_missing(self):
        self.start("created")
        source = START.parents[1] / "assets/workspace"
        pages = [p.relative_to(source) for p in source.rglob("*.md")]
        self.assertIn(Path("AGENTS.md"), pages)
        for name in pages:
            self.assertEqual((source / name).read_text(encoding="utf-8"),
                             (self.default / name).read_text(encoding="utf-8"))
        custom = self.default / "我的知识库/框架/推进一个项目.md"
        custom.write_text("我的手写清单", encoding="utf-8")
        missing = "我的知识库/框架/收工复盘.md"
        (self.default / missing).unlink()
        receipt = self.cli(self.default / ".tools/assistant.py", "--workspace", self.default, "init")
        self.assertEqual(receipt["created_pages"], [missing])
        self.assertEqual(custom.read_text(encoding="utf-8"), "我的手写清单")
        self.assertEqual((self.default / missing).read_text(encoding="utf-8"),
                         (source / missing).read_text(encoding="utf-8"))
        self.start("reused")

    def test_reuse_preserves_edits_and_does_not_print_them(self):
        self.start("created", self.custom)
        vault = self.custom / "我的知识库"
        (vault / "从这里开始.md").write_text("# " + PRIVATE, encoding="utf-8")
        (vault / "成果/个人草稿.md").write_text(PRIVATE, encoding="utf-8")
        before = self.snapshot()
        self.start("reused", self.custom)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.default.exists())

    def test_subfolder_reuses_the_open_custom_workspace(self):
        self.custom.mkdir()
        self.start("created", self.custom)
        self.cwd = self.custom / "我的知识库" / "成果"
        before = self.snapshot()
        reply = self.cli(START)
        self.assertEqual(reply["state"], "reused")
        self.assertEqual(Path(reply["workspace"]), self.custom)
        self.assertFalse(self.default.exists())
        self.assertEqual(before, self.snapshot())

    def test_no_automatic_read_of_unselected_desktop_file(self):
        # Observe file opens even if the contents are never printed or saved.
        (self.cwd / "sitecustomize.py").write_text(
            """import os, sys
from pathlib import Path
log = Path(__file__).with_name("reads.txt")
log.touch()
def observe(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)):
        if os.path.basename(os.fsdecode(args[0])) == "未选择的资料.md":
            log.write_text("opened")
sys.addaudithook(observe)
""", encoding="utf-8")
        self.env["PYTHONPATH"] = str(self.cwd)
        self.start("would_create", check=True)
        self.start("created")
        self.start("reused")
        self.assertEqual((self.cwd / "reads.txt").read_bytes(), b"")

    def test_unrecognized_folder_and_git_descendants_are_rejected(self):
        self.rejected(self.desktop)
        for name in ("仓库", "工作树"):
            root = self.home / name
            root.mkdir()
            if name == "仓库":
                (root / ".git").mkdir()
            else:
                (root / ".git").write_text("gitdir: ../仓库/.git", encoding="utf-8")
            (root / "子目录").mkdir()
            self.rejected(root / "子目录" / "我的助理")

    def test_missing_modified_and_older_tools_are_never_run_or_repaired(self):
        self.start("created", self.custom)
        script = self.custom / ".tools/assistant.py"
        original = script.read_bytes()
        script.unlink()
        self.rejected(self.custom)
        script.write_text("from pathlib import Path\nPath(__file__).with_suffix('.ran').touch()\n",
                          encoding="utf-8")
        self.rejected(self.custom)
        self.assertFalse(script.with_suffix(".ran").exists())
        script.write_bytes(original)
        (script.parent / "VERSION").write_text("0.1.0\n", encoding="utf-8")
        self.rejected(self.custom)

    def test_unfinished_write_is_left_alone(self):
        self.start("created", self.custom)
        (self.custom / ".writing").mkdir()
        self.rejected(self.custom)
        self.cli(self.custom / ".tools/assistant.py", "--workspace", self.custom, "init", fail=True)
        self.assertTrue((self.custom / ".writing").is_dir())

    def test_interrupted_writer_releases_lock_without_directory_cleanup(self):
        self.start("created", self.custom)
        tools = self.custom / ".tools"
        marker = self.custom / ".assistant-home"
        original = marker.read_bytes()
        holder = """
import sys
from pathlib import Path
import assistant
with assistant.writer_lock(Path(sys.argv[1])):
    print("ready", flush=True)
    sys.stdin.readline()
"""
        with subprocess.Popen([sys.executable, "-B", "-c", holder, str(self.custom)],
                              cwd=tools, env=self.env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE) as process:
            try:
                self.assertEqual(process.stdout.readline().strip(), b"ready")
                self.rejected(self.custom)
                args = (tools / "assistant.py", "--workspace", self.custom)
                self.cli(*args, "resume", "--project", "只读")
                blocked = self.cli(*args, "init", fail=True)
                self.assertIn("另一次写入", blocked["error"])
            finally:
                process.kill()
        self.cli(*args, "init")
        self.start("reused", self.custom, check=True)
        self.assertFalse((self.custom / ".writing").exists())
        self.assertEqual(marker.read_bytes(), original)

    def test_permission_denied_keeps_destination_and_retry_uses_it(self):
        self.custom.mkdir()
        hook = self.cwd / "sitecustomize.py"
        hook.write_text("""
import sys
def deny(event, args):
    if event == "tempfile.mkdtemp" and ".assistant-new-" in str(args[0]):
        raise PermissionError("denied")
sys.addaudithook(deny)
""", encoding="utf-8")
        self.env["PYTHONPATH"] = str(self.cwd)
        blocked = self.cli(START, "--workspace", self.custom, fail=True)
        self.assertEqual(blocked["code"], "access_denied")
        self.assertFalse(self.default.exists())
        self.assertEqual(list(self.custom.iterdir()), [])
        self.env["PYTHONPATH"] = ""
        self.start("created", self.custom)

    def test_only_selected_empty_folder_needs_to_be_writable(self):
        self.custom.mkdir()
        (self.cwd / "sitecustomize.py").write_text("""
import os, sys
def enforce_scope(event, args):
    if event == "tempfile.mkdtemp" and ".assistant-new-" in str(args[0]):
        if not os.path.samefile(os.path.dirname(args[0]), os.environ["SELECTED"]):
            raise PermissionError("outside selected folder")
sys.addaudithook(enforce_scope)
""", encoding="utf-8")
        self.env.update(PYTHONPATH=str(self.cwd), SELECTED=str(self.custom))
        self.start("created", self.custom)
        self.start("reused", self.custom)
        self.assertFalse(list(self.custom.glob(".assistant-new-*")))

    def test_blocked_staging_cleanup_does_not_hide_verified_setup(self):
        self.custom.mkdir()
        (self.cwd / "sitecustomize.py").write_text("""
import sys
def deny_cleanup(event, args):
    if event == "os.rmdir" and ".assistant-new-" in str(args[0]):
        raise PermissionError(1, "no rmdir", str(args[0]))
sys.addaudithook(deny_cleanup)
""", encoding="utf-8")
        self.env["PYTHONPATH"] = str(self.cwd)
        reply = self.cli(START, "--workspace", self.custom)
        self.assertEqual(reply["state"], "created")
        self.assertTrue(reply["staging_cleanup_pending"])
        self.start("reused", self.custom, check=True)

    def test_links_are_rejected_even_if_the_tool_bytes_match(self):
        self.start("created", self.custom)
        try:
            self.default.symlink_to(self.custom, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symlink creation unavailable: {exc}")
        self.rejected(self.default)
        raw = self.custom / ".sources/raw"
        raw.symlink_to(self.desktop, target_is_directory=True)
        self.rejected(self.custom)
        raw.unlink()
        script = self.custom / ".tools/assistant.py"
        original = self.root / "original.py"
        script.rename(original)
        script.symlink_to(original)
        self.rejected(self.custom)
