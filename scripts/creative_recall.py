"""Rank only explicit, scoped creative exports. A similar passage is a lead, never a verdict."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import json
import re
from pathlib import Path

import knowledge_loop as loop
import local_bge
import profile_scan as scan


def require(ok, message):
    if not ok:
        raise ValueError(message)


def field(record, key, size=120):
    value = record.get(key)
    require(isinstance(value, str) and value.strip() and len(value) <= size
            and not scan.SECRET_LINE_RE.search(value), "缺少或无法使用字段 " + key)
    if key in ("id", "variant", "post_id"):
        require(value == value.strip() and value.isprintable(), "编号包含空白或控制字符")
    return value


def moment(value):
    try:
        result = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        if result.utcoffset() is not None:
            return result
    except ValueError:
        pass
    raise ValueError("记录时间需要日期、时间和时区")


def parse_work(row):
    work = {k: field(row, k) for k in ("id", "variant", "title")}
    body = field(row, "body", 12000)
    digest = loop.digest_text(body)
    work.update(body=body, body_sha256=digest, publication=None, metrics=[], review=None)
    if "review" in row:
        review = row["review"]
        require(isinstance(review, dict)
                and all(review.get(k) == work[k] for k in ("id", "variant", "body_sha256"))
                and review.get("confirmed") is True and review.get("decision") in ("keep", "revise", "exclude"),
                "复盘缺确认或与本版正文不符")
        if "post_id" in review:
            require(isinstance(row.get("publication"), dict)
                    and field(review, "post_id") == row["publication"].get("post_id"), "复盘帖子编号不符")
        when = field(review, "recorded_at")
        moment(when)
        work["review"] = dict(decision=review["decision"], note=field(review, "note", 600), recorded_at=when)
    if "publication" not in row:
        require(row.get("metrics", []) == [], "指标缺少发布依据")
        return work
    p = row["publication"]
    require(isinstance(p, dict) and p.get("verified") is True and p.get("status") == "published"
            and all(p.get(k) == work[k] for k in ("id", "variant", "body_sha256"))
            and p.get("title", work["title"]) == work["title"],
            "发布记录未核实或与作品版本不符")
    published = moment(field(p, "published_at"))
    work["publication"] = {"post_id": field(p, "post_id"), "published_at": p["published_at"],
                           "status": "published", "basis": "本地导出回执，未联网更新"}
    snapshots = row.get("metrics", [])
    require(isinstance(snapshots, list), "指标应为快照列表")
    seen = set()
    for snap in snapshots:
        require(isinstance(snap, dict) and snap.get("body_sha256", digest) == digest
                and all(snap.get(k) == p[k] for k in ("id", "variant", "post_id")),
                "指标与作品或平台帖子不符")
        when = moment(field(snap, "captured_at"))
        require(when >= published and when not in seen, "指标时间早于发布或重复")
        seen.add(when)
        values = snap.get("values")
        require(isinstance(values, dict) and values and set(values) <= {
            "views", "likes", "comments", "saves", "shares", "impressions", "follows"
        } and all(type(n) is int and n >= 0 for n in values.values()), "指标缺失或格式有误")
        work["metrics"].append(dict(captured_at=snap["captured_at"], values=values))
    work["metrics"].sort(key=lambda m: moment(m["captured_at"]))
    return work


def unique_fields(pairs):
    record = dict(pairs)
    require(len(record) == len(pairs), "JSON 含重复字段")
    return record


def preview(text):
    """Use the exported title and body in both Markdown views, with original value lines."""
    try:
        row = json.loads(text, object_pairs_hook=unique_fields)
        if not isinstance(row, dict) or row.get("schema") != "creative-work/v1":
            return None
        if isinstance(row.get("review"), dict) and row["review"].get("decision") == "exclude":
            return []
        lines = text.splitlines(keepends=True)
        offset = 0
        fields = {}
        decoder = json.JSONDecoder()
        for number, line in enumerate(lines, 1):
            for match in re.finditer(r'"(title|body)"\s*:', line):
                key = match[1]
                if key in fields:
                    continue
                pos = offset + match.end()
                while pos < len(text) and text[pos].isspace():
                    pos += 1
                value, _ = decoder.raw_decode(text, pos)
                if isinstance(value, str) and value == row.get(key):
                    safe = scan.redacted_line(value)
                    if safe:
                        fields[key] = [number + text[offset:pos].count("\n"), "摘要",
                                       safe if len(safe) <= 160 else safe[:159] + "…"]
            offset += len(line)
            if len(fields) == 2:
                break
        return [fields[k] for k in ("title", "body") if k in fields]
    except (ValueError, RecursionError):
        return None


def read(library, project, stage, local, status):
    works, gaps = [], []
    owners = defaultdict(list)
    for item in library.values():
        if item.get("project") != project or Path(item["path"]).suffix.lower() != ".json":
            continue
        ref = item["id"] + "@" + item["sha"][:10]
        try:
            require(status(item) == "可回查", "原件不可用或已变动")
            data, text = loop.read_text_file(local(stage, item["raw"]))
            require(loop.digest_bytes(data) == item["sha"], "快照校验失败")
            row = json.loads(text, object_pairs_hook=unique_fields)
            if not isinstance(row, dict) or not str(row.get("schema")).startswith("creative-work/"):
                continue
            require(row["schema"] == "creative-work/v1", "尚不支持此创作导出版本")
            owners[("work", field(row, "id"), field(row, "variant"))].append(ref)
            if isinstance(row.get("publication"), dict):
                owners[("post", field(row["publication"], "post_id"))].append(ref)
            work = parse_work(row)
            work.update(ref=ref, source=item["path"])
            works.append(work)
        except (ValueError, OSError, RecursionError) as exc:
            gaps.append({"ref": ref, "reason": str(exc) if isinstance(exc, ValueError) else "无法读回 JSON"})
    conflicts = {ref for refs in owners.values() if len(refs) > 1 for ref in refs}
    for ref in sorted(conflicts):
        gaps.append(dict(ref=ref, reason="同一作品版本或帖子编号有多份导出，请核对归属并合并"))
    return [w for w in works if w["ref"] not in conflicts], gaps


def passages(body):
    # Preserve offsets, including repeated paragraphs and punctuation.
    for start in range(0, len(body), 260):
        yield start, body[start:start + 300]
        if start + 300 >= len(body):
            break


def grams(text):
    return {word[i:i + 2] for word in re.findall(r"\w+", text.casefold()) for i in range(len(word) - 1)}


def relevant(query, shared, overlap, cosine, semantic):
    # Full questions often share the broad domain with a completely unrelated piece.
    # Demand supporting words or a stronger semantic signal. Keep short phrases separate.
    if len(query) <= 8:
        return cosine >= 0.50 or (len(shared) >= 2 and overlap >= 0.35)
    if semantic:
        return cosine >= 0.66 or (cosine >= 0.57 and bool(shared))
    return len(shared) >= 2 and overlap >= 0.08


def match(work, query, score):
    title, body = work["title"], work["body"]
    terms = grams(query)
    best = None
    # Also cover a literal phrase straddling a window boundary.
    windows = list(passages(body))
    if len(query) > 40:
        found = re.search(re.escape(query), body, re.I)
        if found:
            windows.append((found.start(), body[found.start():found.start() + 300]))
    for start, text in windows:
        in_body = query.casefold() in text.casefold()
        in_title = query.casefold() in title.casefold()
        literal = in_body or in_title
        shared = terms & grams(title + " " + text)
        overlap = len(shared) / max(len(terms), 1)
        cosine = score(title + "。" + text) if score else 0
        if score and len(query) <= 8:
            for sentence in re.finditer(r"[^。！？\n]{8,}", text):
                cosine = max(cosine, score(sentence[0]))
        if not literal and not relevant(query, shared, overlap, cosine, score is not None):
            continue
        rank = (int(literal), int(in_body), cosine + 0.2 * overlap, len(shared))
        if best is None or rank > best[0]:
            best = rank, dict(quote=text, offset=start, literal=literal, in_title=in_title,
                              in_body=in_body, common_pairs=len(shared),
                              similarity=round(cosine, 4) if score else None)
    return best


def next_check(work):
    if work["review"]:
        return "按本版已确认复盘核对下次尝试，保留反例。"
    if not work["publication"]:
        return "未找到本版发布回执，先核对原稿与授权。"
    if not work["metrics"]:
        return "有发布回执，缺少反馈快照。"
    return "核对反馈时点，补一次带原话的实际观察。不能按历史计数推断受欢迎程度。"


READ_SIZE = 5
CHARS = 600


def reading(eligible, page):
    """A bounded primary-source reader, independent of keyword matches and model scores."""
    start = (page - 1) * READ_SIZE
    rows = []
    count = 0
    for work in sorted(eligible, key=lambda w: (w["id"], w["variant"])):
        body = work["body"]
        for offset in range(0, len(body), CHARS):
            if start <= count < start + READ_SIZE:
                rows.append({k: work[k] for k in ("id", "variant", "title", "ref")} | {
                    "offset": offset, "text": body[offset:offset + CHARS], "length": len(body),
                    "correction": work["review"],
                })
            count += 1
    require(page == 1 or rows, "原文页码超出范围")
    remaining = count - start - len(rows)
    return dict(page=page, passages=rows, total=count, remaining=remaining,
                next_page=page + 1 if remaining else None)


def verify_quote(eligible, library, args):
    require(args.ref and args.quote and args.quote.strip() and len(args.quote) <= CHARS,
            "请同时提供带版本的 --ref 和不超过 600 字的连续正文 --quote")
    matches = [w for w in eligible if w["ref"] == args.ref]
    require(len(matches) == 1, "作品版本不可用，请在本事项重新检索")
    work = matches[0]
    data, _ = loop.read_text_file(Path(work["source"]))
    require(loop.digest_bytes(data) == library[work["source"]]["sha"], "原件已变更，先刷新后再核对")
    offset = work["body"].find(args.quote)
    require(offset >= 0, "本版正文找不到这段连续原话，请检查出处和措辞")
    return dict(ref=args.ref, quote=args.quote, offset=offset, id=work["id"], variant=work["variant"],
                title=work["title"], source=work["source"], body_sha256=work["body_sha256"],
                publication=work["publication"], review=work["review"], latest_snapshot=(
                    work["metrics"][-1] if work["metrics"] else None),
                rule="只核实这版正文含有原话。作者意图、实际结果与当前平台反馈须另行核对。")


def recall(args, library, stage, local, status, context):
    query = args.query.strip() if args.query is not None else None
    require(query is None or (2 <= len(query) <= 300 and not scan.SECRET_LINE_RE.search(query)),
            "请用 2 到 300 个字符描述问题，排除敏感字段")
    require(not args.model_dir or query, "启用语义检索时请提供问题")
    page = args.browse_page
    require(page is None or (page > 0 and query is None), "复核页码从 1 起，不能与问题混用")
    checking = args.ref is not None or args.quote is not None
    continuing = args.read_page is not None
    require(not (checking or continuing) or (query is None and page is None and args.limit is None),
            "核对引文或续读原文时无需指定问题、条数或浏览页")
    require(not (checking and continuing), "请分别续读或核对引文")
    require(not continuing or args.read_page > 0, "原文页码从 1 起")
    if checking or continuing or args.revision is not None:
        require(args.revision == context["revision"], "缺少有效的 --revision 或资料已变化，请重新查询")
    works, gaps = read(library, args.project, stage, local, status)
    warnings = list(context["requires_review"])
    if context["task_conflicts"]:
        warnings.append("本事项的任务状态存在冲突，先回到原文核对。")
    if gaps:
        warnings.append("部分作品未通过核对，请检查 gaps 和原始导出。")
    eligible = [w for w in works if (w["review"] or {}).get("decision") != "exclude"]
    if checking or continuing:
        require(not warnings, "资料存在未复核变化，先核对 resume 和 recall 提示，再重新查询")
        result = dict(project=args.project, revision=context["revision"], requires_review=[])
        if checking:
            result["citation"] = verify_quote(eligible, library, args)
        else:
            result["reading"] = reading(eligible, args.read_page)
        return result
    originals = reading(eligible, 1) if query and not warnings else None
    if args.model_dir:
        require(sum(len(w["body"]) for w in eligible) <= 60000 and len(eligible) <= 100,
                "本地语义试用限 100 篇、合计 6 万字，请缩小事项范围")
    score = local_bge.scorer(args.model_dir, query) if args.model_dir else None
    ranked = []
    for work in eligible:
        if query:
            result = match(work, query, score)
            if not result:
                continue
            rank, evidence = result
        elif page:
            rank = (work["id"], work["variant"])
            evidence = dict(quote=work["body"][:300], offset=0)
        else:
            # One optional review lead on demand. Never schedule or send.
            if work["review"] and work["review"]["decision"] == "keep":
                continue
            rank = (bool(work["review"]), bool(work["publication"]), not work["metrics"])
            evidence = dict(quote=work["body"][:300], offset=0)
        evidence["clipped"] = len(evidence["quote"]) < len(work.pop("body"))
        work.update(evidence=evidence, next_check=None if warnings or page else next_check(work),
                    snapshots=len(work["metrics"]))
        if len(work["metrics"]) > 2:
            work["metrics"] = [work["metrics"][0], work["metrics"][-1]]
        ranked.append((rank, work))
    ranked.sort(key=lambda x: x[0], reverse=True)
    if page:
        mode, limit, state = "browse", args.limit or 5, "browse"
    elif query:
        mode, limit, state = "local_bge" if score else "text", args.limit or 3, "candidates" if ranked else "insufficient"
    else:
        mode, limit, state = "follow_up", 1, "candidates" if ranked else "none_due"
    start = (page - 1) * limit if page else 0
    if page and page > 1 and start >= len(ranked):
        raise ValueError("复核页码超出范围")
    if warnings:
        state = "review"
    check = None
    if query:
        check = ("先处理 requires_review，再重新查询。" if warnings else
                 "hits 只供排序，零命中也要读 reading.passages。按 next_page 和 revision 续读。"
                 "仅引用能回答问题的原话，用 --ref、--quote 和 --revision 核对。未读完先说明范围。")
    return dict(project=args.project, revision=context["revision"], requires_review=warnings,
                mode=mode,
                works=len(works), excluded=len(works) - len(eligible), gaps=gaps[:10], gap_count=len(gaps),
                hits=[w for _, w in ranked[start:start + limit]], total_matches=len(ranked),
                truncated=len(ranked) > limit, page=page,
                next_page=page + 1 if page and start + limit < len(ranked) else None,
                status=state, verification=check, reading=originals,
                rule="仅查本事项创作导出。线索需回查正文，缺依据就说明缺口。未标发布代表未知。历史指标不代表当前反馈。")
