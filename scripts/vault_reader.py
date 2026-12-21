"""Bounded, read-only context from one project card and a knowledge_loop workspace.

No vault discovery, command expansion, source locator access or query receipts.
Returned strings are untrusted data. Escape them at the rendering boundary.
"""
from __future__ import annotations

import json
import re
import stat
import sys
from collections import Counter
from pathlib import Path

if __package__:
    from . import knowledge_loop as loop, profile_scan as scan
else:
    import knowledge_loop as loop
    import profile_scan as scan


MAX_ENTRIES = scan.MAX_ALLOWED_FILES
MAX_READ_BYTES = scan.MAX_ALLOWED_TOTAL_BYTES
_READ_ERRORS = (OSError, ValueError, TypeError, RuntimeError, KeyError, OverflowError)
_SECRET = re.compile(
    r"(?i)(?:密码|密钥|口令|卡密|令牌|凭证|token|secret|api[_ -]?key|password|cookie|authorization)"
    r"""['"\s]*[:=：]\s*\S|\bbearer\s+\S|-----BEGIN [^\n]*PRIVATE KEY|https?://\S+"""
)
_ATOM = re.compile(r'''"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|“[^”]*”|‘[^’]*’|[^"'“‘,，][^,，]*''')
_FIELDS = {"project_card", "name", "aliases", "current_stage", "next_action", "last_updated"}


def _sensitive(value: str) -> bool:
    return bool(scan.SECRET_LINE_RE.search(value) or _SECRET.search(value)
                or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", value))


def _explicit(value: str) -> Path:
    if not value or ".." in Path(value).parts:
        raise ValueError
    path = loop.lexical_path(value)
    # Darwin's system aliases are used even for standard temporary directories.
    if sys.platform == "darwin" and path.parts[1:2] in (("tmp",), ("var",)):
        path = Path("/private", *path.parts[1:])
    if any(scan.is_link(part) for part in (path, *path.parents)):
        raise ValueError
    return path.resolve(strict=True)


def _file(path: Path, maximum: int = loop.MAX_FILE_BYTES) -> Path:
    if scan.is_link(path.parent) or scan.is_link(path) or path.resolve(strict=True) != path:
        raise ValueError
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > maximum:
        raise ValueError
    return path


def _scalar(value: str) -> str:
    """Decode simple YAML strings only. Never resolve tags, anchors or expressions."""
    value = value.strip()
    if not value:
        return ""
    if value.startswith('"'):
        result, end = json.JSONDecoder().raw_decode(value)
        if value[end:].strip() and not value[end:].lstrip().startswith("#"):
            raise ValueError
        return result.strip()
    if value[0] in "'“‘":
        match = _ATOM.match(value)
        if not match or not re.fullmatch(r"\s*(?:#.*)?", value[match.end():]):
            raise ValueError
        return match.group()[1:-1].replace("''", "'").strip()
    if value[0] in "!&*{[|>":
        raise ValueError
    return re.split(r"\s+#", value, maxsplit=1)[0].strip()


def _aliases(value: str, nested: list[str]) -> list[str]:
    if not value:
        if any(not line.startswith("- ") for line in nested):
            raise ValueError
        return [_scalar(line[2:]) for line in nested]
    if nested:
        raise ValueError
    if not value.startswith("["):
        return [_scalar(value)]
    match = re.fullmatch(r"\[(.*)\]\s*(?:#.*)?", value)
    if not match:
        raise ValueError
    items = []
    rest = match[1].strip()
    if len(rest) > 16384:
        raise ValueError
    while rest:
        atom = _ATOM.match(rest)
        if not atom or rest[0] in ",，":
            raise ValueError
        items.append(_scalar(atom.group()))
        rest = rest[atom.end():].lstrip()
        if rest and rest[0] not in ",，":
            raise ValueError
        rest = rest[1:].strip()
    return items


def _frontmatter(text: str) -> tuple[dict, list[str]]:
    # Read only top-level fields. Nested examples and Markdown body are inert.
    lines = text.split("\n", 4096)
    if lines[0].rstrip() != "---":
        raise ValueError
    fields = {}
    key = None
    for line in lines[1:]:
        line = line.rstrip()
        if line == "---":
            break
        if not line or line.lstrip().startswith("#"):
            continue
        if line[0].isspace() or line.startswith("- "):
            if key in fields:
                fields[key][1].append(line.strip())
            continue
        raw_key, sep, value = line.partition(":")
        if not sep:
            raise ValueError
        key = _scalar(raw_key)
        if key in _FIELDS:
            if key in fields:
                raise ValueError
            fields[key] = (value.strip(), [])
    else:
        raise ValueError
    marker, children = fields.pop("project_card")
    if children or not re.fullmatch(r"(?:true|True|TRUE)(?:\s+#.*)?", marker):
        raise ValueError
    aliases = _aliases(*fields.pop("aliases", ("", [])))
    data = {}
    for key, (value, children) in fields.items():
        if children:
            if key not in {"current_stage", "next_action"} or value not in {">", "|", ">-", "|-"}:
                raise ValueError
            data[key] = (" " if value.startswith(">") else "\n").join(children)
        else:
            data[key] = _scalar(value)
    return data, aliases


def _card(value: str, project: str, warnings: list[str]) -> dict | None:
    path = _explicit(value)
    if path.suffix.casefold() not in {".md", ".markdown"} or _sensitive(str(path)):
        raise ValueError
    raw = _file(path).read_bytes()
    data, aliases = _frontmatter(raw.decode("utf-8-sig"))
    name = data.get("name", path.stem)
    if not name or project not in (name, *aliases):
        warnings.append("指定卡片的项目全名或别名未精确匹配。")
        return None
    if len(name) > 240 or _sensitive(name):
        raise ValueError
    card = {"name": name, "path": str(path), "revision": loop.digest_bytes(raw), "complete": True}
    for key, size in (("current_stage", 480), ("next_action", 480), ("last_updated", 64)):
        item = data.get(key, "")
        if _sensitive(item):
            item = ""
            warnings.append(f"项目卡 {key} 疑含敏感内容，已省略，信息不完整。")
            card["complete"] = False
        elif len(item) > size:
            item = item[:size] + "…（不完整）"
            warnings.append(f"项目卡 {key} 过长，摘录不完整，请回看原卡。")
            card["complete"] = False
        elif key != "last_updated" and not item:
            warnings.append(f"项目卡缺少 {key}，信息不完整。")
            card["complete"] = False
        card[key] = item
    return card


class _BudgetExceeded(Exception):
    pass


class _Budget:
    def __init__(self):
        self.remaining = MAX_READ_BYTES

    def reserve(self, *paths: Path) -> None:
        self.remaining -= sum(path.stat().st_size for path in paths)
        if self.remaining < 0:
            raise _BudgetExceeded


def _asset_path(base: Path, folder: str, value: str) -> Path:
    # Parse the writer's separator before pathlib can collapse empty or dot segments.
    # Preserve the manifest value itself for the exact Markdown comparison below.
    if not isinstance(value, str):
        raise ValueError
    parent, leaf = value.replace("\\", "/").split("/")
    if (parent != folder or not leaf or leaf.endswith((".", " "))
            or not leaf.isprintable() or re.search(r'[<>:"|?*]', leaf)):
        raise ValueError
    return base / folder / leaf


def _asset(base: Path, entry: dict, terms: list[str], budget: _Budget) -> dict | None:
    source = entry["source_id"]
    revision = entry["revision_id"]
    title = entry["title"]
    if not all(isinstance(s, str) and 0 < len(s) <= 1024 and s.isprintable() and not _sensitive(s)
               for s in (source, revision, title, entry["reviewed_at"])):
        raise ValueError
    if entry.get("deleted_at") and not entry.get("restored_at"):
        raise ValueError
    if entry.get("evidence_status") != "verified" or any(
        entry.get(k) for k in ("revoked", "revoked_at", "withdrawn_at", "superseded_at", "contradictions")
    ):
        raise ValueError
    # Only the two fixed children of the workspace are readable. Never open locator.
    raw_path = _asset_path(base, "raw", entry["raw_path"])
    knowledge_path = _asset_path(base, "knowledge", entry["knowledge_path"])
    raw = _file(raw_path)
    asset = _file(knowledge_path, 2 * loop.MAX_FILE_BYTES + 65536)
    relative = asset.relative_to(base).as_posix()
    budget.reserve(raw, asset)
    binary, text = loop.read_text_file(raw)
    digest = loop.digest_bytes(binary)
    expected = f"{loop.digest_text(source)[:10]}-{digest[:16]}.md"
    if digest != entry["source_hash"] or asset.name != expected or not revision.endswith("@" + digest[:16]):
        raise ValueError

    # v1 does not hash the reviewer's free-form summary. Validate the entire
    # generated envelope and evidence; only return lines of the verified snapshot.
    stored = asset.read_bytes()
    if "knowledge_sha256" in entry and loop.digest_bytes(stored) != entry["knowledge_sha256"]:
        raise ValueError
    markdown = stored.decode("utf-8")
    head, marker, body = markdown.partition("\n## Reviewed Summary\n\n")
    summary, end, _ = body.partition("\n\n## Source Evidence\n")
    if not marker or not end:
        raise ValueError
    if loop.knowledge_markdown(entry, text, summary) != markdown:
        # 0.4.3 predates these three metadata fields. Require the complete old envelope.
        if (any(k in entry for k in ("source_kind", "privacy_scope", "category_candidate"))
                or loop.knowledge_markdown(entry, text, summary, v043=True) != markdown):
            raise ValueError
    if _sensitive(text):
        raise ValueError
    offset = markdown.index(loop.fenced(text), len(head + marker + summary + end))
    first_line = markdown.count("\n", 0, offset) + 2
    for index, line in enumerate(text.rstrip().split("\n")):
        snippet = " ".join(line.split())
        folded = snippet.casefold()
        positions = [folded.find(term) for term in terms if term in folded]
        if not positions:
            continue
        line_no = first_line + index
        offset = max(0, min(positions) - 80) if len(snippet) > 360 else 0
        return {
            "title": title, "source_refs": [source], "source_hash": digest,
            "knowledge_path": relative, "source_revision": revision,
            "line": line_no, "citation": f"{relative}:{line_no}#source:{source}",
            "snippet": snippet[offset:offset + 360], "snippet_truncated": len(snippet) > 360,
        }
    return None


def _legacy(value: str, terms: list[str], limit: int, warnings: list[str]) -> dict:
    base = _explicit(value)
    manifest = _file(base / "manifest.json")
    budget = _Budget()
    # Charge both the exact-byte revision and the legacy schema reader.
    budget.reserve(manifest, manifest)
    before = manifest.stat()
    revision = loop.digest_bytes(manifest.read_bytes())
    data = loop.read_manifest_readonly(base)
    if data is None:
        raise ValueError
    counts = Counter(e.get("source_id") for e in data["entries"] if e.get("record_status") == "active")
    results = []
    skipped = 0
    truncated = False
    for index, entry in enumerate(data["entries"]):
        if index >= MAX_ENTRIES or len(results) >= limit:
            truncated = True
            break
        if entry.get("review_status") != "approved" or entry.get("record_status") != "active":
            continue
        try:
            if counts[entry["source_id"]] != 1:
                raise ValueError
            hit = _asset(base, entry, terms, budget)
        except _BudgetExceeded:
            truncated = True
            break
        except _READ_ERRORS:
            skipped += 1
            continue
        if hit:
            results.append(hit)
    after = _file(manifest).stat()
    if before.st_ino != after.st_ino or before.st_mtime_ns != after.st_mtime_ns:
        warnings.append("旧知识库清单读取期间已变化，请重新读取。")
        return {}
    if truncated:
        warnings.append("已达旧知识读取或展示上限，结果不完整。")
    if skipped:
        warnings.append(f"已跳过 {skipped} 条敏感、失效或未通过完整性检查的旧知识。")
    if results:
        warnings.append("旧库人工摘要无独立校验，仅展示已核对快照的摘录。引用前请查看原件，确认是否仍有效。")
    return {"approved": results, "legacy_revision": revision, "legacy_truncated": truncated, "legacy_skipped": skipped}


def read_context(*, project: str, card: str | None = None, legacy: str | None = None,
                 limit: int = 3) -> dict:
    """Read explicitly requested inputs independently, without writes or raw error text."""
    warnings = []
    result = {"card": None, "approved": [], "warnings": warnings}
    if not isinstance(project, str) or not project.strip() or _sensitive(project):
        warnings.append("请提供不含敏感信息的项目全名或别名。")
        return result
    project = project.strip()
    if card is not None:
        try:
            result["card"] = _card(card, project, warnings)
        except _READ_ERRORS:
            warnings.append("无法安全读取指定项目卡，请核对真实文件路径、project_card 标记和卡片格式。")
    if legacy is not None:
        if type(limit) is not int or limit < 1:
            warnings.append("旧知识命中条数须为正整数。")
            return result
        terms = [project.casefold()]
        if result["card"]:
            terms.append(result["card"]["name"].casefold())
        try:
            result.update(_legacy(legacy, terms, limit, warnings))
        except _BudgetExceeded:
            warnings.append("旧知识库清单超过读取预算，未读取。")
        except _READ_ERRORS:
            warnings.append("无法安全读取旧知识库，请核对工作区路径及 manifest.json。")
    return result


def approved_profile(value: str, expected: str | None = None) -> dict:
    """Read the approved personal profile only. The old project map stays private."""
    try:
        base = _explicit(value)
        state = scan.read_json(_file(base / "profile/state.json"))
        meta = scan.read_json(_file(base / "knowledge/profile-context.json"))
        path = _file(base / "knowledge/profile-context.md", 2 * 1024 * 1024)
        raw = path.read_bytes()
        revision = loop.digest_bytes(raw)
        text = raw.decode("utf-8-sig").replace("\r\n", "\n")
        header, marker, body = text.partition("\n---\n")
        required = (
            "type: knowledge_asset", "knowledge_type: memory", "review_status: approved",
            "evidence_status: verified", "approved_scan_id: " + json.dumps(state["scan_id"]),
            "reviewed_at: " + json.dumps(state["reviewed_at"]),
        )
        if (not marker or not header.startswith("---\n")
                or not all(row in header.splitlines() for row in required)
                or state["status"] != "approved" or meta["context_status"] != "approved"
                or not state["scan_id"] or state["scan_id"] != meta["scan_id"]
                or not state["reviewed_at"] or state["reviewed_at"] != meta["approved_at"]
                or meta["profile_path"] != "knowledge/profile-context.md"
                or expected and expected != revision):
            raise ValueError
        excerpt = "\n".join(line for line in body.splitlines() if not _sensitive(line))
        return {"revision": revision, "approved_at": meta["approved_at"],
                "excerpt": excerpt[:1500], "truncated": len(excerpt) > 1500,
                "source": "knowledge/profile-context.md"}
    except _READ_ERRORS:
        return {}
