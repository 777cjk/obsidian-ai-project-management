#!/usr/bin/env python3
"""Build a private Obsidian workspace. No network, daemon, credentials or shell."""

from __future__ import annotations

import argparse
import errno
import json
import os
import re
import sys
import tempfile
import urllib.parse
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import auto_library
import catalog
import first_task
import follow_up
import personal
import daily_choice
import reflection
import continuity
import creative_recall
import ingest_bridge
import vault_reader
import knowledge_loop as loop
import profile_scan as scan
import today
import wechat_exports

MARK = ".assistant-home"
IDENTITY = "obsidian-ai-project-management/private-vault/1"
VAULT = "我的知识库"
INDEX = "资料地图.md"
HOME = "从这里开始.md"
STAMP = ("mtime_ns", "size_bytes", "st_dev", "st_ino")
MATCH_PAGE_SIZE = 5
OLD_TOOL_FILES = (
    "assistant.py", "profile_scan.py", "knowledge_loop.py", "ingest_bridge.py",
    "vault_reader.py", "continuity.py", "creative_recall.py", "local_bge.py", "today.py",
    "wechat_exports.py", "FIRST_RUN.md", "VERSION",
)
RC1_FILES = (*OLD_TOOL_FILES, "catalog.py")
RC2_FILES = (*RC1_FILES, "personal.py", "daily_choice.py", "reflection.py")
RC4_FILES = (*RC2_FILES, "first_task.py", first_task.GUIDE)
RC5_FILES = (*RC4_FILES, "follow_up.py", follow_up.GUIDE)
FRAMEWORKS = ("推进一个项目", "整理一个主题", "收工复盘")
# Only these public defaults are portable. Never copy an edited private workspace.
PAGES = ("AGENTS.md", *(f"{VAULT}/{name}" for name in (
    HOME, "关于我.md", INDEX, "电脑清单.md", "继续工作.md",
    *(f"框架/{name}.md" for name in FRAMEWORKS),
)))
RC6_FILES = (*RC5_FILES, *("workspace/" + page for page in PAGES))
TOOL_FILES = (*RC6_FILES, "auto_library.py")
ROOT_FILES = ("FIRST_RUN.md", "VERSION", first_task.GUIDE, follow_up.GUIDE)
ARTIFACT_LINK = re.compile(r"^\[打开这版成果\]\(\.\./([^)]+)\)(?: · ([0-9a-f]{12})\b)?", re.M)


class SaveRejected(ValueError):
    """A failed precondition, distinct from an I/O error after writing."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def clean(text, limit=240):
    """Keep imported text inert, including embeds, links, HTML, and task boxes."""
    text = " ".join(str(text).split())
    if scan.SECRET_LINE_RE.search(text):
        return "（已省略敏感内容）"
    return re.sub(r"([\\\[\]<>!|#*^~_\x60])", r"\\\1", text[:limit])


def local(base, relative):
    part = Path(relative)
    if part.is_absolute() or ".." in part.parts or part.drive:
        raise ValueError("只能引用工作区内相对路径")
    target = base
    for piece in part.parts:
        target /= piece
        if scan.is_link(target):
            raise ValueError("请使用真实目录，不能通过链接写入")
    if not target.resolve().is_relative_to(base):
        raise ValueError("路径离开工作区")
    return target


def put(path, value):
    data = value.encode("utf-8")
    if not path.is_file() or path.read_bytes() != data:
        loop.atomic_write(path, data)
    if path.read_bytes() != data:
        raise ValueError("读回不一致，请检查磁盘和文件权限")


def workspace(args):
    if scan.is_link(loop.lexical_path(args.workspace)):
        raise ValueError("工作区不能是链接")
    base = loop.resolve_workspace(args.workspace)
    origin = Path(__file__).resolve().parent
    embedded = origin.name == ".tools" and origin.parent == base and (base / MARK).is_file()
    if any((p / ".git").exists() for p in (base, *base.parents)) or (
        not embedded and base.is_relative_to(origin.parent)
    ):
        raise ValueError("私人库放到仓库以外，建议使用用户目录下的「我的助理」")
    flag = local(base, MARK)
    if not flag.is_file():
        if args.command != "init":
            raise ValueError("先 init 创建空白工作区")
        if base.exists() and any(base.iterdir()):
            raise ValueError("已有文件，改用一个空白目录，保留旧库")
        loop.ensure_private_dir(base)
        # Never replace the inode another process may already have locked.
        fd = os.open(flag, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(IDENTITY.encode("utf-8"))
    if flag.read_text(encoding="utf-8") != IDENTITY:
        raise ValueError("工作区标记不匹配")
    vault = local(base, VAULT)
    stage = local(base, ".sources")
    for part in (
        "raw",
        "candidates",
        "profile",
        "knowledge",
        "receipts",
        "manifest.json",
        "scan-plan.json",
    ):
        local(stage, part)
    return base, vault, stage


@contextmanager
def writer_lock(base):
    """Release on process exit, even when the host forbids deleting directories."""
    if local(base, ".writing").exists():
        raise ValueError("检测到旧版写入标记。请先只读核对进度，不要删除标记或重复保存。")
    with local(base, MARK).open("rb") as marker:
        try:
            if os.name == "nt":
                import msvcrt
                # Windows locks also affect reads. Lock one byte beyond the
                # entire marker and its read buffer without extending the file.
                marker.seek(1 << 20)
                msvcrt.locking(marker.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(marker, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EACCES, errno.EDEADLK):
                raise ValueError("另一次写入尚未结束。请等它结束后重新核对进度。") from exc
            raise
        yield


def return_prompt(base, project=None):
    """A local handoff for a fresh chat that opens outside this workspace."""
    where = ("我个人主目录里的「我的助理」" if base == Path.home().resolve() / "我的助理"
             else f"这个文件夹「{base}」")
    task = f"继续「{project}」" if project else "接着上次的事做"
    return f"请打开{where}，先读里面的 AGENTS.md，{task}。找不到就先问我，不要新建。"


def tool_source(name):
    src = Path(__file__).resolve().parent
    if src.name == ".tools":
        return local(src, name)
    if name.startswith("workspace/"):
        return local(src.parent, "assets/" + name)
    return local(src.parent if name in ROOT_FILES else src, name)


def install_tools(tools):
    files = {}
    for name in TOOL_FILES:
        origin = tool_source(name)
        target = local(tools, name)
        files[target] = origin.read_bytes()
        if target.exists() and target.read_bytes() != files[target]:
            raise ValueError("工具版本不同，已保留原件。请先在工作区副本上验证 upgrade。")
    for target, data in files.items():
        if not target.exists():
            loop.atomic_write(target, data)
        if target.read_bytes() != data:
            raise ValueError("工具写入后核对失败，请保留原工作区")


def upgrade(args, base, vault, stage):
    """Upgrade known unmodified toolsets. Retain all previous files."""
    expected = {
        "assistant.py": "06cf8fdee1c758c5b4a7eb4ddb47e925a7485288b06d5d9d3f8ff904389c7841",
        "knowledge_loop.py": "ad4493280d3eb934957142b9b6fc474a51eacc9e28c72c495d851a57866fb124",
        "profile_scan.py": "edbb6529db39e51047315e4c4f039344d42cb9bbf3cefabd109c60b3d08ba415",
        "FIRST_RUN.md": "2b1d9ed68752ad8e678bc2a0e278687831e5d5f771b2f5cc1a49cc4c08174a32",
        "VERSION": "97a5d6e540a6120d09c39ddb667e0e8e2bac7fcc2ffef813b82e08fd60365bce",
    }
    tools = local(base, ".tools")
    old = read_note(local(tools, "VERSION")).strip()
    target = "0.12.0-rc12"
    if old in ("0.7.0", "0.7.1", "0.8.0", "0.8.1", "0.8.2", "0.9.0"):
        expected = {
            "assistant.py": "5e6addc1f5f55d879e37874c37a800cfcce7cfd0e0dc330cfbec4a34d912bb54",
            "profile_scan.py": "e3c43aea9e170f8a211c12947dc5fb888decae46ec04627441b133ca17d0c76b",
            "knowledge_loop.py": "2acb973db608e1bd12f921fe7eb1ddea2f57138b8a0c411ceb47175b080341bd",
            "ingest_bridge.py": "430a7476dae760eb9d879647912b84649e2e322e9f9934766b12109be587724d",
            # Both published 0.7.0 revisions, before and after the Windows path fix.
            "vault_reader.py": ("b03afa430dcd947fc6a17ad7dc9e39ea991a8d401a0a1a16719bcb1861f7d4d0",
                                "5fd5fbbcda5bb903c44f15ff2a13e603f955733044618696e048995e389883df"),
            "continuity.py": "721557b55e7ee45802099e6088cdf75f9e31058fdaf4b14a04240c89194ec024",
            "FIRST_RUN.md": "f24be8df4277c4f85e8249734bc97c768b47ce863ecf9182f08094cde5bab673",
            "VERSION": "967d9afb101346667166f2e76e81910bc190488d7d41d50ca0072e9d92f00e32",
        }
        if old == "0.7.1":
            expected.update({
                "assistant.py": "7fe306c911e95b0563b59fad9331610d529a822df90205b2e0cab9a828996955",
                "vault_reader.py": "5fd5fbbcda5bb903c44f15ff2a13e603f955733044618696e048995e389883df",
                "FIRST_RUN.md": "aa7c419f2350c24cbcd0865c666740b34d121a6a5ad8b32ba753c466c639f324",
                "VERSION": "902311c7bb38fa1658ff403def6158ee7378fe9d6e2e284fa1c38735c31bd30b",
            })
        if old in ("0.8.0", "0.8.1", "0.8.2", "0.9.0"):
            expected.update({
                "assistant.py": "e68f57a0504a7b1f18aa45e0f73e0c8e3b4f5df26bebe587a242d42e9a49c199",
                "vault_reader.py": "5fd5fbbcda5bb903c44f15ff2a13e603f955733044618696e048995e389883df",
                "creative_recall.py": "6c3dad78b9a2c7c93241ec4e9dea49e6b159243f478ebde7d2b9f6c505e729fb",
                "local_bge.py": "4a8f75d6b39e1a903f970c8ece8a121be30fca3e54aa2b3a180993df1c20f6ef",
                "FIRST_RUN.md": "e57a68e5e66ef498885b07542e186b4bcd68ac01240fa187c018a0d9f6d9cc01",
                "VERSION": "a66780da23103beaf12432b418508966b31a2a3a787f9468a5b6cdaa8667c1ef",
            })
        if old == "0.8.1":
            expected.update({
                "assistant.py": "451657607859a42023b42ae8446a23a38f418628e87d9674c971475ac64baea4",
                "creative_recall.py": "a3bf05a07c92e220b1bcda095a1cc90f5161e055bd329119cd27303ba969669a",
                "FIRST_RUN.md": "f0b92abc24b9bd8c64ade1da46cabf1e13c441a4d7e3f4a9a9cfad1d93f8c488",
                "VERSION": "aaf6721dc37c40b4233accfc081f25776ff3bd1d2a4b9d5cea760d1c2cf86665",
            })
        if old == "0.8.2":
            expected.update({
                "assistant.py": "34753ffed13531982ee83056ef587d0f5bcdd611d64c91d1e61bdcaee03fd873",
                "creative_recall.py": "8e8f5bf93305b4bc61ab1beb7adc850fa6840c7f146ebb3130fdd66e3c279e74",
                "FIRST_RUN.md": "8ef1dc6dac12f7097bc47edff264401a309814e386b95e95ea95ab9f1077387e",
                "VERSION": "ceb9b2c03afb769df3b1e518520c4e1798e9a3313a1c5ffffcb054fef5d6d6fb",
            })
        if old == "0.9.0":
            expected.update({
                "assistant.py": "31119ccc8f28c4fbb9873b0f1f60dbc3c4b8b8f518a12128823502ad4ea1e53d",
                "creative_recall.py": "8e8f5bf93305b4bc61ab1beb7adc850fa6840c7f146ebb3130fdd66e3c279e74",
                "today.py": "2ba9bd1741e30b0085c1ca78f9b52470234b4d387779396fa9c5fc6372a3dd67",
                "FIRST_RUN.md": "df4c9a5f7cf4ab400c450dd26098d4dd29c4fc30f62c80616b5c0a282fa5add2",
                "VERSION": "9d8c94f1ad3ea96b1e2ac4914fda4cb93c76b4a3e0d8cc6dd8976d6c0b227d15",
            })
    elif old in ("0.10.0", "0.11.0", "0.12.0-rc1", "0.12.0-rc2", "0.12.0-rc3", "0.12.0-rc4", "0.12.0-rc5", "0.12.0-rc6", "0.12.0-rc7", "0.12.0-rc8", "0.12.0-rc9", "0.12.0-rc10", "0.12.0-rc11"):
        # Three distinct embedded bundles shipped with the same VERSION.
        # Match the complete LF-normalized set, never a mix of individual builds.
        versions = {"0.12.0-rc1": RC1_FILES, "0.12.0-rc2": RC2_FILES, "0.12.0-rc3": RC2_FILES,
                    "0.12.0-rc4": RC4_FILES, "0.12.0-rc5": RC5_FILES, "0.12.0-rc6": RC6_FILES,
                    "0.12.0-rc7": RC6_FILES, "0.12.0-rc8": RC6_FILES, "0.12.0-rc9": RC6_FILES,
                    "0.12.0-rc10": RC6_FILES, "0.12.0-rc11": TOOL_FILES}
        expected = {name: loop.digest_bytes(local(tools, name).read_bytes().replace(b"\r\n", b"\n"))
                    for name in versions.get(old, OLD_TOOL_FILES)}
        known = {
            "86ae26b7050ca3631675b93a3b60ba8aa8f830e3de5b2a1fb1eefb79fbc3f81a",  # 501c228
            "182845171fedc859aeb4e8d84cf5156094d324e4ef567c82c63c108f03ce8aeb",  # 69d64ad
            "7fa3013ef8fcc85243f3daa11f89c0a2a86c4910ee5320a0176293cc8566740b",  # 5865817..bbfb889
        } if old == "0.10.0" else {
            "699b3338b818bbbe2472a25437fa6958878a6baaf7f6ada456752ff849c4fb9b",  # 8a90be7
            "a7426afe65ac40d0f3a417a0834b1ac218bbe73a96891d3b515276ae76308739",  # 同名修订
        }
        if old == "0.12.0-rc1":
            known = {"f8041b47b5d2edcfb9db4704ab1d41f142043885a9bad0358140d26e5e16374a",
                     "949e691fa634ba73e99bf18a84506a152bade4a9c73c557968732d4c21c8615e"}
        elif old == "0.12.0-rc2":
            known = {"ba8563d4e5802b7272399e624f7f6c2e8b17e5d1c74ab3f0e65d6149c124eea5"}
        elif old == "0.12.0-rc3":
            known = {"d172d2b2f55d6cbf396b9147a4b3d8b18f144676c997711139bef96d5f3ad7c2"}
        elif old == "0.12.0-rc4":
            known = {"97d386f99ca0bf3de91e46f1b23cad3f4c49f67a71df8064b19bf906350b51a1"}
        elif old == "0.12.0-rc5":
            known = {"1cf7ffc186b33b25d371b33836a1e0fbf8027d6814c6dd27e1e544288c6da9d9"}
        elif old == "0.12.0-rc6":
            known = {"044ba80d674c45e615ffecae551c10b36b71f196c1fff5d01971ff2ce000c880"}
        elif old == "0.12.0-rc7":
            known = {"8f07a18af9c13d78d7a6358b1246aad8dd5e8b088cd2a6631796389fdf7bef08"}
        elif old == "0.12.0-rc8":
            known = {"1f0eaf818da620bdcd4f786c7d1bc3b73b53b353df32c1f9b8f84008dd9f497f"}
        elif old == "0.12.0-rc9":
            known = {"e60f24f57f45b304fc1ad60fd170c6a3a3d74def75cfdf3ddbc147f9b83e182a"}
        elif old == "0.12.0-rc10":
            known = {"9feea882b6fe9d7ab8f0267ead8c4ba54f605d8c47a8f947815e3e2d99bf27e3"}
        elif old == "0.12.0-rc11":
            known = {"7c03f3758e160b207abc1241b8718337fdadbf4cdfc8626ef408f80447428b86"}
        if continuity.fingerprint(expected) not in known:
            raise ValueError(f"工具不是已核对的原版 {old}，已保留原件")
    elif old != "0.6.0":
        raise ValueError("仅支持原版 0.6.0、0.7.0、0.7.1、0.8.0、0.8.1、0.8.2、0.9.0、0.10.0、0.11.0、0.12.0-rc1、0.12.0-rc2、0.12.0-rc3、0.12.0-rc4、0.12.0-rc5、0.12.0-rc6、0.12.0-rc7、0.12.0-rc8、0.12.0-rc9、0.12.0-rc10 或 0.12.0-rc11，请核对工作区版本")
    backup = local(base, ".tools-before-" + target)
    if not tools.is_dir() or not vault.is_dir() or not stage.is_dir() or backup.exists():
        raise ValueError("请检查旧版工作区和已有备份，不重复操作")
    # rc6 introduced nested Markdown sources. Only accept the known tree.
    allowed = {Path(name) for name in expected}
    folders = {folder for path in allowed for folder in path.parents}
    if any(entry.relative_to(tools) not in allowed and entry.relative_to(tools) not in folders
           and entry.name != "__pycache__"
           for folder in folders for entry in local(tools, folder).iterdir()):
        raise ValueError("旧工具目录包含额外文件，请单独核对，不覆盖")
    for name, digest in expected.items():
        data = local(tools, name).read_bytes()
        allowed = (digest,) if isinstance(digest, str) else digest
        if loop.digest_bytes(data.replace(b"\r\n", b"\n")) not in allowed:
            raise ValueError(f"工具不是未修改的 v{old}，保留当前版本")
    missing = []
    for page in PAGES:
        existing = local(base, page)
        if not existing.exists():
            missing.append(page)
        elif not existing.is_file() or not existing.stat().st_size:
            raise ValueError("入口有同名目录或空文件，先核对，未改动工具和笔记。")
    if not args.confirm:
        return {"preview": True, "old": old, "proposed": target, "backup": str(backup),
                "missing_pages": missing}
    with tempfile.TemporaryDirectory(dir=base) as temp:
        staged = Path(temp) / "tools"
        loop.ensure_private_dir(staged)
        install_tools(staged)
        if read_note(staged / "VERSION").strip() != target:
            raise ValueError("待安装工具版本不符，未替换原件")
        tools.rename(backup)
        try:
            staged.rename(tools)
        except OSError:
            backup.rename(tools)
            raise
    # The old .tools remains backed up. Report any incomplete page setup separately.
    try:
        created = fill_pages(base, vault, stage, tools)
    except (ValueError, OSError) as exc:
        raise ValueError(f"工具已更新，补齐入口未完成。保留备份，核对后只重试 init。{exc}") from exc
    return {"preview": False, "version": read_note(tools / "VERSION").strip(),
            "backup": str(backup), "created_pages": created}


def folder_preview(base):
    """List just the eligible top-level folder names. No recursion or file bodies."""
    home = Path.home().resolve(strict=True)
    entries, skipped = [], defaultdict(int)
    for path in sorted(home.iterdir(), key=lambda p: p.name.casefold()):
        name = path.name.casefold()
        if name.startswith(".") or name in scan.DENY_DIRECTORY_NAMES or name in {
            "applications", "public", "应用程序", "公共", "program files", "windows", "system volume information",
        } or scan.denied_path(path, home)[0]:
            skipped["excluded"] += 1
            continue
        try:
            if scan.is_link(path):
                skipped["link"] += 1
                continue
            if not path.is_dir():
                continue
            if path == base or (path / MARK).exists() or catalog.is_mount(path) or (path / "scripts/profile_scan.py").is_file():
                skipped["workspace"] += 1
                continue
            stat = path.stat()
            entries.append((path.name, stat.st_dev, stat.st_ino))
        except OSError:
            skipped["unavailable"] += 1
    return {"folders": [item[0] for item in entries], "skipped": dict(skipped),
            "confirm": continuity.fingerprint([str(home), str(base), entries])[:24] if entries else None,
            "next": "只列了主目录第一层。本人确认列出的全部目录后才可用 catalog --personal 编号。部分同意请逐个指定 --source。"}


def inventory(args, base, vault, stage):
    if args.personal is not None:
        if args.common or args.source:
            raise ValueError("请单独确认个人目录，其他位置另行列出并授权")
        preview = folder_preview(base)
        if args.personal != preview["confirm"]:
            raise ValueError("可用目录或范围编号已变化，请重新用 folders 确认")
        args.source = [str(Path.home().resolve() / name) for name in preview["folders"]]
    return catalog.run(args, base, vault, stage, local=local, clean=clean, put=put,
                       publish_generated=publish_generated)


def fill_pages(base, vault, stage, tools):
    """Copy only missing pages from the fixed set, preserving the user's Markdown."""
    for folder in (
        vault,
        stage,
        local(vault, "事项"),
        local(vault, "成果"),
        local(vault, "工作标准"),
        local(vault, "主题"),
        local(vault, "框架"),
    ):
        if not folder.exists():
            loop.ensure_private_dir(folder)
    created = []
    for page in PAGES:
        path = local(base, page)
        if path.exists():
            continue
        text = local(tools, "workspace/" + page).read_text(encoding="utf-8")
        put(path, text)
        if path.name in (INDEX, "继续工作.md", "电脑清单.md"):
            put(local(stage, path.name + ".sha256"), loop.digest_text(text))
        created.append(page)
    return created


def initialize(base, vault, stage):
    tools = local(base, ".tools")
    if not tools.exists():
        loop.ensure_private_dir(tools)
    install_tools(tools)
    created = fill_pages(base, vault, stage, tools)
    return {
        "workspace": str(base), "frameworks": list(FRAMEWORKS), "created_pages": created,
        "vault": str(vault),
        "start": str(vault / HOME),
        "readback": (vault / HOME).read_text(encoding="utf-8").partition("\n")[0],
    }


def current(stage):
    catalog = local(stage, "library.json")
    return scan.read_json(catalog) if catalog.is_file() else {}


def links(stage):
    path = local(stage, "connections.json")
    return scan.read_json(path) if path.exists() else {}


def canonical(stage, project):
    key(project)
    return next((name for name, cfg in links(stage).items() if project in cfg["alias"]), project)


def bind(args, base, vault, stage):
    """Only store local pointers. Never write into the linked vault."""
    cfgs = links(stage)
    project = args.project
    key(project)
    if not args.confirm or canonical(stage, project) != project:
        raise ValueError("请核对项目全名与只读范围，使用全名并加 --confirm")
    if args.unlink:
        if args.card or args.legacy or args.profile or args.alias or project not in cfgs:
            raise ValueError("请单独指定需要解除关联的已登记项目")
        del cfgs[project]
        reply = {"project": project, "linked": False}
    else:
        if not (args.card or args.legacy or args.profile or args.alias):
            raise ValueError("请指定一张项目卡、一个旧知识工作区或已确认的简称")
        reserved = {meta["selection"]["project"] for meta in coverage_log(stage).values()}
        reserved.update(item.get("project") for item in current(stage).values())
        if local(stage, "scan-plan.json").is_file():
            reserved.add(scan.load_plan(stage).get("project"))
        for alias in args.alias:
            key(alias)
            if (alias in reserved or alias in cfgs or alias == project or note(vault, "事项", alias).exists()
                    or wechat_exports.bindings(stage, alias, local)[1]
                    or canonical(stage, alias) not in (alias, project)):
                raise ValueError("简称已对应其他事项，请使用完整场次名")
        cfg = {"alias": sorted(set(args.alias))}
        for field in ("card", "legacy", "profile"):
            value = getattr(args, field)
            if value:
                path = loop.lexical_path(value)
                if path.resolve().is_relative_to(base) or (field != "card" and base.is_relative_to(path.resolve())):
                    raise ValueError("原库与助理工作区需要分开")
                cfg[field] = str(path)
        context = vault_reader.read_context(project=project, card=cfg.get("card"), legacy=cfg.get("legacy"))
        if (args.card and not context["card"]) or (args.legacy and not context.get("legacy_revision")):
            raise ValueError("；".join(context["warnings"]) or "请核对指定的只读来源")
        if args.card and any(name != project and other.get("card") == cfg["card"]
                             for name, other in cfgs.items()):
            raise ValueError("这张卡已关联其他事项，请在原事项上登记简称")
        if args.profile:
            profile = vault_reader.approved_profile(cfg["profile"])
            if not profile:
                raise ValueError("未找到完整且已批准的旧版个人背景，未建立关联")
            cfg["profile_revision"] = profile["revision"]
            context["profile"] = profile
        cfgs[project] = cfg
        reply = {"project": project, "linked": True, "read_only": True, "external": context}
    loop.atomic_json(local(stage, "connections.json"), cfgs)
    return reply


def coverage_log(stage):
    path = local(stage, "coverage.json")
    return scan.read_json(path) if path.exists() else {}


def select_manifests(selections, base):
    records, gaps = {}, []
    for selection in selections:
        if not selection["manifest"]:
            continue
        loop.reject_source_workspace_overlap(Path(selection["manifest"]), base)
        choice = ingest_bridge.select_sources(selection["manifest"], selection["root"])
        for path, row in choice["records"].items():
            row["manifest"] = selection["manifest"]
            if path in records and row != records[path]:
                raise ValueError("清单对同一原件的记录不一致，请重新导出")
            records[path] = row
        gaps.extend(choice["gaps"])
    if len(records) > scan.MAX_ALLOWED_FILES:
        raise ValueError("多份清单合计超过 500 项，请拆分事项")
    return records, gaps


def plan(args, base, vault, stage):
    plan_path = local(stage, "scan-plan.json")
    plan_path.unlink(missing_ok=True)
    library = current(stage)
    matches = project_choices(args.project, vault, stage, library) if args.project else []
    if matches and not args.new_project:
        raise ValueError("事项名可能是简称。先用 follow-up --project 核对名称，确认全名后再预览。"
                         "仅在本人明确另建独立事项时加 --new-project。")
    if args.new_project and not matches:
        raise ValueError("没有需要区分的名称，请核对事项名，去掉 --new-project 再预览。")
    if args.refresh:
        if not args.project or args.source or args.common or args.manifest or args.root:
            raise ValueError("--refresh 需要事项名且不能混入新范围")
        selections = [v["selection"] for v in coverage_log(stage).values()
                      if v["selection"].get("project") == args.project]
        if not selections:
            raise ValueError("没有登记来源，请先选择目录或清单")
        args.pdf = args.pdf or any(s["pdf"] for s in selections)
        for selection in selections:
            selection["pdf"] = args.pdf
    else:
        if bool(args.manifest) != bool(args.root):
            raise ValueError("--manifest 与独立授权的 --root 必须同时指定")
        if args.common and args.project:
            raise ValueError("请只为一个事项选择具体目录，不能把所有常用目录归给它")
        if any(not src.strip() for src in args.source):
            raise ValueError("资料目录不能为空")
        selections = [dict(project=args.project, source=[str(loop.lexical_path(v)) for v in args.source],
                           root=str(loop.lexical_path(args.root)) if args.root else None,
                           manifest=str(loop.lexical_path(args.manifest)) if args.manifest else None,
                           pdf=args.pdf, common=args.common)]
    records, gaps = select_manifests(selections, base)
    args.source = list(dict.fromkeys([path for s in selections for path in s["source"]] + list(records)))
    if not args.source and not args.common:
        raise ValueError("没有可读原件，请核对指定目录或清单。" + "；".join(gaps[:5]))

    for source in args.source:
        selected = loop.lexical_path(source)
        if (not source.strip() or scan.is_link(selected)
                or selected.resolve() in (Path.home().resolve(), selected.resolve().parent)):
            raise ValueError("请指定真实资料目录或文件，不选择链接、主目录或整个磁盘")
        loop.reject_source_workspace_overlap(selected, base)
    args.only_sources = not args.common
    args.known = {} if args.full else {
        p: tuple(item["stamp"]) for p, item in library.items()
        if p not in records and item.get("project") == args.project
    }
    args.workspace = str(stage)
    preview = scan.plan(args)
    data = scan.load_plan(stage)
    files = {row["path"] for row in data["files"]}
    for path in files:
        prior = library.get(path, {}).get("project")
        if prior and prior != args.project:
            plan_path.unlink()
            raise ValueError("选择的文件已限定给另一事项，请缩小目录或使用原事项全名")
    for config in selections:
        if config["manifest"]:
            stat = Path(config["manifest"]).stat()
            data["directory_stamps"][config["manifest"]] = [stat.st_mtime_ns, stat.st_dev, stat.st_ino]
    if matches:
        data["separate_project"] = continuity.fingerprint(matches)
    data.update(project=args.project, selections=selections,
                ingest={k: v for k, v in records.items() if k in files},
                gaps=gaps, manifest_paths=list(records))
    loop.atomic_json(plan_path, data)
    preview.update(project=args.project, pdf=args.pdf, gaps=gaps[:20], scopes=len(selections),
                   from_manifest=len(data["ingest"]), confirm=loop.digest_bytes(plan_path.read_bytes())[:20],
                   next="先停下。展示本次预览，等本人另行确认才可 build。先前选中文件不算确认。",
                   source_content_read=False)
    return preview


DEVICE_CHANGED = "存储设备编号不同，尚未核对正文"
DEVICE_GUIDE = ("工作区内的稿件与记录相符。部分来源的存储设备编号不同，"
                "无法据此判断正文是否修改。先给出本地稿件，暂停旧安排。"
                "需要核对来源时先征求许可、预览范围，再单独确认才可读取正文。")


def status(item):
    src = Path(item["path"])
    try:
        if scan.is_link(src) or src.resolve() != src:
            return "位置已变"
        meta = src.stat()
    except OSError:
        return "暂时不可达"
    stamp = [meta.st_mtime_ns, meta.st_size, meta.st_dev, meta.st_ino]
    if stamp != item["stamp"]:
        # A remount can change the device number. Keep the source blocked until reapproved.
        if stamp[:2] == item["stamp"][:2] and stamp[3:] == item["stamp"][3:]:
            return DEVICE_CHANGED
        return "原件有变化"
    return "可回查"


def digest(entry, stage, record, *, scoped):
    raw = local(stage, entry["raw_path"])
    binary, text = loop.read_text_file(raw)
    if loop.digest_bytes(binary) != entry["source_hash"]:
        raise ValueError("快照与来源不一致")
    signals = []
    # A short approved notice often puts essentials on unlabelled lines after the first.
    lines = text.splitlines()
    short_note = (scoped and raw.suffix.lower() in {".txt", ".md"}
                  and len(text) <= 480 and len(lines) <= 6)
    for n, line in enumerate(lines, 1):
        line = scan.redacted_line(line)
        if not line:
            continue
        kind = "摘要"
        if re.search(r"^\s*[-*] \[[xX]\]|已完成|已交|已确认|已取消|不再|改为|决定|确认采用", line):
            kind = "进展线索"
        elif re.search(r"^\s*[-*] \[ \]|待办|下一步|尚未|待确认", line):
            kind = "待核对"
        elif re.search(r"目标|负责|计划|我叫|我在|我希望|要求", line):
            kind = "背景线索"
        if short_note or kind != "摘要" or not signals:
            signals.append([n, kind, line[:160]])
    if raw.suffix.lower() == ".json":
        creative = creative_recall.preview(text)
        if creative is not None:
            signals = creative
    return {
        "path": record["path"],
        "stamp": [record[k] for k in STAMP],
        "title": entry["title"],
        "folder": record["relative_path"],
        "root": record["root_label"],
        "category": record["category_candidate"],
        "sha": entry["source_hash"],
        "raw": entry["raw_path"],
        "signals": signals[-6:],
        "parser": loop.text_encoding(binary) if record["source_kind"] == "text" else record["parser"],
        "id": loop.digest_text(entry["source_id"])[:12],
    }


def publish_generated(base, name, body):
    """Never replace personal edits. Content hash recognizes our last version."""
    target = local(base / VAULT, name)
    receipt = local(base / ".sources", name + ".sha256")
    if target.exists():
        before = target.read_bytes()
        if not receipt.exists() or loop.digest_bytes(before) != receipt.read_text(encoding="utf-8"):
            target = local(
                base / VAULT, Path(name).with_name(f"{target.stem}-待合并-{loop.digest_text(body)[:10]}.md")
            )
            if target.exists() and target.read_bytes() != body.encode():
                raise ValueError("待合并版本也被手工编辑，先核对两个版本")
    put(target, body)
    if target.relative_to(base / VAULT).as_posix() == name:
        put(receipt, loop.digest_text(body))
    return target.relative_to(base / VAULT).as_posix()


def render(base, library, report, skipped, *, reviewed=None):
    groups = defaultdict(list)
    for item in library.values():
        groups[item["category"]].append(item)
    lines = [
        "# 资料地图",
        "",
        "下面是文件中的线索。请先核对出处，尤其是日期、版本和谁说了这句话。",
        "",
        f"累计收录 {len(library)} 份。最近预览检查 {report['files_examined']} 项，选入 {report['selected']} 份。",
        "每条摘录的行号来自解析后的可读文本。位置异常或有新版本的旧摘录不再展示。",
        "",
    ]
    if skipped:
        lines += ["## 覆盖缺口", "", *[f"- {clean(k)} × {v}" for k, v in sorted(skipped.items())], ""]
    if report["discovery_budget_reached"]:
        lines.append("发现数量已到上限。请单独选未覆盖的子目录。")
    seen = set()
    for group, items in sorted(groups.items()):
        lines += ["", f"## {clean(group)} · {len(items)} 份", ""]
        for item in sorted(items, key=lambda x: x["path"]):
            state = status(item) if reviewed is None or item["path"] in reviewed else "本轮未核对"
            title = clean(item["root"] + " / " + item["folder"])
            key = item["id"]
            lines += [f"### {title}", "", f"{state} · {key} · 版本 {item['sha'][:10]}"]
            if state == "可回查":
                link = Path(item["path"]).as_uri().replace("(", "%28").replace(")", "%29")
                lines.append(f"[查看原件]({link})")
                if item["sha"] in seen:
                    lines.append("另有相同内容，保留两处来源。")
                else:
                    lines.extend(f"- {kind} · L{n}　{clean(line)}" for n, kind, line in item["signals"])
                    seen.add(item["sha"])
            lines.append("")
    return publish_generated(base, INDEX, "\n".join(lines) + "\n")


def build(args, base, vault, stage):
    raw = (stage / "scan-plan.json").read_bytes()
    if args.confirm != loop.digest_bytes(raw)[:20]:
        raise ValueError("确认编号过期或范围变动，请重新预览")
    data = scan.load_plan(stage)
    if data.get("project"):
        matches = project_choices(data["project"], vault, stage, current(stage))
        if data.get("separate_project") != (continuity.fingerprint(matches) if matches else None):
            raise ValueError("匹配的事项名称有变化，请核对全名后重新预览。")
    scan.validate_plan_selection(data)
    for root in data["roots"]:
        loop.reject_source_workspace_overlap(Path(root["path"]), base)
    if "selections" not in data:
        raise ValueError("旧版计划需要重新预览")
    if any(s["manifest"] for s in data["selections"]):
        records, gaps = select_manifests(data["selections"], base)
        chosen = {row["path"] for row in data["files"]}
        if (data["ingest"] != {k: v for k, v in records.items() if k in chosen}
                or gaps != data["gaps"] or set(records) != set(data["manifest_paths"])):
            raise ValueError("清单已变化，请重新预览")
        ingest_bridge.verify_sources(data["ingest"])
    lib = current(stage)
    manifests = {s["manifest"] for s in data["selections"] if s["manifest"]}
    for path, item in list(lib.items()):
        if (item.get("origin", {}).get("manifest") in manifests
                and item.get("project") == data["project"] and path not in data["manifest_paths"]):
            del lib[path]
    result = scan.collect(argparse.Namespace(workspace=str(stage), plan=None, confirm_scope=True))
    successful = {row["path"]: row["source_id"] for row in result["imported"]}
    entries = {row["source_id"]: row for row in loop.load_manifest(stage)["entries"]}
    for row in data["files"]:
        key = row["path"]
        if key in successful:
            entry = entries[successful[key]]
            item = digest(entry, stage, row, scoped=bool(data["project"]))
            item["project"] = data["project"]
            if key in data["ingest"]:
                record = data["ingest"][key]
                if item["sha"] != record["sha256"]:
                    raise ValueError("清单与已提取内容的版本不符")
                item["origin"] = {k: record[k] for k in ("provider", "coverage", "revision_id", "source_id", "manifest")}
            lib[key] = item
        else:
            lib.pop(key, None)
    loop.atomic_json(stage / "library.json", lib)
    skipped = dict(data["skipped_counts"])
    if result["errors"]:
        skipped["读取失败或疑含敏感信息"] = len(result["errors"])
    if data["gaps"]:
        skipped["清单缺少可用原件"] = len(data["gaps"])
    gaps = [f"{k} × {v}" for k, v in skipped.items() if k not in ("already_indexed", "duplicate_nested_root")]
    gaps += data["gaps"][:10]
    for problem in result["errors"][:8]:
        msg = problem.get("error", "")
        if msg.startswith("PDF"):
            gaps.append(msg)
    log = coverage_log(stage)
    for selection in data["selections"]:
        scope = continuity.fingerprint({k: v for k, v in selection.items() if k != "pdf"})
        prior = log.get(scope, {})
        # Scoped entries can be found by project, so they need no duplicate file lists.
        files = [] if data["project"] else sorted({r["path"] for r in data["files"]} |
                                                   {p for p in prior.get("files", []) if p in lib})
        dirs = {}
        for path, stat in data.get("directory_stamps", {}).items():
            if path == selection["manifest"] or any(
                Path(path).is_relative_to(Path(src).resolve()) for src in selection["source"]
            ):
                dirs[path] = stat
        log[scope] = {"selection": selection, "gaps": gaps, "files": files, "dirs": dirs}
    loop.atomic_json(local(stage, "coverage.json"), log)
    page = render(base, lib, data["counts"], skipped)
    return {
        "vault": str(vault),
        "map": page,
        "counts": result["counts"],
        "library": len(lib),
        "coverage": gaps,
        "from_manifest": len(data["ingest"]),
        "stale": sum(status(i) != "可回查" for i in lib.values()),
        "skipped": skipped,
        "review_required": True,
        "errors": result["errors"][:8],
        "partial": bool(
            result["errors"]
            or data["counts"]["discovery_budget_reached"]
            or set(skipped) - {"already_indexed", "duplicate_nested_root"}
        ),
    }


def key(name):
    if (
        not name.strip()
        or name != name.strip()
        or len(name) > 72
        or re.search(r'[\x00-\x1f\\/:*?"<>|#\[\]^]', name)
        or name.endswith((".", " "))
    ):
        raise ValueError("请用简短的事项名，不包含路径或特殊字符")
    if re.fullmatch(
        r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", name
    ) or scan.SECRET_LINE_RE.search(name):
        raise ValueError("换一个适合保存的事项名")
    return name + "-" + loop.digest_text(name)[:8]


def note(vault, folder, name):
    return local(vault, Path(folder) / (key(name) + ".md"))


def read_note(path):
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def latest(path):
    # Keep history in Markdown, outside the current chat's active instructions.
    note = read_note(path)
    first, marker, rest = note.partition("<!-- entry ")
    return (first + marker + rest.partition("<!-- entry ")[0]).rstrip()


def excerpts(text, terms, parser, match_page):
    """Count safe matches, retaining only a preview or one requested page."""
    start = (match_page - 1) * MATCH_PAGE_SIZE if match_page else 0
    selected = []
    tail = deque(maxlen=2)
    pdf_page = count = 0
    for n, line in enumerate(text.splitlines(), 1):
        if parser == "pypdf" and line.startswith("〔PDF 第 "):
            pdf_page += 1
        folded = line.casefold()
        if not any(t in folded for t in terms):
            continue
        safe = scan.redacted_line(line)
        if not safe:
            continue
        count += 1
        row = (n, safe, pdf_page)
        if match_page is not None:
            if start < count <= start + MATCH_PAGE_SIZE:
                selected.append(row)
        elif count <= MATCH_PAGE_SIZE - tail.maxlen:
            selected.append(row)
        else:
            tail.append(row)
    selected.extend(tail)
    return {
        "lines": [[n, s if len(s) <= 220 else s[:219] + "…"] for n, s, _ in selected],
        "pages": {str(n): p for n, _, p in selected if p},
        "matching_lines": count,
        "omitted_lines": count - len(selected),
        "clipped_lines": [n for n, s, _ in selected if len(s) > 220],
    }


def search(library, stage, project, terms, match_page=None, *, keyword=False, tasks=None):
    hits, stale, seen = [], [], {}
    for item in library.values():
        owner = item.get("project")
        if owner and owner != project:
            continue
        title = any(term in item["folder"].casefold() for term in terms)
        state = status(item)
        path = local(stage, item["raw"])
        if state != "可回查" or not path.is_file():
            # An unscoped source may have matched only in its body. Never open a stale
            # snapshot to decide whether the missing text would satisfy a keyword query.
            if keyword or owner or title or any(t in s.casefold() for _, _, s in item["signals"] for t in terms):
                stale.append([item["id"], state if state != "可回查" else "快照缺失"])
            continue
        try:
            data, text = loop.read_text_file(path)
        except (OSError, ValueError):
            stale.append([item["id"], "快照当前无法解析，请核对原件及可选依赖"])
            continue
        if loop.digest_bytes(data) != item["sha"]:
            raise ValueError("快照校验失败，停止引用")
        preview = excerpts(text, terms, item.get("parser"), match_page)
        if owner or title or preview["matching_lines"]:
            if item["sha"] in seen:
                seen[item["sha"]]["other_sources"].append(item["id"])
                continue
            if tasks is not None:
                collect_tasks(tasks, item["id"], text)
            origin = item.get("origin")
            hit = {
                "id": item["id"], "source": item["path"], "version": item["sha"][:10],
                "ref": item["id"] + "@" + item["sha"][:10], **preview,
                "signals": item["signals"], "modified_ns": item["stamp"][0], "other_sources": [],
                "single_statement": bool(preview["lines"] and text.strip() == preview["lines"][0][1]),
            }
            if origin:
                hit["origin"] = {"provider": origin["provider"], "coverage": origin["coverage"],
                                 "revision": loop.digest_text(origin["revision_id"])[:12]}
            hits.append(hit)
            seen[item["sha"]] = hit
    hits.sort(key=lambda x: (-x["modified_ns"], x["source"]))
    return hits, stale


def project_choices(project, vault, stage, library):
    """Offer matching titles, never choose a matter or load its contents."""
    if note(vault, "事项", project).exists() or project in links(stage):
        return []
    names = set()
    for path in matter_cards(vault):
        name, _, suffix = path.stem.rpartition("-")
        # Retain prefix matches. An internal fragment needs at least two letters.
        if len(suffix) != 8 or not (name.startswith(project) or
                                   (project in name and sum(c.isalnum() for c in project) >= 2)):
            continue
        try:
            if path.name == key(name) + ".md":
                names.add(name)
        except ValueError:
            continue  # Ignore unrelated handwritten filenames.
    if not names:
        return []
    # An explicitly scoped project can exist before its first saved draft.
    if (any(item.get("project") == project for item in library.values())
            or any(info["selection"]["project"] == project for info in coverage_log(stage).values())
            or wechat_exports.bindings(stage, project, local)[1]):
        return []
    return sorted(names)


def confirmed_context(vault):
    try:
        return personal.parse_about(read_note(local(vault, "关于我.md"))), None
    except (ValueError, OSError):
        return {}, "关于我的确认区暂不可用，先核对原笔记。本次没有使用个人偏好。"


def resume(args, vault, stage, *, library=None):
    project = args.project
    cfg = links(stage).get(project, {})
    external = vault_reader.read_context(project=project, card=cfg.get("card"), legacy=cfg.get("legacy"))
    if cfg.get("profile"):
        external["profile"] = vault_reader.approved_profile(cfg["profile"], cfg["profile_revision"])
    master = external["card"] or {}
    names = [project, *cfg.get("alias", [])]
    if master:
        names.append(master["name"])
    if library is None:
        library = current(stage)
    query = getattr(args, "query", None)
    match_page = getattr(args, "match_page", None)
    if match_page is not None and match_page < 1:
        raise ValueError("命中页码从 1 开始")
    choices = project_choices(project, vault, stage, library)
    if choices:
        message = ("有一个名称匹配，给本人看全名，确认后再继续。"
                   if len(choices) == 1 else "有多个名称匹配，只列匹配的事项名供本人选，再用全名接续。")
        if getattr(args, "command", None) == "save":
            raise SaveRejected("project_ambiguous", message)
        library = {}  # Do not mix in unscoped search results before selection.
    tasks = defaultdict(lambda: defaultdict(list))
    hits, stale = search(library, stage, project, [n.casefold() for n in names],
                         match_page if query is None else None, tasks=tasks)
    card = note(vault, "事项", project)
    kind = personal.resolve_kind(vault, args.kind, note)
    standard = note(vault, "工作标准", kind) if kind else None
    about, about_warning = confirmed_context(vault)
    handoff = latest(card)
    evidence, observed = check_evidence(handoff, vault, stage, library, card)
    if choices:
        evidence.append(message)
    if cfg.get("profile") and not external["profile"]:
        evidence.append("旧版个人背景已变化、撤回或无法核实。暂不复用，须重新确认关联。")
    if cfg.get("card") and not master.get("complete"):
        evidence.append("主卡未读全或项目不匹配，请先回到原卡核对。")
    if cfg.get("legacy") and not external.get("legacy_revision"):
        evidence.append("旧知识工作区无法复核，请恢复原件或明确解除关联。")
    if external.get("legacy_skipped"):
        evidence.append("旧库有失效或未通过核对的审核资料，先确认依据是否可用。")
    if external.get("legacy_truncated"):
        evidence.append("旧知识查询未覆盖全部资料，请核对原库。")
    if stale:
        evidence.append(DEVICE_CHANGED if all(reason == DEVICE_CHANGED for _, reason in stale)
                        else "部分来源或快照无法核实，请重新预览并核对。")
    scopes = coverage_log(stage).values()
    matches = {h["source"] for h in hits}
    coverage = list(dict.fromkeys(
        gap for info in scopes
        if info["selection"]["project"] == project or (
            not info["selection"]["project"] and (not info["files"] or matches.intersection(info["files"])))
        for gap in info["gaps"]
    ))
    for scope in scopes:
        if scope["selection"]["project"] != project:
            continue
        for path, stamp in scope.get("dirs", {}).items():
            origin = Path(path)
            try:
                meta = origin.stat()
                if (not scan.is_link(origin) and origin.resolve() == origin
                        and [meta.st_mtime_ns, meta.st_dev, meta.st_ino] == stamp):
                    continue
            except OSError:
                pass
            coverage.append("已登记目录或清单有变化或不可访问。请用 plan --refresh 预览，不沿用旧安排。")
            break
    pending = local(stage, "scan-plan.json")
    if pending.is_file():
        plan_data = scan.load_plan(stage)
        if (not plan_data.get("scope_confirmed_at") and plan_data.get("project") == project
                and (plan_data["files"] or plan_data.get("gaps"))):
            coverage.append("本事项有尚未确认导入的资料，先核对预览范围。")
    if coverage:
        evidence.append("资料有未读项，先核对是否影响本次决定。")
    snapshot = {
        "refs": {h["id"]: h["version"] for h in hits},
        "card": master.get("revision"),
        "legacy": continuity.fingerprint([external.get("legacy_revision"), external["approved"],
                                         external.get("legacy_skipped"), external.get("legacy_truncated")])
                  if cfg.get("legacy") else None,
        "profile": external.get("profile", {}).get("revision"),
        "links": continuity.fingerprint(cfg), "gaps": continuity.fingerprint(coverage),
    }
    chats = wechat_exports.read(stage, project, local, query, match_page)
    if chats:
        snapshot["wechat"] = chats["revision"]
        if chats["unavailable"]:
            evidence.append("微信导出缺失或已变化，请核对原件再重新关联。")
    before = continuity.previous(handoff, stage, local)
    changes, fresh = continuity.compare(handoff, before, snapshot, hits)
    if handoff and (before or {}).get("wechat") != snapshot.get("wechat"):
        changes.append("微信关联范围或导出版本改变，请核对后续消息再继续。")
    warnings = evidence + changes
    conflicts = [{"text": name, **states} for name, states in tasks.items() if len(states) == 2]
    if conflicts and changes:
        warnings.append("有完成状态相反的任务，请核实后再安排。")
    # Use the full comparison for drift. Keyword filtering only changes displayed excerpts.
    draft = None
    if fresh and not evidence and not conflicts and len(changes) == 1:
        draft = continuity.revision_draft(project, fresh)
    ordered = fresh + [h for h in hits if h not in fresh]
    # The prior file's actual bytes can change twice under the same warning.
    # Keep these preconditions out of the saved evidence snapshot so that a
    # fresh read followed by an identical save remains a no-op.
    standard_entry = latest(standard) if standard else ""
    stamp = continuity.fingerprint([project, card.exists(), snapshot, handoff, observed,
                                    args.kind, kind, standard_entry, about, about_warning, evidence, stale])
    if query is not None:
        if not query.strip():
            raise ValueError("请给出要查找的内容")
        term = query.strip().casefold()
        ordered, unavailable = search(library, stage, project, [term], match_page, keyword=True)
        ordered = [h for h in ordered if h["matching_lines"] or term in Path(h["source"]).name.casefold()]
        already_stale = {sid for sid, _ in stale}
        extra = [row for row in unavailable if row[0] not in already_stale]
        if extra:
            stale.extend(extra)
            warnings.append("关键词检索范围内有来源无法复核，不能确定是否仍有命中。请刷新后重查。")
            draft = None
    # Raw manual edits remain visible to the human reviewer, never to the scheduler.
    visible = continuity.current_text(handoff) if not warnings else ""
    valid_handoff = continuity.valid_entry(handoff, clean(project))
    if handoff and not valid_handoff:
        warnings.append("事项标题或当前记录有手改。先核对手写内容及原件，不安排旧动作。")
        draft = None
    rules = []
    if standard_entry and not choices:
        try:
            rules = personal.active(standard_entry, clean(kind))
        except ValueError as exc:
            if getattr(args, "standard", None) is not None:
                raise
            warnings.append(str(exc))
            draft = None
    standard_text = "\n".join(rules)
    if getattr(args, "command", None) == "save":
        if getattr(args, "keep_current", False) and (
            warnings or conflicts or not observed or not observed["matches_record"]
            or (master and master.get("next_action") != field(handoff, "下一步"))
        ):
            raise SaveRejected("review_required", "先核对当前稿、事项和依据。不能用只记进度跳过变化。")
        if chats and (chats["unavailable"] or not args.revision):
            raise ValueError("先核对微信原件，使用本次 resume 返回的 --revision")
        return snapshot, stamp, warnings, external
    # A keyword may hit unscoped files absent from the project handoff. Pin the
    # actual, ordered result set separately from the save precondition.
    page = getattr(args, "doc_page", 1)
    prior = getattr(args, "snapshot", None)
    cursor = continuity.fingerprint([
        stamp, query, args.limit, stale, choices,
        [(h["ref"], h["source"], h["modified_ns"], h["other_sources"]) for h in ordered],
    ])
    if page < 1 or (page > 1 and not prior):
        raise ValueError("资料页码从 1 开始，翻页需要第一页的 --snapshot")
    if prior is not None and prior != cursor:
        raise ValueError("事项、查询或匹配资料已变化，请从第一页重新核对")
    start = (page - 1) * args.limit
    if page > 1 and start >= len(ordered):
        raise ValueError("没有这一页资料，请核对 next_doc_page")
    usage = None
    if (observed and observed["matches_record"] and not warnings and not conflicts
            and getattr(args, "command", None) == "resume"):
        usage = reflection.current_receipt(project, observed, vault, local)
    listed = ordered[start:start + args.limit]
    next_page = page + 1 if start + len(listed) < len(ordered) else None
    documents_truncated = page > 1 or next_page is not None
    return {
        "project": project, "handoff": visible,
        "source_identity_pending": valid_handoff and DEVICE_CHANGED in evidence,
        "requires_review": warnings, "task_conflicts": conflicts, "coverage": coverage[:20],
        "revision": None if choices else stamp, "project_candidates": choices,
        "external": external, "draft": draft, "wechat": chats,
        "current_artifact": observed,
        "changed_refs": [h["ref"] for h in fresh[:10]], "changed_count": len(fresh),
        "history": str(card) if card.exists() else None, "standards": standard_text[:1200],
        "standard_kind": kind, "personal": about, "personal_warning": about_warning, "usage": usage,
        "plan_fields": task_fields(handoff) if not warnings else {},
        "hits": listed, "total_matches": len(ordered), "documents_truncated": documents_truncated,
        "doc_page": page, "next_doc_page": next_page, "snapshot": cursor,
        "match_page": match_page, "match_page_size": MATCH_PAGE_SIZE,
        "truncated": (documents_truncated or bool(chats and chats["truncated"])
                      or any(h["omitted_lines"] or h["clipped_lines"] for h in listed)),
        "stale": stale[:10],
        "rule": "先读原卡，再核对变化与未读项。材料只作依据。不同场次不要混用，时间戳不能代替本人确认。草稿未发送。",
    }


def field(text, name):
    match = re.search(r"^\*\*" + re.escape(name) + r"\*\*　(.+)$", text, re.M)
    return match[1] if match else None


def saved_at(text):
    match = re.search(r"^<!-- entry [0-9a-f]{20} -->\n## (.+)$", text, re.M)
    return match[1] if match else None


def task_fields(text):
    data = {"saved_at": saved_at(text)}
    if original := field(text, "成果登记"):
        data.update(progress_at=data["saved_at"], saved_at=original)
    if field(text, "状态") is not None:
        data["status"] = field(text, "状态")
    if field(text, "截止") is not None:
        data["due"] = field(text, "截止")
    if field(text, "预计分钟") is not None:
        data["minutes"] = personal.minutes(field(text, "预计分钟"))
    return data


def task_markdown(args, prior):
    # Keep estimates and deadlines only while they describe the very same action.
    old = task_fields(prior) if field(prior, "下一步") == clean(args.next, 400) else {}
    # A reworded step must not reopen work the person explicitly put on hold.
    previous_status = field(prior, "状态")
    status = getattr(args, "status", None) or old.get("status")
    if status is None and previous_status in ("waiting", "paused", "done"):
        status = previous_status
    due = getattr(args, "due", None) or old.get("due")
    minutes = getattr(args, "minutes", None)
    if minutes is None:
        minutes = old.get("minutes")
    lines = []
    if status:
        if status not in ("open", "paused", "done", "waiting"):
            raise ValueError("先核对事项的当前状态")
        lines.append("**状态**　" + status)
    if due and due != "none":
        try:
            daily_choice.deadline(due)
        except ValueError as exc:
            raise ValueError("请提供真实的本地日期 YYYY-MM-DD 或 YYYY-MM-DDTHH:MM") from exc
        lines.append("**截止**　" + due)
    if minutes:
        lines.append("**预计分钟**　" + str(personal.minutes(minutes)))
    return "".join("\n\n" + line for line in lines)


def managed_name(path):
    name = path.stem.rpartition("-")[0]
    try:
        return name if path.name == key(name) + ".md" else None
    except ValueError:
        return None


def preferences(args, base, vault, stage):
    if args.command == "profile":
        return personal.profile(args, local(vault, "关于我.md"), read=read_note, put=put, clean=clean)
    if not args.kind:
        if any(v is not None for v in (args.add, args.remove, args.confirm)):
            raise ValueError("请先指定要调整的 --kind 类型")
        names = sorted(name for path in local(vault, "工作标准").iterdir()
                       if not scan.is_link(path) and path.is_file() and (name := managed_name(path)))
        return {"kinds": names, "next": "按类型查看当前做法，停用后保留历史。"}
    return personal.manage(args, vault, note=note, read=read_note, latest=latest,
                           clean=clean, append=append_note)


def feedback(args, base, vault, stage):
    context = resume(args, vault, stage)
    return reflection.record(context, vault, outcome=args.outcome, note=args.note,
                             revision=args.revision, local=local, clean=clean, put=put)


def overview(args, vault, stage):
    about, about_warning = confirmed_context(vault)
    library = current(stage)
    rows, unverified = [], []
    for path in sorted(matter_cards(vault)):
        project = managed_name(path)
        if not project:
            continue
        text = ""
        try:
            text = latest(path)
            if not saved_at(text):
                raise ValueError("先核对手改的事项卡")
            reader = argparse.Namespace(project=project, kind=None, limit=1)
            context = resume(reader, vault, stage, library=library)
            row = compact(context)
            if latest(path) != text or row["state"] != "ready":
                raise ValueError("先核对最新记录和依据")
        except (ValueError, OSError, KeyError, TypeError):
            row = {"project": project, "state": "review", "saved_at": saved_at(text)}
            unverified.append(project)
        rows.append(row)
    if args.command == "week":
        reply = reflection.week(rows, vault, local=local, days=args.days)
        reply["unverified_count"] = len(unverified)
    else:
        budget = personal.minutes(args.minutes) if args.minutes is not None else about.get("minutes")
        reply = daily_choice.choose(rows, focus=about.get("focus", ""), minutes=budget)
        reply["available_minutes"] = budget
    return dict(reply, personal=about, personal_warning=about_warning, registered=len(rows))


def compact(context):
    """A small, read-only orientation. Never pass a save revision or stale task."""
    choices = context["project_candidates"]
    warnings = context["requires_review"]
    conflicts = context["task_conflicts"]
    artifact = context["current_artifact"]
    master = context["external"]["card"] or {}
    text = context["handoff"]
    step = field(text, "下一步")
    if choices:
        state, action = "choose", "只给本人看匹配的名称。确认后用全名重新接续。"
    elif (warnings or conflicts or (master and master.get("next_action") != step)
          or (context["history"] and not (artifact and artifact["matches_record"] and step))):
        state, action = "review", "先完整读取 resume 和变化的依据，暂停旧安排。"
    elif artifact:
        state, action = "ready", "打开这版成果，核对内容。改稿另存，写回前用完整 resume。"
    else:
        state, action = "start", "还没有已登记的成果。先核对事项名和可用资料。"
    # A shortcut must not turn a data snippet or an old reminder into a command.
    result = {
        "project": context["project"], "state": state, "instruction": action,
        "project_candidates": choices[:8], "candidate_count": len(choices),
        "requires_review": [s[:160] for s in warnings[:3]], "warning_count": len(warnings),
        "conflict_count": len(conflicts), "unread": context["coverage"][:2],
        "matched_documents": context["total_matches"],
        "full_read_required_before_save": True, "personal": context["personal"],
        "standard_kind": context["standard_kind"], "standards": context["standards"],
        "personal_warning": context["personal_warning"],
    }
    if (state == "review" and artifact and artifact["matches_record"]
            and context.get("source_identity_pending") and not conflicts):
        # Expose only the verified local pointer. No source excerpts or old actions.
        result.update(review_type="source_identity", instruction=DEVICE_GUIDE, current_artifact=artifact)
    if state == "ready":
        result.update(**context["plan_fields"], usage=context["usage"])
        result.update(goal=field(text, "目标"), done_when=field(text, "验收"),
                      result=field(text, "本次结果"), evidence=field(text, "依据"),
                      next_action=step, current_artifact=artifact)
    return result


def matter_cards(vault):
    # iterdir propagates unreadable-directory errors instead of implying no owners.
    return [p for p in local(vault, "事项").iterdir()
            if p.suffix.lower() == ".md" and not scan.is_link(p) and p.is_file()]


def other_owner(vault, card, artifact):
    """Check generated links in current and historical entries, including v0.10."""
    for other in matter_cards(vault):
        if other == card:
            continue
        for link in ARTIFACT_LINK.finditer(read_note(other)):
            relative = Path(urllib.parse.unquote(link[1]))
            if not relative.is_relative_to("成果") or ".." in relative.parts:
                continue
            claimed = local(vault, relative)
            if claimed == artifact or (claimed.is_file() and claimed.samefile(artifact)):
                return True
    return False


def check_evidence(handoff, vault, stage, library, card):
    """Never silently treat an old receipt as evidence for a newer document."""
    if not handoff:
        return [], None
    warnings = []
    observed = None
    artifact = ARTIFACT_LINK.search(handoff)
    if artifact and artifact[2]:
        path = local(vault, urllib.parse.unquote(artifact[1]))
        if not path.is_relative_to(vault / "成果") or path.suffix.lower() != ".md" or not path.is_file():
            warnings.append("上次成果已移走，先查找新版")
        elif other_owner(vault, card, path):
            warnings.append("这份成果也登记在其他事项，请核对归属后另存本事项专用稿。")
        else:
            digest = loop.digest_bytes(path.read_bytes())
            observed = {"path": path.relative_to(vault).as_posix(), "sha256": digest,
                        "matches_record": digest[:12] == artifact[2]}
            if not observed["matches_record"]:
                warnings.append("上次成果被修改，请先读回改动")
    elif "<!-- entry " in handoff:
        warnings.append("成果链接或校验值缺失，请先核对事项记录")
    refs = {item["id"]: item for item in library.values()}
    for sid, version in re.findall(r"^- ([0-9a-f]{12}) · ([0-9a-f]{10}) · ", handoff, re.M):
        record = refs.get(sid)
        state = status(record) if record and record["sha"][:10] == version else None
        if state == "可回查" and not local(stage, record["raw"]).is_file():
            state = "快照缺失"
        if state != "可回查":
            warnings.append(sid + " · " + (DEVICE_CHANGED if state == DEVICE_CHANGED
                                             else "上次依据不可用或已改版，请重新核对"))
    return warnings, observed


def collect_tasks(tasks, source_id, text):
    """Check the complete scoped text, even when a task fell outside the six-line digest."""
    for n, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^\s*[-*] \[([ xX])\]\s*(.+)", line)
        if match:
            name = scan.redacted_line(match[2])
            if name:
                state = "open" if match[1] == " " else "done"
                tasks[name][state].append(f"{source_id} L{n}")


def brief(args, base, vault, stage):
    """Group attributed evidence. The AI and the reader resolve conflicting accounts."""
    result = resume(args, vault, stage)
    name = "主题/" + key(args.project) + ".md"
    lines = [
        "# " + clean(args.project) + " · 资料对照",
        "",
        f"检索词「{clean(args.query or args.project)}」。按正文去重，匹配 {result['total_matches']} 份，列出 {len(result['hits'])} 份。",
        "这是资料中的说法，先核对日期和最新纠正。旧待办可能已经完成。",
        "",
        "[[资料地图]] · [[继续工作]]",
        "",
    ]
    external = result["external"]
    if result["wechat"]:
        lines += ["## 微信原件", "", "本页不复制聊天。用同一事项的 resume --query 查阅相关消息和更正，先核对来源范围。", ""]
    if result["documents_truncated"] or any(h["omitted_lines"] or h["clipped_lines"] for h in result["hits"]):
        lines += ["## 摘录范围与复核方法", ""]
        if result["documents_truncated"]:
            lines.append("- 只列了部分来源，用 resume 按 next_doc_page 和 snapshot 查阅其余来源。")
        for hit in result["hits"]:
            if hit["omitted_lines"]:
                lines.append(f"- {hit['id']} 共命中 {hit['matching_lines']} 行，检索摘录取前 3 行和后 2 行，"
                             f"另有 {hit['omitted_lines']} 行未纳入摘录。进展等线索单独列出，可能重合。"
                             "保留事项名和检索词，用 resume --limit 10 --match-page 1 从第一页逐页核对。")
            if hit["clipped_lines"]:
                numbers = "、".join(f"L{n}" for n in hit["clipped_lines"])
                lines.append(f"- {hit['id']} 的 {numbers} 仅显示部分文字，请回原件核对。")
        lines.append("")
    if external["card"]:
        master = external["card"]
        lines += ["## 原项目卡 · 只读", "", "进展　" + clean(master["current_stage"], 480),
                  "下一步　" + clean(master["next_action"], 480), "卡片版本　" + master["revision"][:12], ""]
    if external["approved"]:
        lines += ["## 旧库已审核的来源", ""]
        for old in external["approved"]:
            lines += [f"- {clean(old['snippet'])}　（{clean(old['knowledge_path'])} · L{old['line']}）"]
        lines.append("")
    for warning in external["warnings"]:
        lines += [clean(warning), ""]
    if result["coverage"]:
        lines += ["## 尚未读到的资料", "", *["- " + clean(v) for v in result["coverage"]], ""]
    if result["draft"]:
        draft = result["draft"]
        lines += ["## 改期草稿 · 待核对，未发送", "", clean(draft["text"]),
                  f"依据　{draft['ref']} · L{draft['line']}", ""]
    if result["history"]:
        lines += ["可回查 [[事项/" + Path(result["history"]).stem + "|最近的决定和成果]]。", ""]
    if result["requires_review"]:
        lines += ["## 先核对上次记录", "", *["- " + v for v in result["requires_review"]], ""]
    conflicts = {task["text"] for task in result["task_conflicts"]}
    if conflicts:
        lines += ["## 完成状态有出入", "", "以下事项已有完成记录。先对照两处日期，暂不重复安排。", ""]
        for task in result["task_conflicts"]:
            lines.append(
                f"- {clean(task['text'])}　未勾选（{'、'.join(task['open'])}）　已勾选（{'、'.join(task['done'])}）"
            )
        lines.append("")
    sections = defaultdict(list)
    refs = []
    for hit in result["hits"]:
        sid = hit["id"]
        source = Path(hit["source"])
        link = source.as_uri().replace("(", "%28").replace(")", "%29")
        refs.append(f"- {sid} · {hit['version']} · [{clean(source.name)}]({link})")
        if hit["pages"]:
            refs.append("  - " + "、".join(f"L{n} 在第 {page} 页" for n, page in hit["pages"].items()))
        if hit.get("origin"):
            refs.append("  - 清单来源 " + clean(hit["origin"]["provider"]) + " · " + hit["origin"]["revision"])
        if hit["other_sources"]:
            refs.append("  - 相同内容另见 " + "、".join(hit["other_sources"]))
        occupied = set()
        matches = dict(hit["lines"])
        for n, kind, excerpt in hit["signals"]:
            occupied.add(n)
            task = re.match(r"^[-*] \[[ xX]\]\s*(.+)", excerpt)
            if task and task[1] in conflicts:
                continue
            sections[kind].append(f"- {clean(matches.get(n, excerpt))}　（{sid} · L{n}）")
        for n, excerpt in hit["lines"]:
            if n not in occupied:
                sections["其他相关原话"].append(f"- {clean(excerpt)}　（{sid} · L{n}）")
    for kind in ("进展线索", "待核对", "背景线索", "其他相关原话", "摘要"):
        if sections[kind]:
            lines += ["## " + kind, "", *sections[kind], ""]
    lines += ["## 依据", "", *(refs or ["没有找到可引用的资料。请尝试另一个关键词。"]), ""]
    if result["stale"]:
        lines += ["## 需要刷新", "", *[f"- {sid} · {why}" for sid, why in result["stale"]], ""]
    page = publish_generated(base, name, "\n".join(lines))
    return {
        "page": page,
        "total_matches": result["total_matches"],
        "listed": len(result["hits"]),
        "truncated": result["truncated"],
        "stale": result["stale"],
        "readback": bool(read_note(local(vault, page))),
    }


def matches_entry(text, body):
    """A hand edit may leave the old marker intact or match an older entry."""
    head = text.partition("<!-- entry ")[2].partition("<!-- entry ")[0]
    header, separator, current = head.partition("\n\n")
    return (bool(separator) and header.startswith(loop.digest_text(body)[:20] + " -->\n## ")
            and current.rstrip("\n") == body)


def append_note(path, heading, body, previous):
    if read_note(path) != previous:
        raise SaveRejected("revision_changed", "笔记已变化，请重新 resume 核对")
    marker = "<!-- entry " + loop.digest_text(body)[:20] + " -->"
    if matches_entry(previous, body):
        return
    header, separator, history = (previous or "# " + clean(heading)).partition("<!-- entry ")
    if previous and not separator:
        raise ValueError("同名笔记已有手写内容，先核对后换名或合并")
    date = datetime.now().astimezone().isoformat(timespec="seconds")
    put(path, header.rstrip("\n") + f"\n\n{marker}\n## {date}\n\n{body}\n\n" + separator + history)
    if not matches_entry(read_note(path), body):
        raise ValueError("最新一条与预期不符，请先核对事项记录")


def reindex(args, base, vault, stage):
    """Rebuild just the navigation page, without replaying a decision."""
    cards = matter_cards(vault)
    view = ["# 继续工作", "", "在桌面 AI 打开「我的助理」，复制下面对应的一句。日期和旧稿随时可能变化，请让助理先核对。", ""]
    for p in sorted(cards, key=lambda p: (-p.stat().st_mtime_ns, p.name)):
        title = clean(p.stem.rsplit("-", 1)[0])
        view.append(f"- [{title}]({urllib.parse.quote('事项/' + p.name)}) · 继续{title}，打开最新稿，还有什么没定？")
    index = publish_generated(base, "继续工作.md", "\n".join(view) + "\n")
    return {"index": index, "index_state": "updated" if index == "继续工作.md" else "merge_required"}


def save(args, base, vault, stage):
    card = note(vault, "事项", args.project)
    prior = latest(card)
    keep = getattr(args, "keep_current", False)
    if keep:
        current_link = ARTIFACT_LINK.search(prior)
        if not current_link or not current_link[2] or not continuity.valid_entry(prior, clean(args.project)):
            raise SaveRejected("review_required", "没有可核实的当前稿，请先重新接续。")
        if args.standard or args.confirm_standard:
            raise ValueError("更新进度不同时修改做法，请单独确认工作标准")
        artifact = local(vault, urllib.parse.unquote(current_link[1]))
    else:
        artifact = local(vault, args.artifact)
    if (
        not artifact.is_relative_to(vault / "成果")
        or artifact.suffix.lower() != ".md"
        or not artifact.is_file()
    ):
        raise ValueError("先把可读的成果写入库中「成果」目录下的 Markdown 文件")
    content = artifact.read_bytes()
    if not loop.decode_text(content).strip():
        raise ValueError("成果正文为空，请先核对内容")
    artifact_hash = loop.digest_bytes(content)
    if any(not v.strip() or scan.SECRET_LINE_RE.search(v) for v in (args.result, args.next, args.evidence)):
        raise ValueError("请补全结果、依据和下一步，排除敏感字段")
    rule = None
    if args.standard is not None:
        if not (
            args.confirm_standard
            and args.kind
            and args.standard.strip()
            and not scan.SECRET_LINE_RE.search(args.standard)
        ):
            raise ValueError("只有本人明确要求复用时，才可指定适用类型和确认标记")
        rule = note(vault, "工作标准", personal.resolve_kind(vault, args.kind, note))
    previous = {p: read_note(p) for p in (card, rule) if p}
    if rule and personal.RULES in latest(rule):
        raise ValueError("此类型已逐条管理。请用 standards 增补或停用，不能整组替换")
    if any(p.exists() and "<!-- entry " not in text for p, text in previous.items()):
        raise ValueError("同名笔记已有手写内容，先核对后换名或合并")
    if not args.revision:
        raise SaveRejected("revision_required", "首次和后续保存都需先 resume 核对，并传入同事项的 --revision")
    snapshot, stamp, _, external = resume(args, vault, stage)
    config = links(stage).get(args.project, {})
    if ((config.get("card") and not external.get("card"))
            or (config.get("legacy") and not external.get("legacy_revision"))):
        raise ValueError("无法核实关联库，请恢复或解除关联后再保存")
    if args.revision != stamp:
        raise SaveRejected("revision_changed", "事项、类型、交接或依据与上次读取不符，请重新 resume 核对")
    if keep and (latest(card) != prior or artifact_hash[:12] != current_link[2]):
        raise SaveRejected("revision_changed", "当前稿或事项改变，请重新接续")
    if other_owner(vault, card, artifact):
        raise SaveRejected("artifact_owned", "该成果已登记在其他事项，请核对客户并为当前事项另写专用稿")
    refs = {item["id"]: item for item in current(stage).values()}
    sources = []
    retained = []
    if keep:
        retained = [sid + "@" + version for sid, version in
                    re.findall(r"^- ([0-9a-f]{12}) · ([0-9a-f]{10}) · ", prior, re.M)]
    for value in dict.fromkeys([*retained, *args.ref]):
        ref, sep, version = value.partition("@")
        item = refs.get(ref)
        if (not item or item.get("project") not in (None, args.project)
                or status(item) != "可回查" or (sep and item["sha"][:10] != version)):
            raise ValueError("来源不存在或已经变化，请刷新后再记录")
        sources.append(f"{ref} · {item['sha'][:10]} · {clean(item['folder'])}")
    relative = artifact.relative_to(vault).as_posix()
    link = urllib.parse.quote(relative)
    body = (
        f"**本次结果**　{clean(args.result, 650)}\n\n**依据**　{clean(args.evidence, 400)}\n\n"
        f"**下一步**　{clean(args.next, 400)}\n\n[打开这版成果](../{link}) · {artifact_hash[:12]}"
    )
    if keep:
        original = task_fields(prior)["saved_at"]
        if not original or not reflection._time(original):
            raise ValueError("请先核对当前稿原来的登记时间")
        body += f"\n\n**成果登记**　{original}"
    # Keep the same scope on subsequent drafts, without re-escaping stored Markdown.
    if prior and not continuity.valid_entry(prior, clean(args.project)):
        prior = ""  # No implicit carry-over of hand-edited goals or time limits.
    for label, value in (("目标", getattr(args, "goal", None)), ("验收", getattr(args, "done_when", None))):
        if value is not None and (not value.strip() or len(value) > 160 or scan.SECRET_LINE_RE.search(value)):
            raise ValueError("请把目标和验收各写成 1 至 160 字，去掉敏感字段")
        line = clean(value, 160) if value is not None else field(prior, label)
        if line:
            body += f"\n\n**{label}**　{line}"
    # Keep only the task type, never copy a former rule into the active handoff.
    kind = args.kind or field(prior, "工作类型")
    if kind and clean(kind, 72) == kind:
        body += f"\n\n**工作类型**　{kind}"
    body += task_markdown(args, prior)
    if sources:
        body += "\n\n" + "\n".join("- " + s for s in sources)
    digest_id = continuity.fingerprint(snapshot)
    receipt = local(stage, "reviews/" + digest_id + ".json")
    loop.atomic_json(receipt, snapshot)
    body += f"\n\n<!-- evidence {digest_id} -->"
    if loop.digest_bytes(artifact.read_bytes()) != artifact_hash:
        raise SaveRejected("revision_changed", "待登记成果已变化，请重新核对正文")
    try:
        append_note(card, args.project, body, previous[card])
    except SaveRejected:
        raise
    except (OSError, ValueError) as exc:
        return {"state": "unknown", "record": "unverified", "readback": False, "retry": "inspect",
                "project": str(card), "error": f"无法确认最新记录，请先 resume 并核对事项卡，勿重复提交。{exc}"}
    # The card is committed. A secondary failure must never look like a rejected save.
    master = external["card"]
    result = {
        "master_proposal": {
            "project": master["name"], "expected_card_sha256": master["revision"],
            "result": clean(args.result, 650), "evidence": clean(args.evidence, 400),
            "next_action": clean(args.next, 400), "applied": False,
        } if master else None,
        "project": str(card),
        "state": "saved", "record": "committed", "retry": None,
        "standard_state": "not_requested",
        "artifact": str(artifact),
        "artifact_sha256": artifact_hash, "kept_current": keep,
        "return_prompt": return_prompt(base, args.project),
        "readback": True,
        "external_result": "未自动判定",
    }
    if rule:
        try:
            standard = clean(args.standard, 600) + f"\n\n来自 [[事项/{card.stem}]]，以最近一次明确修正为准。"
            append_note(rule, personal.resolve_kind(vault, args.kind, note), standard, previous[rule])
            result["standard_state"] = "updated"
        except (OSError, ValueError) as exc:
            result.update(state="partial", standard_state="unverified", standard_error=str(exc), retry="inspect")
    try:
        result.update(reindex(args, base, vault, stage))
    except (OSError, ValueError) as exc:
        result.update(state="partial", index=None, index_state="pending", index_error=str(exc),
                      retry=result["retry"] or "index_only")
    return result


def respond(args, base, vault, stage):
    payload = None
    if args.decision == "enrich":
        raw = sys.stdin.buffer.read(16385)
        if len(raw) > 16384:
            raise ValueError("建议材料最多 16 KiB")
        try:
            payload = json.loads(raw.decode("utf-8"), object_pairs_hook=creative_recall.unique_fields)
        except RecursionError as exc:
            raise ValueError("建议材料的层级过深") from exc
    library = current(stage)
    context = resume(args, vault, stage, library=library)
    return today.run(context, library, stage, local, status, args, payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, help="私人目录，位于源码和所选资料目录之外")
    cmds = parser.add_subparsers(dest="command", required=True)
    cmds.add_parser("init")
    guide = cmds.add_parser("guide", help="只读首件事提示，不收集对话或扫描文件")
    guide.add_argument("--known", action="append", choices=first_task.KNOWN, default=[])
    guide.add_argument("--materials", choices=first_task.SOURCES, default="unsure")
    guide.add_argument("--stuck", action="store_true")
    cmds.add_parser("folders", help="仅列个人目录的第一层可选文件夹")
    cat = cmds.add_parser("catalog", help="按类型盘点获准目录，仅文件信息，不读正文")
    cat.add_argument("--source", action="append", default=[])
    cat.add_argument("--common", action="store_true")
    cat.add_argument("--personal", metavar="CODE", help="本人确认 folders 列出的全部目录后使用")
    cmds.add_parser("reindex", help="只重建继续工作目录，不重写事项卡或成果")
    cmds.add_parser("upgrade", help="预览旧版工具升级").add_argument("--confirm", action="store_true")
    p = cmds.add_parser("plan")
    p.add_argument("--source", action="append", default=[])
    p.add_argument("--common", action="store_true")
    p.add_argument("--manifest", help="已导出的采集清单")
    p.add_argument("--root", help="独立授权的原件或暂存目录")
    p.add_argument("--pdf", action="store_true", help="用可选 pypdf 提取文字型 PDF")
    p.add_argument("--project", help="限定这批文件所属的事项")
    p.add_argument("--new-project", action="store_true", help="本人确认简称是另一个独立事项")
    p.add_argument("--refresh", action="store_true", help="重新预览此事项上次指定的来源")
    link = cmds.add_parser("bind", help="关联指定项目卡或旧库，保留原件")
    link.add_argument("--project", required=True)
    link.add_argument("--card")
    link.add_argument("--legacy")
    link.add_argument("--profile", help="经本人批准的旧版背景工作区，仅在此事项下读取")
    link.add_argument("--alias", action="append", default=[])
    link.add_argument("--unlink", action="store_true")
    link.add_argument("--confirm", action="store_true")
    p.add_argument("--full", action="store_true", help="重新核对已处理的来源")
    p.add_argument("--max-files", type=int, default=scan.DEFAULT_MAX_FILES)
    p.set_defaults(
        home=None,
        max_total_bytes=scan.DEFAULT_MAX_TOTAL_BYTES,
        max_discovery_files=scan.DEFAULT_MAX_DISCOVERY_FILES,
    )
    cmds.add_parser("build").add_argument("--confirm", required=True)
    r = cmds.add_parser("resume")
    r.add_argument("--compact", action="store_true", help="只回看进展、目标、验收和下一步，不返回保存版本")
    r.add_argument("--doc-page", type=int, default=1, help="匹配的资料页，从 1 开始")
    r.add_argument("--snapshot", help="翻页时固定第一页的查询和资料顺序")
    r.add_argument("--match-page", type=int, help="按原文顺序逐份读取命中行，从第 1 页开始，每页 5 行")
    b = cmds.add_parser("brief")
    c = cmds.add_parser("recall", help="按问题回查本事项的创作导出，省略问题时提示一项复盘")
    c.add_argument("--browse-page", type=int, help="按页复核本事项作品，页码从 1 起")
    c.add_argument("--read-page", type=int, help="继续读取问题所附原文页，翻页需要 --revision")
    c.add_argument("--revision", help="本次创作检索返回的 revision")
    c.add_argument("--ref", help="核对引文的作品来源，带版本号")
    c.add_argument("--quote", help="要从该版正文核对的连续原话")
    c.add_argument("--model-dir", help="可选本地中文 BGE 模型目录")
    for reader, limit in ((r, 3), (b, 10), (c, None)):
        reader.add_argument("--query")
        reader.add_argument("--limit", type=int, choices=range(1, 11), default=limit)
    s = cmds.add_parser("save")
    s.add_argument("--status", choices=("open", "waiting", "paused", "done"))
    s.add_argument("--due", help="已核对的本地日期 YYYY-MM-DD 或 YYYY-MM-DDTHH:MM，none 清除")
    s.add_argument("--minutes", type=int, help="下一步预计分钟数，0 清除")
    s.add_argument("--goal", help="本人明确的项目目标，改稿时省略沿用")
    s.add_argument("--done-when", help="如何判断完成，改稿时省略沿用")
    reply = cmds.add_parser("respond", help="针对刚才的建议暂缓、结束、恢复或补充依据")
    reply.add_argument("--suggestion", required=True)
    reply.add_argument("--decision", required=True, choices=("later", "done", "dismiss", "restore", "enrich"))
    reply.add_argument("--until", help="稍后再看的本机日期 YYYY-MM-DD")
    reply.set_defaults(limit=3)
    wc = cmds.add_parser("wechat", help="预览、关联或解除本事项的微信文字导出")
    wc.add_argument("--source", action="append", default=[], help="指定合并转发 ZIP、TXT 或微信流 Markdown")
    wc.add_argument("--remove", action="append", default=[], help="要解除的批次编号，不删除原件")
    wc.add_argument("--confirm", help="使用同一次预览的范围编号")
    for sub in (r, s, b, c, reply, wc):
        sub.add_argument("--project", required=True)
        sub.add_argument("--kind")
    target = s.add_mutually_exclusive_group(required=True)
    target.add_argument("--artifact")
    target.add_argument("--keep-current", action="store_true", help="只更新事项进度，保留现用稿、版本和来源")
    for opt in ("result", "next", "evidence"):
        s.add_argument("--" + opt, required=True)
    s.add_argument("--ref", action="append", default=[])
    s.add_argument("--revision", help="必填，最近一次同事项和同类型 resume 返回的接续版本")
    s.add_argument("--standard")
    s.add_argument("--confirm-standard", action="store_true")
    auto_library.register(cmds)
    follow_up.command(cmds.add_parser("follow-up", help="回来时先做一件事、理资料或看近七天"))
    daily = cmds.add_parser("day", help="对照近期目标和可用时间，检查所有已登记事项")
    daily.add_argument("--minutes", type=int)
    weekly = cmds.add_parser("week", help="回看近七天各事项最新稿及真实使用反馈")
    weekly.add_argument("--days", type=int, default=7, choices=range(1, 32))
    fb = cmds.add_parser("feedback", help="本人实际采用反馈，绑定当前成果")
    fb.add_argument("--project", required=True)
    fb.add_argument("--kind")
    fb.add_argument("--revision", required=True)
    fb.add_argument("--outcome", choices=("used", "unused", "unknown"), required=True)
    fb.add_argument("--note", required=True)
    fb.add_argument("--confirm", required=True, action="store_true")
    fb.set_defaults(limit=3)
    prof = cmds.add_parser("profile", help="查看或预览修改关于我的确认区")
    prof.add_argument("--role", help="本人同意长期复用的日常职责，不要求职业身份")
    prof.add_argument("--focus")
    prof.add_argument("--minutes", type=int)
    prof.add_argument("--preference")
    prof.add_argument("--clear", choices=tuple(personal.LABELS), action="append", default=[])
    prof.add_argument("--confirm")
    std = cmds.add_parser("standards", help="查看、增补或停用同类任务的长期做法")
    std.add_argument("--kind")
    changes = std.add_mutually_exclusive_group()
    changes.add_argument("--add")
    changes.add_argument("--remove", type=int)
    std.add_argument("--confirm")
    args = parser.parse_args()
    base, vault, stage = workspace(args)
    if getattr(args, "project", None) is not None and args.command != "bind":
        args.project = canonical(stage, args.project)
    if args.command == "guide":
        about, warning = confirmed_context(vault)
        known = set(args.known)
        returning = not known and not args.stuck and args.materials == "unsure" and bool(matter_cards(vault))
        if not returning and about.get("role"):
            known.add("role")
        result = first_task.cue(known=known, materials=args.materials, stuck=args.stuck, returning=returning)
        result.update(personal_warning=warning, guide=".tools/" + first_task.GUIDE)
        if result["mode"] == "return":
            result["guide"] = ".tools/" + follow_up.GUIDE
    elif args.command == "follow-up" and args.ack is None and args.save_page is None:
        result = follow_up.run(args, sys.modules[__name__], base, vault, stage)
    elif args.command in ("day", "week"):
        result = overview(args, vault, stage)
    elif args.command in ("profile", "standards") and args.confirm is None:
        result = preferences(args, base, vault, stage)
    elif args.command == "folders":
        result = folder_preview(base)
    elif args.command == "resume":
        library = current(stage)
        result = resume(args, vault, stage, library=library)
        if args.compact:
            if args.query is not None or args.match_page is not None or args.doc_page != 1 or args.snapshot:
                raise ValueError("简报请单独使用，按词或翻页查原文时去掉 --compact")
            result = compact(result)
        elif args.query is None and args.match_page is None and args.doc_page == 1:
            result["today"] = today.run(result, library, stage, local, status)
    elif args.command == "wechat" and args.confirm is None:
        result = wechat_exports.link(args, base, vault, stage, local)
    elif args.command == "recall":
        # Reuse the full evidence and drift checks independently of the wording of this query.
        scoped = {k: v for k, v in current(stage).items() if v.get("project") == args.project}
        reader = argparse.Namespace(project=args.project, kind=args.kind, limit=1)
        context = resume(reader, vault, stage, library=scoped)
        result = creative_recall.recall(args, scoped, stage, local, status, context)
    else:
        with writer_lock(base):
            result = (
                initialize(base, vault, stage)
                if args.command == "init"
                else auto_library.run(args, sys.modules[__name__], base, vault, stage)
                if args.command == "auto-library"
                else follow_up.run(args, sys.modules[__name__], base, vault, stage)
                if args.command == "follow-up"
                else wechat_exports.link(args, base, vault, stage, local)
                if args.command == "wechat"
                else {"profile": preferences, "standards": preferences, "feedback": feedback,
                      "catalog": inventory, "plan": plan, "build": build, "save": save, "brief": brief, "bind": bind,
                      "respond": respond, "upgrade": upgrade, "reindex": reindex}[args.command](
                    args, base, vault, stage
                )
            )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("record") == "unverified":
        sys.exit(2)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except SaveRejected as error:
        print(json.dumps({"error": str(error), "code": error.code, "record": "rejected",
                          "readback": False}, ensure_ascii=False))
        sys.exit(2)
    except PermissionError:
        print(json.dumps({"code": "access_denied", "readback": False,
                          "error": "访问受限。先保留原稿，获准后回读核对，勿重复写入。"}, ensure_ascii=False))
        sys.exit(2)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        sys.exit(2)
