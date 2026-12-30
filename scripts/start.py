#!/usr/bin/env python3
"""Prepare or recognize one local assistant workspace. Run from a trusted source checkout."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

if sys.version_info < (3, 10):
    print('{"state":"blocked","error":"Python 3.10+ required."}')
    sys.exit(2)

import assistant as app

ROOT = Path(__file__).resolve().parents[1]
WELCOME = "开始使用.html"
VERSION = "0.12.0-rc4"


def run(script, work, *arguments):
    result = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "-X", "utf8", str(script),
         "--workspace", str(work), *arguments],
        stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", cwd=work.parent,
        timeout=45,
    )
    try:
        reply = json.loads(result.stdout)
    except ValueError:
        raise ValueError("内置工具未正常返回，请核对源码是否齐全和 Python 版本。") from None
    if result.returncode or not isinstance(reply, dict):
        raise ValueError("初始化或回读未完成，请保留原件，核对目录、权限和版本。")
    return reply


def source_files():
    files = {}
    for name in app.TOOL_FILES:
        parent = ROOT if name in app.ROOT_FILES else ROOT / "scripts"
        path = app.local(parent, name)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError("源码不全，请重新获取同一提交的完整目录。")
        files[name] = path.read_bytes().replace(b"\r\n", b"\n")
    guide = app.local(ROOT, "assets/" + WELCOME).read_bytes()
    if (files["VERSION"].decode().strip() != VERSION or VERSION.encode() not in guide
            or VERSION.encode() not in files["FIRST_RUN.md"]):
        raise ValueError("代码与说明版本不一致，请重新获取同一提交。")
    return files, guide


def destination(requested):
    if requested is not None:
        if not requested.strip() or not Path(requested).expanduser().is_absolute():
            raise ValueError("指定目录请用完整路径，默认位置可省略参数。")
        target = Path(requested).expanduser()
    else:
        cwd = Path.cwd()
        target = next((part for part in (cwd, *cwd.parents) if (part / app.MARK).exists()),
                      Path.home() / "我的助理")
    target = app.loop.lexical_path(target)
    for part in (target, *target.parents):
        if sys.platform == "darwin" and str(part) in ("/var", "/tmp", "/etc"):
            continue
        if app.scan.is_link(part):
            raise ValueError("工作区路径包含链接，请先确认真实位置。")
    work = target.resolve()
    if (work == Path.home().resolve() or work == work.parent or work.is_relative_to(ROOT)
            or ROOT.is_relative_to(work) or any((p / ".git").exists() for p in (work, *work.parents))):
        raise ValueError("请在源码、Git 和共享目录外使用独立的个人文件夹。")
    if not work.parent.is_dir():
        raise ValueError("上级目录不存在，请核对目标位置。")
    for parent in work.parents:
        if (parent / app.MARK).is_file():
            raise ValueError("上级目录已经是助理工作区，请先确认位置，避免嵌套建库。")
    return work


def existing(work, files):
    """A marker alone is insufficient. No user document or external source is read."""
    if not work.exists() or (work.is_dir() and not any(work.iterdir())):
        return False
    if not work.is_dir() or not app.local(work, app.MARK).is_file():
        raise ValueError("同名位置已有其他文件，未改动。请确认原工作区或另选空目录。")
    # Non-init mode shares the normal marker and protected subpath checks.
    app.workspace(argparse.Namespace(workspace=work, command="resume"))
    if app.local(work, ".writing").exists():
        raise ValueError("检测到未结束的写入，等当前操作结束后再试。")
    tools = app.local(work, ".tools")
    version = app.local(tools, "VERSION")
    if not version.is_file() or version.read_text(encoding="utf-8").strip() != VERSION:
        raise ValueError("旧工作区版本不同或缺少版本信息，未改动。先备份，在副本预览升级。")
    if any(p.name not in files and p.name != "__pycache__" for p in tools.iterdir()):
        raise ValueError("工具目录有额外文件。请先核对来源，未更改或执行旧工具。")
    for name, data in files.items():
        path = app.local(tools, name)
        if not path.is_file() or path.read_bytes().replace(b"\r\n", b"\n") != data:
            raise ValueError("内置工具有改动或缺失，未运行它们。请核对备份，不覆盖。")
    for directory in (".sources", app.VAULT, *(app.VAULT + "/" + d for d in ("事项", "成果", "工作标准", "框架", "主题"))):
        if not app.local(work, directory).is_dir():
            raise ValueError("已有工作区缺少目录，未改动。请核对备份。")
    required = [app.HOME, app.INDEX, "关于我.md", "继续工作.md", "电脑清单.md"]
    required += [f"框架/{name}.md" for name in app.FRAMEWORKS]
    for name in ["AGENTS.md"] + [app.VAULT + "/" + name for name in required]:
        path = app.local(work, name)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError("已有工作区入口缺失或为空，未改动。请先核对备份。")
    return True


def exercise(work, files):
    # A throwaway sibling, never a test project in the user's records.
    agent = work / ".tools/assistant.py"
    run(ROOT / "scripts/assistant.py", work, "init")
    if not existing(work, files):
        raise ValueError("示例工作区不完整。")
    project = ["--project", "虚构自检"]
    for label, relative in (("第一稿", "成果/核对.md"), ("修订稿", "成果/修订.md")):
        previous = run(agent, work, "resume", *project)
        path = work / app.VAULT / relative
        app.put(path, label)
        saved = run(agent, work, "save", *project, "--revision", previous["revision"],
                    "--result", label, "--evidence", "临时自检", "--artifact", relative, "--next", "核对场地")
        if not saved["readback"] or saved["state"] != "saved":
            raise ValueError("临时示例未能保存和回读。")
    latest = run(agent, work, "resume", *project, "--compact")
    if (latest["state"] != "ready" or latest["next_action"] != "核对场地"
            or latest["current_artifact"]["path"] != relative
            or path.read_text(encoding="utf-8") != "修订稿"
            or (work / app.VAULT / "成果/核对.md").read_text(encoding="utf-8") != "第一稿"):
        raise ValueError("临时示例未能接续正确稿件。")


def prepare(args):
    work = destination(args.workspace)
    files, guide = source_files()
    known = existing(work, files)
    state = "reused" if known else "would_create"
    if not args.check:
        with tempfile.TemporaryDirectory(prefix="assistant-check-") as temp:
            exercise(Path(temp).resolve() / "sample", files)
        if not known:
            # Build a fresh workspace next to its destination. No source checkout is needed afterwards.
            with tempfile.TemporaryDirectory(dir=work.parent, prefix=".assistant-new-") as temp:
                new = Path(temp).resolve() / "ready"
                run(ROOT / "scripts/assistant.py", new, "init")
                app.put(new / WELCOME, guide.decode("utf-8"))
                if not existing(new, files) or (new / WELCOME).read_bytes() != guide:
                    raise ValueError("新工作区未能回读，请核对文件权限。")
                if run(new / ".tools/assistant.py", new, "day")["registered"] != 0:
                    raise ValueError("新工作区应为空。")
                if work.exists():
                    # Preserve a pre-existing empty directory and its permissions.
                    if existing(work, files):
                        raise ValueError("目标已经改变，请重新检查。")
                    for item in new.iterdir():
                        dest = app.local(work, item.name)
                        if dest.exists():
                            raise ValueError("检测到同时写入，请先核对目录。")
                        item.rename(dest)
                else:
                    new.rename(work)
            if not existing(work, files):
                raise ValueError("未找到刚创建的工作区，请先核对位置。")
            state = "created"
    welcome = app.local(work, WELCOME)
    homepage = app.local(work, app.VAULT + "/" + app.HOME)
    return dict(state=state, version=VERSION, workspace=str(work),
                start=str(welcome if not known or welcome.is_file() else homepage),
                homepage=str(homepage), assistant=str(work / ".tools/assistant.py"),
                frameworks=list(app.FRAMEWORKS), check_only=args.check,
                sample_check="not_run" if args.check else "passed",
                first_task=None if args.check else app.first_task.after_setup(known),
                next="仅检查，未写入。" if args.check else
                     "给出入口，读 .tools/FIRST_TASK.md。在同一条回复直接做已有任务，或只问一个贴近本人生活的问题。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", help="本人指定的独立工作区绝对路径")
    parser.add_argument("--check", action="store_true", help="仅检查目标，不生成任何文件")
    try:
        result = prepare(parser.parse_args())
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"state": "blocked", "error": str(exc)}, ensure_ascii=False))
        sys.exit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
