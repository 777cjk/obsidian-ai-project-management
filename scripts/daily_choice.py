"""Pick one action from reviewed snapshots. No workspace or network access."""
import re
from datetime import datetime, time, timedelta


_GROUPS = ("ready", "review", "unavailable", "waiting", "done", "paused",
           "overdue", "over_budget", "unknown_minutes", "no_action")
_LIMIT = 5
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2})?")
# An unanchored reminder cannot be dated from its position or modification time.
_TIME_HINT = re.compile(
    r"今天|今日|今[早晚夜晨]|明[天日早晚晨]|后天|昨天|昨日|[本这上下]个?(?:周|星期|礼拜)|周[一二三四五六日天末]"
    r"|星期[一二三四五六日天]|[本这上下]个?月|月[底末初]|[明去后]年|下次|稍后|过几天|改天|[早午晚]上?前|中午前|今晚|下班前"
    r"|\d{1,2}[:：]\d{2}|[零一二三四五六七八九十两\d]+点(?:钟|前|半|后|整)"
    r"|\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}月\d{1,2}[日号]|\d{1,2}[日号]前"
)
_WAITING = re.compile(
    r"等待|等候|(?:等|待)(?:对方|客户|他|她|老师|同事|甲方|乙方|外部|别人|商家)"
    r"(?:的)?(?:回|确认|答复|审批|通知|反馈|提供|交付|发)"
    r"|(?:等|待)(?:回复|回信|回音|回电|答复|反馈|审批|通知)|未收到回复|还没回"
)


def _legacy_status(action):
    if re.search(r"暂停|搁置|暂缓|先不做", action):
        return "paused"
    if re.search(r"已(?:经)?(?:完成|结束|办结|结项)|无待办|无需跟进", action):
        return "done"
    if _WAITING.search(action):
        return "waiting"
    return "open"


def deadline(value):
    if value is None:
        return None
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        raise ValueError("需要本地日期或日期和时间")
    stamp = datetime.fromisoformat(value)
    if len(value) == 10:
        return datetime.combine(stamp.date(), time.max)
    return stamp


def needs_time_check(row):
    return not row.get("due") and bool(_TIME_HINT.search(row.get("next_action") or ""))


def _classify(row, now, budget):
    state = row.get("state")
    if state != "ready":
        return ("review" if state == "review" else "unavailable"), None
    action = (row.get("next_action") or "").strip()
    status = row.get("status")
    if status is None:
        status = _legacy_status(action)
    if status in ("waiting", "paused", "done"):
        return status, None
    if status != "open" or not (row.get("project") or "").strip():
        return "review", None
    if action in ("", "-", "无", "暂无", "未定", "待定", "暂无下一步"):
        return "no_action", None
    try:
        due = deadline(row.get("due"))
    except ValueError:
        return "review", None
    if needs_time_check(row):
        return "review", None
    if due is not None and due <= now:
        return "overdue", None
    cost = row.get("minutes")
    if cost is None:
        return ("unknown_minutes" if budget is not None else "ready"), due
    if type(cost) is not int or cost <= 0:
        return "review", None
    if ((budget is not None and cost > budget)
            or (due is not None and cost > (due - now) / timedelta(minutes=1))):
        return "over_budget", None
    return "ready", due


def choose(rows, *, focus="", minutes=None, now=None):
    """Use local wall time. Counts include the selected item and all omitted names."""
    if minutes is not None and (type(minutes) is not int or minutes <= 0):
        raise ValueError("可用分钟数须为正整数")
    now = (now or datetime.now()).replace(tzinfo=None)
    focus = focus.strip()
    names = {key: [] for key in _GROUPS}
    ranked = {"ready": [], "unknown_minutes": []}
    for row in rows:
        group, due = _classify(row, now, minutes)
        project = row.get("project") or ""
        if group not in ranked:
            names[group].append(project)
            continue
        today = due is not None and due.date() == now.date()
        match = bool(focus) and focus in (project.strip(), (row.get("goal") or "").strip())
        cost = row.get("minutes") if minutes is not None else None
        # Today's earliest deadline wins. Then match a stated focus, fit the
        # available time, and prefer undated work over distant deadlines.
        rank = (due if today else datetime.max, not match, -(cost or 0),
                due is not None, due or datetime.max, project)
        ranked[group].append((rank, row, today, match))
    for group, entries in ranked.items():
        entries.sort(key=lambda item: item[0])
        names[group] = [entry[1]["project"] for entry in entries]

    selected = None
    if ranked["ready"]:
        _, selected, today, match = ranked["ready"][0]
        if today:
            reason = "今天到期，在可做的事项中截止时间最早。"
        elif match:
            reason = "事项名或目标与近期重点完全一致。"
        elif minutes is not None:
            reason = f"预计 {selected['minutes']} 分钟，可以在这段时间内完成。"
        elif selected.get("due"):
            reason = "可提前做，优先选了截止日期较近的一件。"
        else:
            reason = "有明确下一步，暂未记录截止时间。"
    elif names["unknown_minutes"]:
        reason = f"先只确认一件，《{names['unknown_minutes'][0]}》的下一步预计要几分钟？"
    elif names["overdue"] or names["review"]:
        reason = "先复核已过期或有疑问的记录，确认下一步和具体截止日期。"
    elif names["over_budget"]:
        reason = "剩余时间不够，先把一件事拆成更短的一步。"
    elif names["no_action"] or names["unavailable"]:
        reason = "先打开一件事项，核对记录并补上可执行的下一步。"
    elif names["waiting"]:
        reason = "先核对等待中的事项是否收到回复。"
    else:
        reason = "目前没有可直接推荐的下一步。"
    return {
        "selected": selected, "reason": reason,
        "counts": {k: len(v) for k, v in names.items()},
        "groups": {k: v[:_LIMIT] for k, v in names.items()},
        "omitted": {k: max(0, len(v) - _LIMIT) for k, v in names.items()},
    }
