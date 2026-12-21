"""Read explicit v1 ingest manifests. Only verify_sources reads source bodies."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath, PureWindowsPath

import profile_scan as scan


MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = scan.MAX_ALLOWED_FILES
SHA256 = re.compile(r"[0-9a-f]{64}")
MINUTES = re.compile(
    r"https://(?:[a-zA-Z0-9-]+\.)*(?:feishu\.cn|larksuite\.com)/minutes/([A-Za-z0-9_-]{1,256})/?"
)


def _require(valid):
    if not valid:
        raise ValueError("来源清单格式、文件身份或授权路径不匹配，请检查原件并重新预览")


def _text(value):
    _require(isinstance(value, str) and value.strip() and value.isprintable())
    return value


def _argument(value):
    path = Path(_text(os.fspath(value))).expanduser()
    _require(".." not in path.parts)
    return path.absolute()


def _relative(value):
    posix = PurePosixPath(_text(value))
    _require(posix.parts and posix.as_posix() == value and ".." not in posix.parts
             and not posix.anchor and not PureWindowsPath(value).anchor and "\\" not in value
             and ":" not in value)
    if os.name == "nt":
        _require(all(part == part.rstrip(" .") for part in posix.parts))
    return Path(*posix.parts)


def _inspect(path, *, directory=False):
    # Check each ancestor before looking up anything beneath it, including junctions.
    _require(path.is_absolute() and ".." not in path.parts)
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        _require(not stat.S_ISLNK(info.st_mode)
                 and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    if directory:
        _require(stat.S_ISDIR(info.st_mode))
    else:
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return info


def _identity(info):
    return {"size_bytes": info.st_size, "st_dev": info.st_dev, "st_ino": info.st_ino,
            "mtime_ns": info.st_mtime_ns}


def _read(path, identity):
    """Refuse substitutions between preview, opening and the bounded read."""
    _require(_identity(_inspect(path)) == identity)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and _identity(info) == identity)
        data = stream.read(info.st_size + 1)
        _require(len(data) == info.st_size and _identity(os.fstat(stream.fileno())) == identity)
    _require(_identity(_inspect(path)) == identity)
    return data


def _unique(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _load(path):
    _require(not scan.denied_path(path, Path(path.anchor))[0])
    info = _inspect(path)
    _require(0 < info.st_size <= MAX_MANIFEST_BYTES)
    try:
        data = json.loads(_read(path, _identity(info)).decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError("无法读取来源清单，请使用有效的 UTF-8 JSON") from None
    _require(isinstance(data, dict) and type(data.get("manifest_version")) is int
             and data["manifest_version"] == 1 and isinstance(data.get("entries"), list)
             and len(data["entries"]) <= MAX_ENTRIES)
    return data


def _download(entry, staging):
    """The official PCS downloader has no revision field. Bind revisions to raw bytes."""
    download = entry["download"]
    remote = _text(entry.get("remote_path"))
    _require(remote.startswith("/") and download.get("remote_path") == remote)
    filename = _text(entry.get("filename"))
    _require(_relative(remote[1:]).name.strip()[:180] == filename)
    source_id = _text(entry.get("source_id"))
    key = hashlib.sha256(remote.encode()).hexdigest()[:24]
    _require(re.fullmatch(r"baidu_netdisk:[0-9]+", source_id) or source_id == f"baidu_netdisk:path:{key}")
    path = staging / "raw" / f"{source_id.rsplit(':', 1)[-1]}-{filename}"
    _require(download.get("local_path") == str(path))
    digest = _text(download.get("sha256"))
    return path, f"{source_id}@sha256:{digest}", digest, download.get("size_bytes"), "full_download"


def _source(data, entry, staging, root):
    provider = entry.get("provider", data.get("provider"))
    _require("provider" not in data or provider == data["provider"])
    if provider == "baidu_netdisk":
        download = entry.get("download")
        if (data.get("provider") != provider or data.get("retrieval") != "official_pcs_download"
                or not isinstance(download, dict) or download.get("status") != "downloaded"):
            return "百度网盘缺少完整下载原件，摘要、片段或元数据无法代替正文"
        _require(root in (staging, staging / "raw"))
        return _download(entry, staging)
    if provider == "local":
        # manifest_scan labels even hashed local originals as metadata_only.
        relative = _relative(entry.get("relative_path"))
        path = root / relative
        label = _text(data.get("root_label"))
        _require(entry.get("locator") == str(path) and entry.get("permissions") == "local_read"
                 and entry.get("source_id") == f"local:{label}:{relative.as_posix()}")
        coverage = "local_file"
    elif provider == "feishu_minutes":
        if entry.get("retrieval_status") != "content_retrieved" or not entry.get("transcript_file"):
            return "飞书妙记缺少已下载的转写正文"
        _require(root in (staging, staging / ".source"))
        url = _text(entry.get("locator"))
        match = MINUTES.fullmatch(url)
        _require(match and entry.get("source_url") == url and entry.get("permissions") == "user_read"
                 and entry.get("source_id") == f"feishu_minutes:{match[1]}")
        relative = _relative(entry["transcript_file"])
        _require(len(relative.parts) >= 2 and relative.parts[0] == ".source"
                 and relative.parts[1] not in ("history", "failed-refresh")
                 and relative.suffix.lower() in (".txt", ".md"))
        path = staging / relative
        coverage = "source_transcript"
    else:
        return "暂不支持该来源类型，未读取正文"
    version = entry.get("version")
    revision = f"{entry['source_id']}@v{version}"
    _require(type(version) is int and version > 0 and entry.get("revision_id") == revision)
    return path, revision, entry.get("content_sha256"), entry.get("size_bytes"), coverage


def select_sources(manifest: str, root: str) -> dict:
    """Select current entries only. The user supplies the source root independently."""
    records, gaps, ids = {}, [], set()
    try:
        manifest, root = _argument(manifest), _argument(root)
        _require(root.parent != root and root != Path.home())
        _inspect(root, directory=True)
        data = _load(manifest)
        for index, entry in enumerate(data["entries"], 1):
            _require(isinstance(entry, dict))
            _require(entry.get("record_status", "active") == "active")
            source = _source(data, entry, manifest.parent, root)
            if isinstance(source, str):
                gaps.append(f"第 {index} 项：{source}")
                continue
            path, revision, digest, size, coverage = source
            source_id = entry["source_id"]
            _require(root in path.parents and path != manifest and source_id not in ids
                     and str(path) not in records and type(size) is int and size >= 0
                     and SHA256.fullmatch(_text(digest)))
            ids.add(source_id)
            if scan.denied_path(path, Path(path.anchor))[0]:
                gaps.append(f"第 {index} 项：位于隐私排除范围")
                continue
            try:
                info = _inspect(path)
            except FileNotFoundError:
                gaps.append(f"第 {index} 项：原件缺失")
                continue
            _require(size == info.st_size)
            if not size or size > scan.loop.MAX_FILE_BYTES or not (
                scan.format_kind(path)[0] or path.suffix.lower() == ".pdf"
            ):
                gaps.append(f"第 {index} 项：空文件、超出大小限制或暂不支持的格式")
                continue
            records[str(path)] = {
                "provider": entry.get("provider", data.get("provider")), "source_id": source_id,
                "revision_id": revision, "sha256": digest, "coverage": coverage, **_identity(info),
            }
    except (OSError, RuntimeError, TypeError, UnicodeError):
        raise ValueError("无法安全读取清单或定位原件，请检查路径和文件类型") from None
    if not data["entries"]:
        gaps.append("清单没有当前条目，未读取历史记录或已删除项")
    return {"sources": list(records), "records": records, "gaps": gaps}


def verify_sources(records: dict) -> None:
    """Verify only caller-approved plan entries immediately before collection."""
    _require(isinstance(records, dict) and len(records) <= MAX_ENTRIES)
    try:
        for name, record in records.items():
            path = Path(_text(name))
            _require(isinstance(record, dict) and not scan.denied_path(path, Path(path.anchor))[0])
            identity = {key: record.get(key) for key in ("size_bytes", "st_dev", "st_ino", "mtime_ns")}
            _require(all(type(n) is int for n in identity.values())
                     and 0 < identity["size_bytes"] <= scan.loop.MAX_FILE_BYTES
                     and SHA256.fullmatch(_text(record.get("sha256"))))
            if hashlib.sha256(_read(path, identity)).hexdigest() != record["sha256"]:
                raise ValueError("原件 SHA-256 与清单不符，请重新导出清单并预览")
    except (OSError, TypeError, UnicodeError):
        raise ValueError("无法核验原件，请检查文件并重新预览") from None
