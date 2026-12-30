"""Compare a saved handoff with the complete matched evidence, not just the top hits."""
from __future__ import annotations

import json
import re

import knowledge_loop as loop

RECORD = re.compile(r"^<!-- evidence ([0-9a-f]{64}) -->$", re.M)
# Suggest a draft only for a short, unambiguous confirmation in the named matter.
WHEN = (r"(?:本周|下周|周|星期)[一二三四五六日天](?:早上|上午|中午|下午|晚上)?"
        r"(?:[一二两三四五六七八九十]{1,3}|[012]?\d)(?:点(?:半|[一二三四五六七八九十\d]{1,3}分)?|[:：][0-5]\d)")


def fingerprint(data):
    return loop.digest_text(json.dumps(data, sort_keys=True, ensure_ascii=False))


def valid_entry(entry, heading):
    prefix, marker, rest = entry.partition("<!-- entry ")
    header, gap, body = rest.partition("\n\n")
    return bool(marker and gap and prefix.rstrip() == "# " + heading
                and header.startswith(loop.digest_text(body)[:20] + " -->\n## ")
                and len(header.splitlines()) == 2)


def current_text(entry):
    # A historical declaration in a save receipt may since have been revoked.
    # Only the current 工作标准 file determines which rules are still active.
    return entry.split("\n\n复用范围　", 1)[0][:2400]


def previous(handoff, stage, local):
    found = RECORD.search(handoff)
    if not found:
        return None
    path = local(stage, "reviews/" + found[1] + ".json")
    if path.is_file():
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(record, dict) and fingerprint(record) == found[1]:
                return record
        except (OSError, ValueError):
            pass
    return {}


def compare(handoff, before, now, hits):
    if not handoff:
        return [], []
    warnings = []
    if before is None:
        # Older workspaces recorded references but not the set of evidence reviewed.
        cited = set(re.findall(r"^- ([0-9a-f]{12} · [0-9a-f]{10}) · ", handoff, re.M))
        old = {h["id"]: h["version"] for h in hits if h["ref"].replace("@", " · ") in cited}
        if now["card"] or now["legacy"]:
            warnings.append("旧交接未记录外部知识库版本，请先核对。")
    else:
        old = before.get("refs", {})
        if not before:
            warnings.append("上次复核记录丢失或已变动，需重新确认依据。")
        if before.get("card") != now["card"]:
            warnings.append("原项目卡有变化，先读最新决定，再处理上次交接。")
        if before.get("legacy") != now["legacy"]:
            warnings.append("旧知识库的版本已变化，请重核已审核资料。")
        if before.get("profile") != now["profile"]:
            warnings.append("已关联的个人背景有变动，请核对适用范围。")
        if before.get("links") != now["links"]:
            warnings.append("关联范围发生变化，请核对项目与简称。")
        if before.get("gaps") != now["gaps"]:
            warnings.append("资料覆盖范围发生变化，请核对未读项。")
        if old.keys() - now["refs"].keys():
            warnings.append("上次匹配的材料有缺失或不再匹配，先核对出处。")
    changes = [h for h in hits if old.get(h["id"]) != h["version"]]
    if changes:
        warnings.append(f"有 {len(changes)} 份新增或改版的相关材料。已暂停旧待办，请核对变更。")
    return warnings, changes


def revision_draft(project, changes):
    """No decisions or writes. Avoid generalizing from a name or a timestamp alone."""
    if len(changes) != 1 or len(project) < 3:
        return None
    hit = changes[0]
    if not hit.get("single_statement"):
        return None
    line, text = hit["lines"][0]
    confirm = re.fullmatch(
        re.escape(project) + r"[，,：: ]*(?:客户)?已(?:经)?确认(?:改到|改为|调整为|改至|变更为)"
        + r"(" + WHEN + r")[。！!]?(?:取消(?:原定|原来)?(?:周[一二三四五六日天])?安排[。！!]?)?", text)
    if not confirm:
        return None
    return {"text": f"{project}时间已调整为{confirm[1]}，请按新时间安排。",
            "source": hit["source"], "line": line, "ref": hit["ref"],
            "status": "待核对的草稿，未保存、未发送"}
