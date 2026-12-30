"""Test the public cmd entry on Windows. No host login or user files required."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = "obsidian-ai-project-management"


class WindowsPackagingTests(unittest.TestCase):
    def test_powershell_51_encoding_and_entry(self):
        for script in (ROOT / "scripts").glob("*.ps1"):
            self.assertTrue(script.read_bytes().startswith(b"\xef\xbb\xbf"), script)
        entry = (ROOT / "setup-windows.cmd").read_text(encoding="ascii")
        self.assertIn("powershell.exe", entry)
        self.assertIn("setup-windows.ps1", entry)
        self.assertIn(r".tools\FIRST_RUN.md", (ROOT / "WINDOWS_SETUP_PROMPT.md").read_text(encoding="utf-8"))


@unittest.skipUnless(os.name == "nt", "requires Windows PowerShell and cmd.exe")
class WindowsSetupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.home = self.root / "新 用户"
        self.home.mkdir()
        self.work = self.home / "我的助理"
        self.codex = self.home / ".codex"
        self.claude = self.home / ".claude"
        self.skill = self.home / ".agents" / "skills" / SKILL
        self.env = dict(os.environ, USERPROFILE=str(self.home), HOME=str(self.home),
                        PYTHONPATH="", CODEX_HOME=str(self.codex), CLAUDE_CONFIG_DIR=str(self.claude))
        self.env.pop("PYTHONUTF8", None)
        self.source = ROOT

    def setup_cmd(self, *args, fail=False):
        result = subprocess.run(
            [os.environ["COMSPEC"], "/d", "/c", "setup-windows.cmd", *args],
            cwd=self.source, env=self.env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=90,
        )
        log = (result.stdout + result.stderr).decode("utf-8", "replace")
        self.assertEqual(result.returncode == 0, not fail, log)
        self.assertEqual("Windows setup complete" in log, not fail, log)
        return log

    def assistant(self, *args):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", self.work / ".tools" / "assistant.py",
             "--workspace", self.work, *args],
            cwd=self.root, env=self.env, capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_windows_powershell_can_read_first_chat_guides_by_default(self):
        probe = """
        $ErrorActionPreference = 'Stop'
        foreach ($name in 'AGENTS.md','START.md','FIRST_TASK.md','FIRST_RUN.md','FOLLOW_UP.md',
                 'WINDOWS_SETUP_PROMPT.md','assets/workspace/AGENTS.md') {
            $path = (Resolve-Path -LiteralPath $name).Path
            $text = Get-Content -LiteralPath $path -Raw
            if ($text -cne [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)) {
                throw "Guide decoding mismatch: $name"
            }
        }
        """
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", probe],
                       cwd=self.source, env=self.env, check=True, timeout=30)

    def test_codex_python_exe_only_reopen_and_resume(self):
        # A ZIP-like source path, no Git metadata or py launcher, no CI UTF-8 override.
        self.source = self.root / "解压 目录"
        shutil.copytree(ROOT, self.source, ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", ".env*"))
        (self.source / ".env").write_text("ignored", encoding="utf-8")
        system = Path(os.environ["SystemRoot"]) / "System32"
        self.env["PATH"] = os.pathsep.join(map(str, (
            Path(sys.executable).parent, system, system / "WindowsPowerShell" / "v1.0",
        )))
        self.codex.mkdir()
        self.setup_cmd("-AgentHost", "auto", "-InstallSkill")
        for name in ("SKILL.md", "scripts/assistant.py", "FIRST_RUN.md"):
            self.assertEqual((self.skill / name).read_bytes(), (ROOT / name).read_bytes())
        self.assertFalse((self.skill / ".env").exists())
        self.assertTrue((self.work / ".tools" / "FIRST_RUN.md").is_file())
        self.assertTrue((self.work / "AGENTS.md").is_file())
        vault = self.work / "我的知识库"
        start = vault / "从这里开始.md"
        self.assertIn("这次想做完什么", start.read_text(encoding="utf-8"))
        start.write_text("# 手写首页", encoding="utf-8")
        source = self.root / "虚构资料"
        source.mkdir()
        note = source / "安排.md"
        note.write_text("青苔约拍改到南门集合", encoding="utf-8")
        plan = self.assistant("plan", "--source", source, "--project", "青苔约拍")
        self.assertEqual(plan["counts"]["selected"], 1)
        self.assertFalse(plan["scope_confirmed"])
        built = self.assistant("build", "--confirm", plan["confirm"])
        self.assertFalse(built["partial"])
        self.assertEqual(built["counts"]["imported"], 1)
        read = self.assistant("resume", "--project", "青苔约拍")
        self.assertEqual(Path(read["hits"][0]["source"]), note)
        draft = vault / "成果" / "通知.md"
        draft.write_text("南门集合", encoding="utf-8")
        saved = self.assistant(
            "save", "--project", "青苔约拍", "--artifact", "成果/通知.md",
            "--result", "南门集合", "--next", "确认雨天方案", "--evidence", "虚构安排",
            "--ref", read["hits"][0]["ref"], "--revision", read["revision"],
        )
        self.assertTrue(saved["readback"])
        self.assertIn("Reused existing skill", self.setup_cmd("-AgentHost", "auto", "-InstallSkill"))
        self.assertEqual(start.read_text(encoding="utf-8"), "# 手写首页")
        self.assertEqual(draft.read_text(encoding="utf-8"), "南门集合")
        self.assertEqual(note.read_text(encoding="utf-8"), "青苔约拍改到南门集合")
        resumed = self.assistant("resume", "--project", "青苔约拍")
        self.assertIn("南门集合", resumed["handoff"])
        self.assertIn("确认雨天方案", resumed["handoff"])
        self.assertFalse(resumed["requires_review"] or resumed["task_conflicts"])

    def test_no_host_both_hosts_then_explicit_claude_and_safe_replacement(self):
        self.setup_cmd("-AgentHost", "auto", "-InstallSkill")
        self.assertTrue((self.work / ".assistant-home").exists())
        self.assertFalse(self.skill.exists())
        self.codex.mkdir()
        self.claude.mkdir()
        target = self.claude / "skills" / SKILL
        self.setup_cmd("-AgentHost", "auto", "-InstallSkill")
        self.assertFalse(target.exists() or self.skill.exists())
        args = ("-AgentHost", "claude", "-InstallSkill")
        self.setup_cmd(*args)
        skill = target / "SKILL.md"
        skill.write_text("custom", encoding="utf-8")
        self.setup_cmd(*args, fail=True)
        self.assertEqual(skill.read_text(encoding="utf-8"), "custom")
        self.setup_cmd(*args, "-ReplaceSkill")
        backup, = (target.parent / f".{SKILL}.backups").iterdir()
        self.assertEqual((backup / "SKILL.md").read_text(encoding="utf-8"), "custom")
        self.assertEqual(skill.read_bytes(), (ROOT / "SKILL.md").read_bytes())

    def test_refuse_unmarked_foreign_incomplete_and_modified_tools(self):
        self.work = self.home / "工作 区"
        args = ("-AgentHost", "none", "-Workspace", str(self.work))
        self.work.mkdir()
        original = self.work / "已有记录.md"
        original.write_text("preserve", encoding="utf-8")
        self.setup_cmd(*args, fail=True)
        self.assertEqual(list(self.work.iterdir()), [original])
        marker = self.work / ".assistant-home"
        marker.write_text("unrecognized", encoding="utf-8")
        self.setup_cmd(*args, fail=True)
        self.assertEqual(original.read_text(encoding="utf-8"), "preserve")
        self.work = self.home / "我的助理"
        self.setup_cmd("-AgentHost", "none")
        tool = self.work / ".tools" / "assistant.py"
        tool.unlink()
        self.setup_cmd("-AgentHost", "none")
        self.assertEqual(tool.read_bytes(), (ROOT / "scripts/assistant.py").read_bytes())
        tool.write_text("preserve", encoding="utf-8")
        self.setup_cmd("-AgentHost", "none", fail=True)
        self.assertEqual(tool.read_text(encoding="utf-8"), "preserve")

    def test_missing_interpreter_fails_before_creating_workspace(self):
        system = Path(os.environ["SystemRoot"]) / "System32"
        self.env["PATH"] = str(system / "WindowsPowerShell" / "v1.0")
        self.assertIn("3.10", self.setup_cmd("-AgentHost", "none", fail=True))
        self.assertFalse(self.work.exists())
