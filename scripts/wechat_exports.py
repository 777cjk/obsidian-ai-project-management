"""Read-only queries over explicitly linked WeChat forwards. Never open the live chat store."""
from __future__ import annotations

from datetime import datetime
import io
from pathlib import Path
import re
import struct
import zipfile
import zlib

import continuity
import ingest_bridge as bridge
import knowledge_loop as loop
import profile_scan as scan

# Mac merged forward and WeChatBridge Obsidian output, both minute-precision.
NATIVE = re.compile(r"^·([^\n]+)\n(\d{4}年\d{1,2}月\d{1,2}日 \d\d:\d\d)\n", re.M)
NOTE = re.compile(r"^\*\*(.+?)\*\* · (\d{4}-\d\d-\d\d \d\d:\d\d)\n", re.M)
MAX_TEXT = 4 * 1024 * 1024
MAX_FILE = 128 * 1024 * 1024
MAX_BATCHES = 100
MAX_ROWS = 10000
ERRORS = (ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile, RuntimeError, zlib.error, struct.error, EOFError)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def transcript(data, suffix):
    if suffix == ".zip":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            choices = [i for i in archive.infolist() if i.filename.split("/")[-1] == "聊天记录.txt"]
            check(len(choices) == 1, "需含唯一的聊天记录.txt，请检查合并转发包")
            item = choices[0]
            check(0 < item.file_size <= MAX_TEXT and not item.flag_bits & 1
                  and item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                  "聊天文本过大或不可直接读取")
            # Never extract files, follow attachment links, or process embedded media.
            with archive.open(item) as stream:
                data = stream.read(MAX_TEXT + 1)
    check(0 < len(data) <= MAX_TEXT, "只读取 4 MiB 内的聊天文本，请分批")
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    check("\0" not in text, "不是可读的聊天文本")
    expected = None
    if suffix == ".md":
        head, separator, body = text.partition("\n## 聊天记录\n")
        count = re.search(r"^messages: ([0-9]+)$", head, re.M)
        check(separator and head.startswith("---\n") and "\nsource: WeChat\n" in head and count,
              "微信流笔记缺少来源、消息数或正文")
        expected = int(count[1])
        text = body.lstrip("\n")
        pattern, fmt = NOTE, "%Y-%m-%d %H:%M"
    else:
        pattern, fmt = NATIVE, "%Y年%m月%d日 %H:%M"
    matches = []
    for match in pattern.finditer(text):
        check(len(matches) < MAX_ROWS, "消息超过一万条，请分批")
        matches.append(match)
    check(matches and matches[0].start() == 0,
          "无法确认微信消息边界，保留原件并检查格式或分批")
    check(expected is None or len(matches) == expected, "笔记条数与正文不符，未关联")
    rows = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end].strip()
        check(body and m[1].strip(), "存在空消息或发言人缺失，请核对原文")
        stamp = datetime.strptime(m[2], fmt).strftime("%Y-%m-%d %H:%M")
        rows.append((stamp, m[1], body))
    return rows


def inspect(value, base):
    path = loop.lexical_path(value)
    suffix = path.suffix.lower()
    check(suffix in (".zip", ".md", ".txt") and not scan.denied_path(path, Path(path.anchor))[0],
          "只接受独立的微信合并转发 ZIP、原生 TXT 或微信流 Markdown")
    loop.reject_source_workspace_overlap(path, base)
    info = bridge._inspect(path)
    check(0 < info.st_size <= (MAX_FILE if suffix == ".zip" else MAX_TEXT), "文件过大，请分批")
    raw = bridge._read(path, bridge._identity(info))
    try:
        rows = transcript(raw, suffix)
    except (UnicodeError, zipfile.BadZipFile, RuntimeError, zlib.error, struct.error, EOFError) as exc:
        raise ValueError("请核对合并转发包和 UTF-8 文本格式") from exc
    dates = [r[0] for r in rows]
    return dict(path=str(path), sha256=loop.digest_bytes(raw), content=continuity.fingerprint(rows), count=len(rows),
                start=min(dates), end=max(dates), kind=suffix[1:]), rows


def bindings(stage, project, local):
    path = local(stage, "wechat-exports/" + loop.digest_text(project) + ".json")
    files = scan.read_json(path) if path.exists() else {}
    check(isinstance(files, dict) and len(files) <= MAX_BATCHES, "微信来源目录无效")
    for key, meta in files.items():
        check(isinstance(meta, dict) and isinstance(meta.get("path"), str)
              and key == loop.digest_text(meta["path"])[:16]
              and isinstance(meta.get("content"), str)
              and type(meta.get("count")) is int and 0 < meta["count"] <= MAX_ROWS,
              "微信来源记录无效，请先还原关联目录")
    return path, files


def link(args, base, vault, stage, local):
    path, previous = bindings(stage, args.project, local)
    files = previous.copy()
    for key in args.remove:
        check(key in files, "找不到要解除的批次")
        del files[key]
    added = []
    for value in args.source:
        metadata, _ = inspect(value, base)
        key = loop.digest_text(metadata["path"])[:16]
        check(key not in added, "本次选择了重复路径")
        files[key] = metadata
        added.append(key)
    check(len(files) <= MAX_BATCHES, "每个事项最多关联 100 份导出")
    check(len({x["content"] for x in files.values()}) == len(files), "存在发言人、时间和正文完全相同的批次，请只选一份")
    check(sum(x["count"] for x in files.values()) <= MAX_ROWS, "每个事项最多一万条，请按事项拆分")
    code = continuity.fingerprint([str(base), args.project, previous, files])[:20]
    changed = files != previous
    if args.confirm is not None:
        check(code == args.confirm and changed, "预览已过期或没有变化，请重新核对")
        loop.atomic_json(path, files)
        check(scan.read_json(path) == files, "关联读回失败")
    return dict(project=args.project, preview=args.confirm is None, changed=changed,
                confirm=code if changed and args.confirm is None else None, removed=args.remove,
                batches=[dict(batch=k, **v) for k, v in files.items()],
                messages=sum(v["count"] for v in files.values()),
                rule="只登记原件路径、指纹与范围。消息按导出批次计数，重叠可能重复。未导入附件。")


def extract(row, index, query=None):
    when, sender, body = row
    if scan.SECRET_LINE_RE.search(sender + "\n" + body):
        return dict(number=index + 1, at=when, withheld=True)
    pos = body.lower().find(query.lower()) if query else 0
    start = max(0, pos - 80)
    return dict(number=index + 1, at=when, sender=sender[:120], text=body[start:start + 480],
                offset=start, clipped=start > 0 or len(body) > 480, sender_clipped=len(sender) > 120)


def read(stage, project, local, query=None, page=None, limit=5):
    _, files = bindings(stage, project, local)
    if not files:
        return None
    if query is not None:
        query = query.strip()
        check(query and len(query) <= 300 and not scan.SECRET_LINE_RE.search(query),
              "微信查询请用不含敏感信息的 1 到 300 个字符")
    matches, failed, available = [], [], 0
    for key, meta in files.items():
        try:
            actual, rows = inspect(meta["path"], stage.parent)
            check(actual == meta and key == loop.digest_text(actual["path"])[:16], "来源已变化")
        except ERRORS:
            failed.append(key)
            continue
        available += len(rows)
        if query is None:
            continue
        for i, row in enumerate(rows):
            if query.lower() in row[2].lower() and not scan.SECRET_LINE_RE.search(row[1] + "\n" + row[2]):
                context = dict(batch=key, sha256=meta["sha256"], message=extract(row, i, query),
                               before=extract(rows[i-1], i-1) if i else None,
                               after=extract(rows[i+1], i+1) if i+1 < len(rows) else None)
                matches.append((row[0], key, i, context))
    matches.sort(key=lambda x: x[:3], reverse=True)
    start = ((page or 1) - 1) * limit
    hits = [item[-1] for item in matches[start:start + limit]]
    clipped = any(part and (part.get("clipped") or part.get("sender_clipped") or part.get("withheld"))
                  for hit in hits for part in (hit["message"], hit["before"], hit["after"]))
    return dict(revision=continuity.fingerprint(files), batches=len(files), unavailable=failed,
                truncated=clipped or start + limit < len(matches) or bool(start and matches),
                messages=available, total_matches=len(matches), hits=hits,
                next_page=(page or 1) + 1 if start + limit < len(matches) else None,
                rule="仅限关联导出的文字，发言人是显示名，时间按原件分钟。可能有重复、缺失、隐藏或截断。"
                     "前后文限同批次，跨批同分钟顺序未知。另查后续更正，不能凭排序断定有效或代为执行。")
