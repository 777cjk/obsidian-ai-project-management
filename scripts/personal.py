"""Confirmed personal context and reusable standards in editable Markdown."""
from __future__ import annotations

import re
import continuity
import profile_scan as scan

START = "<!-- assistant:personal:start -->"
END = "<!-- assistant:personal:end -->"
LABELS = {"role": "日常职责", "focus": "近期目标", "minutes": "每天可用分钟", "preference": "协作偏好"}
KINDS = (("活动通知", "行前通知"),)
RULES = "<!-- assistant:active-standards -->"


def validate(text, limit):
    if (not text.strip() or len(text) > limit or not text.isprintable()
            or scan.SECRET_LINE_RE.search(text) or START in text or END in text):
        raise ValueError(f"请用不含敏感字段的单行文字，最多 {limit} 字")


def minutes(value):
    if not str(value).isascii() or not str(value).isdigit() or not 1 <= int(value) <= 1440:
        raise ValueError("请填写 1 到 1440 的整分钟数")
    return int(value)


def parse_about(text):
    """Do not treat other notes, templates or inferred statements as confirmed."""
    if START not in text and END not in text:
        return {}
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) >= text.index(END):
        raise ValueError("请先核对「关于我」中的确认区，原笔记已保留")
    block = text.split(START)[1].split(END)[0].strip()
    result = {}
    for line in block.splitlines():
        for key, label in LABELS.items():
            prefix = "- " + label + "　"
            if line.startswith(prefix) and key not in result:
                value = line[len(prefix):]
                validate(value, 360)
                result[key] = minutes(value) if key == "minutes" else value
                break
        else:
            raise ValueError("确认区有不能辨认的手写内容，先核对「关于我」，不会覆盖")
    return result


def proposal(path, raw, after, action, confirm):
    token = continuity.fingerprint([str(path), raw, after, action])[:24]
    if confirm is not None and confirm != token:
        raise ValueError("内容或选择已经变化，请重新预览，勿照搬上次的确认编号")
    return token


def profile(args, path, *, read, put, clean):
    raw = read(path)
    before = parse_about(raw)
    after = before.copy()
    for key in LABELS:
        value = getattr(args, key, None)
        if key in args.clear:
            if value is not None:
                raise ValueError("不能同时设置和停用同一项")
            after.pop(key, None)
        elif value is not None:
            validate(str(value), 160)
            after[key] = minutes(value) if key == "minutes" else clean(value, 160)
    if before == after and args.confirm is None:
        return {"profile": before, "changed": False, "source": path.name}
    token = proposal(path, raw, after, "profile", args.confirm)
    if args.confirm is None:
        return {"before": before, "after": after, "confirm": token, "changed": False,
                "next": "由本人确认后用相同内容加 --confirm 编号。只改关于我的确认区。"}
    lines = ["- " + label + "　" + str(after[k]) for k, label in LABELS.items() if k in after]
    block = "\n".join([START, *lines, END])
    revised = (raw.split(START)[0] + block + raw.split(END)[1] if START in raw
               else raw.rstrip("\n") + "\n\n## 允许助理复用的资料\n\n" + block + "\n")
    if read(path) != raw or parse_about(revised) != after:
        raise ValueError("关于我有新改动，请重新预览")
    put(path, revised)
    return {"profile": after, "source": path.name, "changed": True, "readback": True}


def resolve_kind(vault, kind, note):
    if not kind:
        return None
    if note(vault, "工作标准", kind).is_file():
        return kind
    for group in KINDS:
        if kind in group:
            found = [k for k in group if note(vault, "工作标准", k).is_file()]
            if len(found) == 1:
                return found[0]
    return kind


def active(entry, heading):
    if not entry:
        return []
    if not continuity.valid_entry(entry, heading):
        raise ValueError("同名工作标准有手写内容，请先核对，保留原件")
    body = entry.partition("<!-- entry ")[2].partition("\n\n")[2].rstrip()
    if not body:
        raise ValueError("工作标准格式不完整，请核对原件")
    if body.startswith(RULES):
        lines = body.splitlines()[1:]
        if any(not line.startswith("- ") for line in lines):
            raise ValueError("工作标准中有手写内容，请先复核")
        values = [line[2:] for line in lines]
    else:
        values = [body.split("\n\n来自 [[", 1)[0].strip()]
    for value in values:
        validate(value, 1200)
    return values


def manage(args, vault, *, note, read, latest, clean, append):
    kind = resolve_kind(vault, args.kind, note)
    path = note(vault, "工作标准", kind)
    raw = read(path)
    items = active(latest(path), clean(kind))
    updated = list(items)
    if args.add is not None:
        validate(args.add, 220)
        text = clean(args.add, 220)
        if text not in items:
            updated.append(text)
    elif args.remove is not None:
        if not 1 <= args.remove <= len(items):
            raise ValueError("请先查阅当前标准，序号从 1 开始")
        updated.pop(args.remove - 1)
    if len(updated) > 12 or sum(map(len, updated)) > 1100:
        raise ValueError("标准较多，请先核对并合并同类做法，每类最多 12 条、合计 1100 字")
    if updated == items and args.confirm is None:
        return {"kind": kind, "rules": items, "changed": False}
    token = proposal(path, raw, updated, ["standards", args.kind, args.add, args.remove], args.confirm)
    if args.confirm is None:
        return {"kind": kind, "before": items, "after": updated, "changed": False, "confirm": token,
                "next": "核对适用类型和保留项，得到本人确认才加 --confirm。停用后仍保留历史。"}
    body = "\n".join([RULES, *["- " + value for value in updated]])
    append(path, kind, body, raw)
    if active(latest(path), clean(kind)) != updated:
        raise ValueError("标准回读不符，请先查看历史，不要重放")
    return {"kind": kind, "rules": updated, "changed": True, "readback": True}
