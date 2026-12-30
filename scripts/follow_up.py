"""Choose one useful return conversation. No scheduler, visit log or automatic learning."""
from __future__ import annotations

import argparse
from datetime import date, datetime
from pathlib import Path
import re
from urllib.parse import quote

import continuity
import daily_choice
import personal
import reflection
import wechat_exports

GUIDE = "FOLLOW_UP.md"


def command(parser):
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--project")
    scope.add_argument("--all", action="store_true", help="本人明确要在已登记事项中安排或回顾")
    parser.add_argument("--mode", choices=("auto", "today", "organize", "week"), default="auto")
    parser.add_argument("--minutes", type=int)
    parser.add_argument("--kind")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--ack", help="经本人同意，标记已看过这次整理或周回顾")
    action.add_argument("--save-page", help="本人确认预览后保留这份整理页，不改变当前成果")


def first_day(raw, now):
    # Entry timestamps are part of the handoff. Never date a project by file mtime.
    stamps = re.findall(r"^<!-- entry [0-9a-f]{20} -->\n## ([^\n]+)$", raw, re.M)
    dates = [datetime.fromisoformat(s).astimezone(now.tzinfo).date() for s in stamps]
    if not dates or dates != sorted(dates, reverse=True) or dates[0] > now.date():
        raise ValueError("先核对事项日期")
    return dates[-1]


def read_row(app, project, kind, vault, stage, library, now):
    card = app.note(vault, "事项", project)
    raw = app.read_note(card)
    prior = app.latest(card)
    if not continuity.valid_entry(prior, app.clean(project)):
        raise ValueError("事项记录需核对")
    start = first_day(raw, now)
    # Never open linked external notes, profiles or chat exports from a return greeting.
    link = app.links(stage).get(project, {})
    if any(link.get(k) for k in ("card", "legacy", "profile")) or wechat_exports.bindings(stage, project, app.local)[1]:
        raise ValueError("需单独核对关联资料")
    # The handoff may also rely on library-wide documents. Recheck only the
    # versions already matched or explicitly cited, never unrelated snapshots.
    previous = continuity.previous(prior, stage, app.local) or {}
    reviewed = set(previous.get("refs", {}).items())
    reviewed.update(re.findall(r"^- ([0-9a-f]{12}) · ([0-9a-f]{10}) · ", prior, re.M))
    scoped = {k: v for k, v in library.items() if v.get("project") == project
              or (v.get("project") is None and (v["id"], v["sha"][:10]) in reviewed)}
    kind = kind or app.field(prior, "工作类型")
    reader = argparse.Namespace(command="resume", project=project, kind=kind, limit=10)
    context = app.resume(reader, vault, stage, library=scoped)
    row = app.compact(context)
    if (app.read_note(card) != raw or (row["state"] != "ready" and row.get("review_type") != "source_identity")
            or (row.get("usage") or {}).get("state") == "review"):
        raise ValueError("事项、成果或反馈需核对")
    return row, start, context


def organize(app, row, context, today):
    name = app.clean(row["project"])
    path = row["current_artifact"]["path"]
    lines = [f"# {name} · 资料整理", "", f"核对日期　{today}。这是当时的整理，继续时先核对最新记录。",
             "", "## 现在用哪一份", "", f"[打开当前成果](../{quote(path)})", ""]
    for key, label in (("goal", "想做到"), ("result", "已做到"), ("done_when", "怎样算完成")):
        if row.get(key):
            lines += [f"- {label}　{row[key]}"]
    lines += ["", "## 依据和出处", "", "- " + (row.get("evidence") or "请核对本次依据。")]
    cited = set(re.findall(r"^- ([0-9a-f]{12}) · [0-9a-f]{10} · ", context["handoff"], re.M))
    sections = {}
    for hit in context["hits"]:
        label = "本版引用" if cited.intersection([hit["id"], *hit["other_sources"]]) else "相关资料，未作为本版依据"
        source = app.clean(Path(hit["source"]).name)
        lines += [f"- {label}　{source} · {hit['ref']}"]
        for n, kind, excerpt in hit["signals"]:
            if kind in ("进展线索", "待核对", "背景线索"):
                sections.setdefault(kind, []).append(f"- {app.clean(excerpt, 120)}　（{source} · L{n}）")
    if sections:
        lines += ["", "以下为归类线索，只摘选部分原话。以本人最新确认的约定为准。"]
        for name in ("进展线索", "待核对", "背景线索"):
            if name in sections:
                lines += ["", f"### {name}", "", *sections[name][:3]]
    if context["documents_truncated"]:
        lines += ["", f"已匹配 {context['total_matches']} 份，这里只列前 {len(context['hits'])} 份。"]
    if not context["hits"]:
        lines += ["", "这件事没有单独关联的可用文件。口述也可以继续。"]
    lines += ["", "## 接下来", "", row.get("next_action") or "先核对当前状态，不沿用旧安排。"]
    if row.get("due"):
        lines += ["", "已确认截止　" + row["due"]]
    lines += ["", f"[查看事项记录和旧稿](../{quote('事项/' + app.key(row['project']) + '.md')})"]
    return "\n".join(lines) + "\n"


def seen(app, stage, mode, scope, today):
    # Only an explicitly acknowledged date. No conversation, names or inferred habits.
    key = continuity.fingerprint([mode, scope])[:24]
    path = app.local(stage, f"follow-{key}.date")
    last = date.fromisoformat(app.read_note(path).strip()) if path.exists() else None
    if last and last > today:
        raise ValueError("回顾日期晚于今天，请核对本机日期")
    return path, last


def choose(args, app, vault, stage, now):
    names = [args.project] if args.project else [
        name for p in sorted(app.matter_cards(vault)) if (name := app.managed_name(p))]
    if not names:
        return dict(mode="start", instruction="按 FIRST_TASK.md 从一件日常小事开始。")
    if len(names) > 1 and (not args.all or args.mode == "organize" or args.kind):
        return dict(mode="choose", instruction="只问想接哪件事，不展示其它项目。本人要求一起安排时可用 --all。")
    if args.project and not app.note(vault, "事项", args.project).is_file():
        choices = app.project_choices(args.project, vault, stage, app.current(stage))
        return dict(mode="choose", project_candidates=choices[:8], candidate_count=len(choices),
                    instruction="只列匹配的名称。即使只有一件也先确认，再用全名继续。" if choices else
                                "没有同名记录。请本人再说一两个记得的关键词，不猜场次。")
    about, warning = app.confirmed_context(vault)
    budget = personal.minutes(args.minutes) if args.minutes is not None else about.get("minutes")
    rows, starts, contexts = [], {}, {}
    library = app.current(stage)
    for name in names:
        try:
            row, start, ctx = read_row(app, name, args.kind, vault, stage, library, now)
            if row.get("review_type") == "source_identity":
                if len(names) == 1 and args.mode != "week":
                    return dict(mode="review", review_type="source_identity", selected=None, project=name,
                                current_artifact=row["current_artifact"], instruction=app.DEVICE_GUIDE)
                raise ValueError("来源需核对")
            starts[name], contexts[name] = start, ctx
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            row = dict(project=name, state="review", saved_at=app.saved_at(app.latest(app.note(vault, "事项", name))))
        rows.append(row)

    today = now.date()
    plan = daily_choice.choose(rows, focus=about.get("focus", ""), minutes=budget, now=now)
    selected = plan["selected"]
    scope = ["project", names[0]] if len(names) == 1 else ["all"]
    reply = dict(selected=selected, reason=plan["reason"], counts=plan["counts"],
                 available_minutes=budget, personal_warning=warning)
    if not starts and args.mode != "week":
        return dict(reply, mode="review", instruction="先核对记录、版本、关联权限或资料变化。不引用旧动作。")
    days = (today - min(starts.values())).days + 1 if starts else 0
    reply["day"] = days
    week_path, last_week = seen(app, stage, "week", scope, today)
    auto = args.mode == "auto"
    due = daily_choice.deadline(selected.get("due")) if selected else None
    urgent = args.minutes is not None or (due and due.date() == today)
    if auto and not selected and sum(plan["counts"][g] for g in ("waiting", "paused", "done")) == len(rows):
        return dict(reply, mode="quiet", instruction="没有要催的事。等本人带来变化或提出新任务。")
    if args.mode == "week" or (auto and not urgent and days >= 7
                               and (not last_week or (today - last_week).days >= 7)):
        summary = reflection.week(rows, vault, local=app.local, now=now)
        summary["unverified_count"] = len(rows) - len(starts)
        # Do not turn the last action or a past customer's details into a new assignment.
        observed = next((i for i in summary["items"] if i.get("outcome") in ("used", "unused")), None)
        example = observed or next((i for i in summary["items"] if i.get("state") == "ready"), None)
        suggestion = None
        if example:
            name = example["project"]
            suggestion = dict(project=name, kind=contexts[name]["standard_kind"], outcome=example["outcome"],
                              instruction="只从反馈提炼一条做法，示范用空白占位，不带上次的地点、物品、日期或联系人。"
                              if observed else "只确认这一版是否真的用过，不猜效果或习惯。")
        reply.pop("reason")
        reply.update(mode="week", selected=None, weekly=summary, reflection=suggestion,
                     instruction="先报本周可核实的结果。改进须本人确认，不能把过往事实带入下次。")
        marker = week_path
    else:
        if args.mode == "organize" and not selected:
            # Requested filing does not require a time estimate. Do not revive an old task.
            selected = {k: v for k, v in rows[0].items() if k not in ("next_action", "due")}
        if not selected:
            counts = plan["counts"]
            if counts["unknown_minutes"] or counts["over_budget"]:
                return dict(reply, mode="fit", instruction=plan["reason"])
            if (len(rows) == 1 and counts["review"] and rows[0].get("state") == "ready"
                    and daily_choice.needs_time_check(rows[0])):
                # A verified draft is still usable. A past or relative time is not a deadline.
                row = rows[0]
                return dict(reply, mode="review", project=row["project"], reason="下一步里有时间，尚未确认含义。",
                            current_artifact=row["current_artifact"], review_type="time",
                            instruction="只核对现用稿和该事项的最新记录。区分活动时间和行动截止。"
                                        "能确认只是活动信息时可先备好询问稿，不自行排期。"
                                        "日期不清只问这一点，不照搬旧提醒。")
            if any(counts[k] for k in ("review", "overdue", "unavailable", "no_action")):
                return dict(reply, mode="review", instruction="先核对日期、状态或缺失依据，不催旧待办。")
            return dict(reply, mode="quiet", instruction="只在本人提出变化时继续，不催办。")
        project = selected["project"]
        marker, organized = seen(app, stage, "organize", ["project", project], today)
        age = (today - starts[project]).days + 1
        if args.mode == "organize" or (auto and not urgent and 3 <= age < 7 and not organized):
            reply.update(mode="organize", project=project, page=organize(app, selected, contexts[project], today),
                         instruction="先给可用的整理摘要。补一个关键缺口，未经同意不另存。")
        else:
            return dict(reply, mode="today", instruction="先打开现用稿。用已有信息完成下一步能做的部分，只问一个变化。")

    reply["token"] = continuity.fingerprint([scope, today.isoformat(), args.mode, args.kind, reply,
                                             app.read_note(marker), [c["revision"] for c in contexts.values()]])[:24]
    reply["_marker"] = marker
    return reply


def run(args, app, base, vault, stage):
    now = datetime.now().astimezone()
    result = choose(args, app, vault, stage, now)
    marker = result.pop("_marker", None)
    token = args.ack if args.ack is not None else args.save_page
    if token is None:
        return result
    if not token or token != result.get("token"):
        raise ValueError("事项、日期或预览已变化，请重新查看。")
    if args.save_page is not None:
        if result["mode"] != "organize":
            raise ValueError("只有资料整理预览可另存")
        name = "主题/" + app.key(result["project"]) + "-整理.md"
        output = app.publish_generated(base, name, result["page"])
        result.update(saved_page=output, merge_required=output != name)
    app.put(marker, now.date().isoformat() + "\n")
    return dict(result, acknowledged=True)
