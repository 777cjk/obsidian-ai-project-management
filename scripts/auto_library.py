"""One approved import of personal documents. No watcher or permanent read grant."""
from __future__ import annotations

import argparse
import importlib.util
import re
import secrets
import time
import zlib
from collections import Counter
from pathlib import Path

import catalog
import continuity
import ingest_bridge as bridge
import knowledge_loop as loop
import profile_scan as scan
import wechat_exports

DOCUMENTS = {".md", ".markdown", ".org", ".rst", ".txt", ".csv", ".tsv", ".docx", ".xlsx", ".pptx"}
PRIVATE = re.compile(r"(?:密码|口令|密钥|助记词|私钥|身份证号|银行卡号)\s*[:：=]\s*\S|-----BEGIN [A-Z ]*PRIVATE KEY-----")
LIFETIME = 24 * 60 * 60
PAGE = "了解我-待核对.md"


def register(commands):
    parser = commands.add_parser("auto-library", help="预览目录，经一次明确同意后分类并在本机建库")
    parser.add_argument("--source", action="append", help="只预览指定目录，可重复")
    parser.add_argument("--only", action="append", type=int, help="仅同意预览中的指定序号，从 1 起，可重复")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--confirm", help="本人同意自动建库后使用本次预览码")
    action.add_argument("--resume", help="只继续本次中断时已登记的文件")
    action.add_argument("--status", action="store_true")
    action.add_argument("--cancel", action="store_true", help="使本轮失效，保留已生成的内容")


def selection(paths):
    return argparse.Namespace(source=paths, common=False)


def inspect_roots(base, paths):
    home = Path.home().resolve()
    chosen = catalog.select_roots(selection(paths), home, Counter())
    for path in chosen:
        loop.reject_source_workspace_overlap(path, base)
        if (not path.is_dir() or catalog.hidden(path) or any(p.startswith(".") for p in path.parts)
                or any(p.casefold() in {"windows", "program files", "program files (x86)", "programdata",
                                       "system volume information", "system", "applications", "系统"}
                       for p in path.parts)
                or (path / "scripts/profile_scan.py").is_file()):
            raise ValueError("请选普通个人资料目录，避开隐藏、系统和工具目录")
    return scan.discover_roots(home, [str(p) for p in chosen], only_sources=True)


def preview(args, app, base, state):
    excluded = Counter()
    if args.source:
        roots = inspect_roots(base, args.source)
    else:
        listing = app.folder_preview(base)
        excluded.update(listing["skipped"])
        paths = []
        for name in listing["folders"]:
            path = str(Path.home().resolve() / name)
            try:
                inspect_roots(base, [path])
                paths.append(path)
            except (ValueError, OSError):
                excluded["unavailable_root"] += 1
        roots = inspect_roots(base, paths) if paths else []
    formats = sorted(DOCUMENTS)
    if importlib.util.find_spec("pypdf") is not None:
        formats.append(".pdf")
    plan = dict(state="preview", workspace=str(base), roots=roots, formats=formats,
                expires=int(time.time()) + LIFETIME, nonce=secrets.token_hex(16))
    loop.atomic_json(state, plan)
    return dict(state="preview", roots=[r["path"] for r in roots], formats=formats, excluded=dict(excluded),
                confirm=continuity.fingerprint(plan)[:24] if roots else None, source_content_read=False,
                next="先展示范围和用途，等本人明确同意本轮读取并建库。只盘点、跳过或没回答都不读正文。"
                     if roots else "没有可选的普通资料目录。直接从口述开始。")


def inventory(app, base, vault, stage, plan):
    by_path = {Path(r["path"]): r for r in plan["roots"]}
    records, skipped = [], Counter()

    def collect(root, path, relative, info):
        suffix = path.suffix.casefold()
        if suffix not in plan["formats"]:
            skipped["缺少 PDF 解析器" if suffix == ".pdf" else "仅列文件信息"] += 1
        elif info.st_size > loop.MAX_FILE_BYTES:
            skipped["超过单文件上限"] += 1
        elif getattr(info, "st_file_attributes", 0) & (0x1000 | 0x40000 | 0x400000):
            skipped["云端文件尚未下载"] += 1
        else:
            records.append(dict(root_id=by_path[root]["root_id"], root_label=root.name,
                                path=str(path), relative_path=relative.as_posix(),
                                size_bytes=info.st_size, mtime_ns=info.st_mtime_ns,
                                st_dev=info.st_dev, st_ino=info.st_ino,
                                parser="pypdf" if suffix == ".pdf" else scan.format_kind(path)[1]))

    data = catalog.run(selection(list(by_path)), base, vault, stage, local=app.local, clean=app.clean,
                       put=app.put, publish_generated=app.publish_generated, collect=collect)
    for name, count in data["skipped"].items():
        skipped[catalog.REASONS.get(name, name)] += count
    return dict(plan, state="running", records=records, index=data["index"], files=data["files"],
                counts=data["counts"], complete=data["complete"], skipped=dict(skipped))


def classify(relative, label, text):
    category = scan.classify(relative, "")[0]
    if category in ("待确认", "参考资料"):
        if scan.SELF_STATEMENT_RE.search(text[:2048]):
            return "个人背景"
        category = scan.classify(Path(""), text[:2048])[0]
        if category == "待确认":
            category = scan.classify(relative, label)[0]
    return category


def linked_chats(app, stage):
    paths = set()
    folder = app.local(stage, "wechat-exports")
    for entry in folder.glob("*.json"):
        for batch in scan.read_json(app.local(folder, entry.name)).values():
            paths.add(Path(batch["path"]))
    return paths


def read_document(app, stage, plan, row, library, linked):
    key = row["path"]
    if Path(key) in linked or re.search(r"聊天记录|微信导出|wechat[-_ ]?export", key, re.I):
        return "聊天导出另行处理"
    previous = library.get(key)
    if previous and (not previous.get("auto_library") or previous.get("project") or previous.get("origin")):
        return "已单独管理，保留原归属"
    try:
        path = scan.validate_scope_record(plan, row)
        if catalog.hidden(path):
            return "隐藏文件"
        raw = bridge._read(path, {k: row[k] for k in app.STAMP})
        scan.validate_scope_record(plan, row)
        text = loop.document_text(raw, path.suffix.casefold())
    except (ValueError, OSError, RuntimeError, zlib.error, EOFError, LookupError):
        return "文件变化、访问受限或解析失败"
    if not text.strip():
        return "没有可读文字"
    if wechat_exports.NATIVE.search(text.replace("\r\n", "\n")) or re.search(r"(?im)^source: *wechat\s*$", text):
        return "聊天导出另行处理"
    if scan.SECRET_LINE_RE.search(text) or PRIVATE.search(text):
        return "疑似敏感正文，未保存"
    # Retain just the extracted text, never embedded objects or a second Office/PDF container.
    data = text.encode("utf-8")
    if len(data) > loop.MAX_FILE_BYTES:
        return "展开文字超过上限"
    sha = loop.digest_bytes(data)
    relative = f"auto-text/{sha}.txt"
    target = app.local(stage, relative)
    if not target.exists():
        loop.atomic_write(target, data)
    entry = dict(raw_path=relative, source_hash=sha, source_id="auto:" + key, title=path.stem)
    record = dict(row, source_kind="document",
                  category_candidate=classify(Path(row["relative_path"]), row["root_label"], text))
    item = app.digest(entry, stage, record, scoped=False)
    item.update(auto_library=True, project=None)
    for number, line in enumerate(text.splitlines(), 1):
        if scan.SELF_STATEMENT_RE.search(line):
            item["candidate_line"] = number
            item["candidate"] = re.split(r"[。！？\n]", scan.redacted_line(line), maxsplit=1)[0][:56]
            break
    library[key] = item
    return "reused" if previous == item else "imported"


def learn(app, base, library, records, counts):
    items = [library[r["path"]] for r in records if r["path"] in library
             and library[r["path"]].get("auto_library") and not library[r["path"]].get("project")
             and app.status(library[r["path"]]) == "可回查"]
    groups = Counter(item["category"] for item in items)
    recent = sorted(items, key=lambda item: item["stamp"][0], reverse=True)
    selected = next((item for item in recent if item.get("candidate_line")), None)
    question = "最近你最想让我帮你完成哪件事？"
    evidence = []
    if selected:
        line = selected["candidate_line"]
        example = app.clean(selected["candidate"], 56)
        question = f"《{app.clean(selected['title'], 45)}》里提到“{example}”，这是你现在的情况吗？"
        evidence.append(f"- {app.clean(selected['folder'])} · {selected['id']} · L{line}，自述归属待确认。")
    elif recent:
        selected = next((item for item in recent if item["category"] == "当前项目"), recent[0])
        question = f"《{app.clean(selected['title'], 45)}》是你最近在做的事吗？"
    for item in recent[:5]:
        evidence.append(f"- {app.clean(item['folder'])} · {item['id']} · {item['category']}（推测）")
    lines = ["# 了解我 · 待核对", "", "本轮文档的线索可能来自别人，只有你确认的内容才记入「关于我」。",
             "在 [[资料地图]] 按编号查出处，在 [[电脑清单]] 查看其他资料。", "",
             "## 这批资料", "", *[f"- {k} · {n} 份" for k, n in groups.most_common()],
             "", *evidence, "", "## 先聊一件事", "", question, "", "## 本次跳过", "",
             *[f"- {app.clean(k)} · {v}" for k, v in counts.items()], ""]
    return app.publish_generated(base, PAGE, "\n".join(lines)), question, dict(groups)


def process(app, base, stage, state, job, progress):
    records = job["records"]
    library = app.current(stage)
    skipped = Counter(progress["skipped"])
    linked = linked_chats(app, stage)
    while progress["offset"] < len(records):
        size = 0
        for row in records[progress["offset"]:progress["offset"] + scan.MAX_ALLOWED_FILES]:
            if size + row["size_bytes"] > scan.MAX_ALLOWED_TOTAL_BYTES:
                break
            if time.time() > job["expires"]:
                raise ValueError("本次授权已过期，请重新预览")
            size += row["size_bytes"]
            outcome = read_document(app, stage, job, row, library, linked)
            if outcome in ("imported", "reused"):
                progress[outcome] += 1
                progress["accepted"].append(progress["offset"])
            else:
                skipped[outcome] += 1
            progress["offset"] += 1
        progress.update(skipped=dict(skipped), batches=progress["batches"] + 1)
        loop.atomic_json(app.local(stage, "library.json"), library)
        loop.atomic_json(state, progress)
    report = dict(files_examined=job["files"], selected=progress["imported"] + progress["reused"],
                  discovery_budget_reached=False)
    accepted = [records[i] for i in progress["accepted"]]
    index = app.render(base, library, report, skipped, reviewed={row["path"] for row in accepted})
    page, question, groups = learn(app, base, library, accepted, skipped)
    result = dict(state="done", files=job["files"], counts=job["counts"], inventory_complete=job["complete"],
                  imported=progress["imported"], reused=progress["reused"], skipped=dict(skipped),
                  batches=progress["batches"], catalog=job["index"], map=index, categories=groups,
                  profile_candidate=page, question=question, profile_changed=False)
    loop.atomic_json(state, result)
    return result


def run(args, app, base, vault, stage):
    if args.source and (args.confirm is not None or args.status or args.cancel or args.resume is not None):
        raise ValueError("请先单独预览范围，不可同时变更目录和使用授权")
    if args.only and args.confirm is None:
        raise ValueError("缩小范围请同时使用本次自动建库确认码")
    state = app.local(stage, "auto-library.json")
    listing = app.local(stage, "auto-files.json")
    saved = scan.read_json(state) if state.exists() else {"state": "idle"}
    if args.cancel:
        loop.atomic_json(state, {"state": "cancelled"})
        if listing.exists():
            loop.atomic_json(listing, {})
        return {"state": "cancelled"}
    if args.status:
        if saved["state"] == "done":
            return saved
        if saved.get("expires", float("inf")) < time.time():
            return dict(state="expired")
        return {k: saved[k] for k in ("state", "offset", "batches", "resume", "expires") if k in saved}
    if args.confirm is None and args.resume is None:
        if saved["state"] == "running" and saved["expires"] >= time.time():
            raise ValueError("上次自动建库未完成。用 --status 核对，继续或取消后再开始新任务。")
        loop.atomic_json(state, {"state": "idle"})
        return preview(args, app, base, state)
    if saved.get("workspace") != str(base) or saved.get("expires", 0) < time.time():
        raise ValueError("没有本轮有效的自动建库授权，请重新预览")
    if args.confirm is not None:
        if (saved["state"] != "preview" or not saved["roots"]
                or args.confirm != continuity.fingerprint(saved)[:24]):
            raise ValueError("请核对本次自动建库范围和编号，盘点或其他授权不能代用")
        selected = args.only or list(range(1, len(saved["roots"]) + 1))
        if not all(1 <= i <= len(saved["roots"]) for i in selected):
            raise ValueError("请选择已展示的目录序号")
        approved = [r for i, r in enumerate(saved["roots"], 1) if i in selected]
        current = inspect_roots(base, [r["path"] for r in approved])
        if len(current) != len(approved) or any(a != dict(b, label=a["label"]) for a, b in zip(current, approved)):
            raise ValueError("目录身份已改变，请重新预览并确认")
        loop.atomic_json(state, dict(state="interrupted"))
        job = inventory(app, base, vault, stage, dict(saved, roots=current))
        loop.atomic_json(listing, job)
        saved = dict(state="running", workspace=str(base), expires=job["expires"],
                     resume=continuity.fingerprint(job)[:24], offset=0, batches=0,
                     imported=0, reused=0, accepted=[], skipped=job["skipped"])
        loop.atomic_json(state, saved)
    else:
        if saved["state"] != "running" or args.resume != saved["resume"]:
            raise ValueError("没有匹配的未完成批次")
        job = scan.read_json(listing)
        if (continuity.fingerprint(job)[:24] != args.resume
                or inspect_roots(base, [r["path"] for r in job["roots"]]) != job["roots"]):
            raise ValueError("目录或文件清单已变化，须重新预览并确认")
    result = process(app, base, stage, state, job, saved)
    loop.atomic_json(listing, {})
    return result
