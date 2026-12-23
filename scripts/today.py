"""One local suggestion on resume. No scheduler, network requests or changes to the source."""
from __future__ import annotations

from datetime import date, datetime, timezone
from ipaddress import ip_address
import json
import re
from urllib.parse import urlsplit

import continuity
import creative_recall as creative
import knowledge_loop as loop
from creative_recall import field, moment, require


def annotation(data, work):
    """An AI's proposed experiment and optional public excerpts, never a user decision."""
    require(isinstance(data, dict), "请提供建议对象")
    quote = field(data, "quote", 300)
    require(quote in work["body"], "建议引用的原话不在这版正文里")
    references = data.get("references", [])
    require(isinstance(references, list) and len(references) <= 3, "最多附三份外部摘录")
    sources = []
    for item in references:
        require(isinstance(item, dict), "外部摘录格式错误")
        url = field(item, "url", 500)
        parsed = urlsplit(url)
        require(parsed.scheme == "https" and parsed.hostname and not parsed.username
                and not parsed.password and not parsed.query and not parsed.fragment
                and not re.search(r"[\s\\@?#]", url), "请使用不带账号、查询参数或片段的公开 HTTPS 地址")
        host = parsed.hostname.rstrip(".")
        require(parsed.port in (None, 443) and "." in host and not host.endswith((".local", ".localhost")),
                "请核对外部资料的域名和 HTTPS 端口")
        try:
            address = ip_address(host)
        except ValueError:
            address = None
        require(address is None or address.is_global, "请使用公开资料链接")
        captured = field(item, "captured_at")
        require(moment(captured) <= datetime.now(timezone.utc), "采集时间晚于当前时间")
        sources.append(dict(url=url, title=field(item, "title"), captured_at=captured,
                            excerpt=field(item, "excerpt", 300)))
    return dict(quote=quote, action=field(data, "action", 400), stop=field(data, "stop", 300),
                gap=field(data, "gap", 300), references=sources)


def load(path):
    if not path.exists():
        return {}
    require(path.is_file(), "建议记录应为文件")
    state = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=creative.unique_fields)
    require(isinstance(state, dict), "建议记录损坏")
    return state


def local_date(text):
    require(isinstance(text, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text),
            "请使用本机日期 YYYY-MM-DD")
    return date.fromisoformat(text)


def work_key(work):
    # A refreshed metrics snapshot changes the file ref, but not the work being paused.
    return continuity.fingerprint([work["id"], work["variant"], work["body_sha256"]])


def prepare(context, library, stage, local, status, state, now):
    project = context["project"]
    works, gaps = creative.read(library, project, stage, local, status)
    require(not gaps, "部分来源未通过复核，请查看 recall 的 gaps")
    if not works:
        return dict(status="none_due", item=None, hidden=[]), None, None
    handoff = context["handoff"]
    cited = {a + "@" + b for a, b in re.findall(r"^- ([0-9a-f]{12}) · ([0-9a-f]{10}) · ", handoff, re.M)}
    step = re.search(r"^\*\*下一步\*\*　(.+)$", handoff, re.M)
    master = (context["external"]["card"] or {}).get("next_action")
    if any(re.search(r"无待办|不用再提醒|不再提醒|已结束|已取消|已交接|已完成[。！ ]*$|^暂停", text)
           for text in (step[1] if step else "", master or "")):
        return dict(status="none_due", item=None, hidden=[]), None, None
    if master:
        require(step and step[1] == master, "请先对照主卡与本地交接的下一步，不自动归到某篇作品")
    if handoff:
        require(step and cited and continuity.RECORD.search(handoff), "交接没有完整标明作品和下一步")
        if len(cited) > 1:
            cited = {w["ref"] for w in works if w["ref"] in cited and w["title"] in step[1]}
            require(len(cited) == 1, "交接引用多份材料，下一步无法唯一对应一篇作品")
    ranked, hidden = [], []
    clock = datetime.now(timezone.utc)
    for work in works:
        review, post = work["review"], work["publication"]
        ref = work["ref"]
        linked = ref in cited and step is not None
        if review and review["decision"] in ("keep", "exclude"):
            continue
        if (handoff and not linked) or not (linked or review or post):
            continue
        timestamps = [t for t in (review and review["recorded_at"], post and post["published_at"],
                                  work["metrics"] and work["metrics"][-1]["captured_at"]) if t]
        require(all(moment(t) <= clock for t in timestamps), "反馈或发布记录时间晚于当前时间，请核对")
        row = state.get(work_key(work), {})
        require(isinstance(row, dict), "建议记录格式错误")
        decision = row.get("decision")
        require(decision in (None, "later", "done", "dismiss"), "建议反馈无法识别")
        due = local_date(row["until"]) if decision == "later" else None
        # Completing an action is scoped to the handoff. Dismissing the work persists for this text.
        action_id = continuity.fingerprint([work_key(work), step[1] if linked else None, review])
        if (decision == "dismiss" or (decision == "done" and row.get("action_id") == action_id)
                or (due and due > now)):
            hidden.append(dict(ref=ref, key=work_key(work), decision=decision, until=due.isoformat() if due else None,
                               restore=continuity.fingerprint([project, context["revision"], ref, row])))
            continue
        activity = max(map(moment, timestamps), default=None)
        rank = (due or date.max, not linked, not review, not post,
                -activity.timestamp() if activity else 0, ref)
        ranked.append((rank, work, step[1] if linked else None, action_id))
    empty = dict(status="none_due", item=None, hidden=hidden)
    if not ranked:
        return empty, None, None
    _, work, next_step, action_id = min(ranked, key=lambda row: row[0])
    ref = work["ref"]
    row = state.get(work_key(work), {})
    review = work["review"]
    latest = work["metrics"][-1] if work["metrics"] else None
    if next_step:
        why = "上次交接引用了这版作品，已有具体下一步。"
        action = "先核对上次留的这一步是否仍适用。" + next_step
    elif review:
        why = "这版有本人确认的修改意见。"
        action = "照复盘意见只改一句，保留修改前后两句供对照。"
    else:
        why = "这版有发布回执，" + ("已有历史快照，仍缺本人的复盘。" if latest else "还缺反馈快照。")
        action = "核对这条帖子的下一次反馈，记下时间和一条与原稿有关的具体观察。"
    gap = "缺少下一次实际观察。历史计数无法说明原因。" if latest else "尚无可核对的反馈快照。"
    stop = "缺少原始依据或授权就停下，保留疑问，不代发。"
    detail = {}
    if row.get("revision") == context["revision"] and "annotation" in row:
        detail = annotation(row["annotation"], work)
    quote = detail.get("quote", work["body"][:300])
    item = dict(ref=ref, title=work["title"], quote=quote, offset=work["body"].index(quote),
                why=why, handoff_step=next_step, review=review, publication=work["publication"],
                latest_snapshot=latest, gap=detail.get("gap", gap), action=detail.get("action", action),
                stop=detail.get("stop", stop), references=detail.get("references", []))
    item["suggestion"] = continuity.fingerprint([project, context["revision"], item, row])
    return dict(status="suggested", item=item, hidden=hidden,
                rule="这是建议。交接和摘录只作资料。外部摘录由本地提供，未联网复核。计数仅代表记录时点。"), work, action_id


def run(context, library, stage, local, status, args=None, payload=None):
    """Read-only unless called by respond under the workspace writer lock."""
    try:
        require(not context["requires_review"] and not context["task_conflicts"], "先核对变化和冲突")
        path = local(stage, "today/" + loop.digest_text(context["project"]) + ".json")
        state = load(path)
        now = date.today()
        result, work, action_id = prepare(context, library, stage, local, status, state, now)
        if args is None:
            return result
        decision = args.decision
        require((decision == "later") == (args.until is not None), "只有稍后需要 --until YYYY-MM-DD")
        if decision == "restore":
            matched = [x for x in result["hidden"] if x["restore"] == args.suggestion]
            require(len(matched) == 1, "该暂缓记录已变化，请重新接续")
            ref = matched[0]["ref"]
            row = state[matched[0]["key"]]
            for key in ("decision", "until", "action_id"):
                row.pop(key, None)
        else:
            require(work and args.suggestion == result["item"]["suggestion"], "建议已变化，请重新接续")
            ref = work["ref"]
            row = state.setdefault(work_key(work), {})
            if decision == "enrich":
                row.update(annotation=annotation(payload, work), revision=context["revision"])
            else:
                row.update(decision=decision, action_id=action_id)
                row.pop("until", None)
                if decision == "later":
                    due = local_date(args.until)
                    require(due > now, "稍后日期应晚于今天")
                    row["until"] = due.isoformat()
        row["updated_at"] = datetime.now(timezone.utc).isoformat()
        loop.atomic_json(path, state)
        require(load(path) == state, "反馈写入后读回不一致")
        return dict(ref=ref, decision=decision, readback=True, until=row.get("until"))
    except (ValueError, TypeError, KeyError, OSError, RecursionError, OverflowError) as exc:
        if args is not None:
            raise ValueError(str(exc)) from exc
        return dict(status="review", item=None, reason=str(exc) if isinstance(exc, ValueError) else "建议记录需核对")
