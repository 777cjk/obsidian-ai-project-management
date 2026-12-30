"""Local adoption receipts for one exact draft. The caller owns the workspace lock."""

import hashlib
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import continuity
import knowledge_loop

LABEL = {"used": "实际采用", "unused": "没用这版", "unknown": "还不清楚"}
LIMIT = 20


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _verify(artifact, vault, local):
    if not artifact or artifact.get("matches_record") is not True:
        raise ValueError("先核对当前成果和事项记录")
    path = local(vault, artifact["path"])
    if not path.is_relative_to(vault / "成果") or path.suffix.lower() != ".md" or not path.is_file():
        raise ValueError("找不到已登记的 Markdown 成果")
    raw = path.read_bytes()
    if not knowledge_loop.decode_text(raw).strip() or hashlib.sha256(raw).hexdigest() != artifact["sha256"]:
        raise ValueError("成果已变化，请重新接续核对")


def _latest(project, artifact, vault, local):
    # The path matters even if two drafts happen to contain identical bytes.
    version = _hash("\0".join([project, artifact["path"], artifact["sha256"]]))
    folder = local(vault, Path("复盘") / version[:24])
    header = (f"# {project} · 使用反馈\n\n"
              f"[打开这版成果](../../{quote(artifact['path'])}) · {artifact['sha256']}\n\n")
    files = []
    if folder.exists():
        files = sorted(p.name for p in folder.iterdir()
                       if re.fullmatch(r"[0-9]{8}-[0-9a-f]{20}\.md", p.name))
    if not files:
        return folder, header, 1, None
    path = local(folder, files[-1])
    text = path.read_text(encoding="utf-8")
    lines = text[len(header):].splitlines()
    if (not text.startswith(header) or path.stem[9:] != _hash(text)[:20]
            or len(lines) != 3 or not _time(lines[0]) or lines[1] not in LABEL.values()
            or not lines[2].startswith("本人反馈　") or len(lines[2]) > 485
            or (len(files) > 1 and files[-2][:8] == files[-1][:8])):
        raise ValueError("这版反馈有手工改动，请先核对原文")
    stamp, label, note = lines
    outcome = next(k for k, v in LABEL.items() if v == label)
    return folder, header, int(path.name[:8]) + 1, {
        "feedback": path.relative_to(vault).as_posix(), "outcome": outcome,
        "recorded_at": stamp, "note": note.removeprefix("本人反馈　"),
    }


def current_receipt(project, artifact, vault, local):
    """Never carry feedback over to a different draft or silently use altered notes."""
    try:
        receipt = _latest(project, artifact, vault, local)[-1]
        if receipt and _time(receipt["recorded_at"]) > datetime.now().astimezone():
            raise ValueError("反馈日期需要核对")
        return receipt
    except (ValueError, OSError):
        return {"state": "review", "question": "请先核对这一稿的使用反馈，暂不引用。"}


def record(context, vault, *, outcome, note, revision, local, clean, put):
    """Call with a fresh full resume under the lock and the user's explicit observation."""
    if outcome not in LABEL or not isinstance(note, str) or not note.strip() or len(note) > 240:
        raise ValueError("请说明是否采用，并用 1 到 240 字记下本人反馈")
    note = clean(note)
    if (not note or note == "（已省略敏感内容）" or "\x00" in note
            or re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)|\S+@\S+\.\S+", note)):
        raise ValueError("请先去掉反馈里的敏感信息")
    if not revision or revision != context.get("revision") or not re.fullmatch("[0-9a-f]{64}", revision):
        raise ValueError("请先用完整 resume 核对同一事项和版本")
    if any(context.get(k) for k in ("project_candidates", "requires_review", "task_conflicts",
                                    "coverage", "stale", "changed_count")):
        raise ValueError("事项或依据还有变化、歧义或冲突，先核对再记录")
    project, artifact = context["project"], context["current_artifact"]
    _verify(artifact, vault, local)
    card = local(vault, Path("事项") / f"{project}-{_hash(project)[:8]}.md")
    if not context.get("history") or card != Path(context["history"]) or not card.is_file():
        raise ValueError("请核对事项归属")
    prefix, marker, rest = card.read_text(encoding="utf-8").partition("<!-- entry ")
    handoff = (prefix + marker + rest.partition("<!-- entry ")[0]).rstrip()
    link = f"[打开这版成果](../{quote(artifact['path'])}) · {artifact['sha256'][:12]}"
    step = re.search(r"^\*\*下一步\*\*　(.+)$", handoff, re.M)
    master = context.get("external", {}).get("card")
    if (not marker or continuity.current_text(handoff) != context.get("handoff") or link not in handoff.splitlines()
            or not step or (master and master.get("next_action") != step[1])):
        raise ValueError("事项与当前成果不一致，请重新核对")
    folder, header, sequence, previous = _latest(project, artifact, vault, local)
    if previous and (previous["outcome"], previous["note"]) == (outcome, note):
        return dict(previous, project=project, state="unchanged", readback=True)
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    text = f"{header}{stamp}\n{LABEL[outcome]}\n本人反馈　{note}\n"
    path = local(folder, f"{sequence:08d}-{_hash(text)[:20]}.md")
    if path.exists():
        raise ValueError("反馈文件已存在，请先核对")
    put(path, text)
    return dict(project=project, state="recorded", readback=True, recorded_at=stamp,
                feedback=path.relative_to(vault).as_posix(), outcome=outcome, note=note)


def _time(value):
    try:
        return datetime.fromisoformat(value).astimezone() if value else None
    except (ValueError, TypeError, OverflowError):
        return None


def week(rows, vault, *, local, days=7, now=None):
    """Summarize the latest draft per matter, never attributing sales or impact."""
    if not 1 <= days <= 365:
        raise ValueError("复盘天数应在 1 到 365 之间")
    now = now or datetime.now().astimezone()
    if now.tzinfo is None:
        now = now.astimezone()
    first = now.date() - timedelta(days=days - 1)
    latest = {}
    for row in rows:
        previous = latest.get(row["project"])
        if not previous or (_time(row.get("saved_at")) or now) > (_time(previous.get("saved_at")) or now):
            latest[row["project"]] = row

    counts = dict(written=0, used=0, unused=0, unknown=0, review=0)
    items, progress = [], []
    for project, row in latest.items():
        artifact = row.get("current_artifact")
        saved = _time(row.get("saved_at"))
        feedback = None
        ready = row["state"] == "ready"
        try:
            if artifact:
                feedback = _latest(project, artifact, vault, local)[-1]
            if ready:
                _verify(artifact, vault, local)
        except (ValueError, OSError):
            ready = False
        recorded = _time(feedback["recorded_at"]) if feedback else None
        recent = [t for t in (saved, recorded) if t and t <= now and first <= t.astimezone(now.tzinfo).date()]
        changed = _time(row.get("progress_at"))
        if changed and ready and changed <= now and first <= changed.astimezone(now.tzinfo).date():
            progress.append((changed, dict(project=project, recorded_at=row["progress_at"],
                             result=(row.get("result") or "")[:160], status=row.get("status"))))
        if not recent:
            continue
        if not ready or (recorded and recorded > now):
            counts["review"] += 1
            item = dict(project=project, state="review", question="先核对事项、成果和反馈原文。")
        else:
            counts["written"] += int(saved in recent)
            outcome = feedback["outcome"] if feedback else "unknown"
            counts[outcome] += 1
            item = dict(project=project, state="ready", result=(row.get("result") or "")[:160],
                        artifact=artifact["path"], saved_at=row.get("saved_at"), outcome=outcome,
                        note=None, feedback=None, recorded_at=None,
                        question={"used": "用过后，看到了什么具体变化？",
                                  "unused": "这版哪里没用上？",
                                  "unknown": "这版实际用过吗？"}[outcome])
            if feedback:
                item.update(feedback)
        items.append((max(recent), item))
    items.sort(key=lambda x: x[0], reverse=True)
    progress.sort(key=lambda x: x[0], reverse=True)
    return {"progress": [item for _, item in progress[:LIMIT]], "progress_total": len(progress),
            "days": days, "from": first.isoformat(), "through": now.date().isoformat(),
            "counts": counts, "total": len(items), "truncated": len(items) > LIMIT,
            "items": [item for _, item in items[:LIMIT]]}
