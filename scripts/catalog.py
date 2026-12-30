"""Build a private, paged inventory. Never open source files or touch ingest state."""
from __future__ import annotations

import json
import re
import stat
import sys
from collections import Counter, defaultdict
from pathlib import Path

import knowledge_loop as loop
import profile_scan as scan

INDEX = "电脑清单.md"
PAGE_SIZE = 150
LINKS_PER_PAGE = 100
EXTRA_ROOTS = ("Music", "音乐", "Movies", "影片", "Videos", "视频")
FORMATS = {
    "文档": "md markdown org txt rst rtf doc docx docm odt pdf pages wps epub mobi azw3 tex log",
    "表格": "csv tsv xls xlsx xlsm xlsb ods numbers et",
    "演示": "ppt pptx pptm odp dps",
    "图像": ("jpg jpeg jfif png gif bmp webp heic heif avif tif tiff ico svg psd psb ai eps "
             "raw arw cr2 cr3 crw nef nrw dng raf orf rw2 pef srw 3fr iiq rwl x3f erf mrw mos"),
    "视频": "mp4 mov mkv avi webm m4v mpg mpeg mts m2ts flv wmv 3gp mxf braw r3d",
    "音频": "mp3 m4a wav ogg flac aac wma aiff aif opus amr mid midi caf",
    "压缩包": "zip rar tar gz tgz bz2 xz zst 7z iso dmg cab lz4",
    "代码": ("py pyw ipynb js mjs ts jsx tsx go rs swift kt c cc cpp h hpp rb php sh bash "
             "java cs vue css scss html htm sql lua r dart xml yaml yml toml json jsonl"),
}
KINDS = {"." + ext: kind for kind, exts in FORMATS.items() for ext in exts.split()}
REASONS = {
    "hidden_or_mount": "隐藏目录或挂载点",
    "hidden_or_hardlink": "隐藏文件或多处硬链接",
    "sensitive_or_cache_directory": "敏感或缓存目录",
    "credential_or_secret_pattern": "疑似凭证或敏感名称",
    "assistant_workspace": "助理工作区或工具目录",
    "directory_link": "目录链接",
    "link_or_not_file": "链接或非常规文件",
    "duplicate_nested_root": "重复或嵌套来源",
    "unreadable_directory": "无法遍历的目录",
    "stat_error": "无法读取属性的文件",
    "unavailable_root": "无法使用的常用目录",
}


def kind(path):
    suffix = path.suffix.casefold()
    if suffix in KINDS:
        return KINDS[suffix]
    return "文档" if scan.format_kind(path)[0] else "其他"


def sensitive(name):
    return scan.SENSITIVE.search(name) or scan.SECRET_LINE_RE.search(name)


def literal(path):
    """Preserve spaces and newlines reversibly without creating active Markdown."""
    value = json.dumps(str(path), ensure_ascii=False)[1:-1]
    value = re.sub(r"[`|\[\]<>\u0085\u2028\u2029\u202a-\u202e\u2066-\u2069\ud800-\udfff]",
                   lambda m: "\\u%04x" % ord(m[0]), value)
    return '`"' + value + '"`'


def is_mount(path):
    # Path.is_mount does not support Windows in Python 3.10/3.11.
    return path == path.parent if sys.platform == "win32" else path.is_mount()


def hidden(path, info=None):
    if path.name.startswith("."):
        return True
    attrs = getattr(info or path.lstat(), "st_file_attributes", 0)
    return bool(attrs & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))


def select_roots(args, home, skipped):
    if not args.common and not args.source:
        raise ValueError("请用 --source 指定资料目录，或确认使用 --common")
    candidates = []
    if args.common:
        names = [n for _, choices in scan.ROOT_SPECS for n in choices] + list(EXTRA_ROOTS)
        for name in names:
            path = home / name
            if scan.is_link(path):
                skipped["directory_link"] += 1
            elif path.is_dir():
                candidates.append((path, False))
    for raw in args.source:
        if not str(raw).strip():
            raise ValueError("来源不能为空")
        candidates.append((loop.lexical_path(raw), True))

    roots = []
    for path, explicit in candidates:
        try:
            # Keep the system's /tmp and /var aliases on macOS, never a user-created link.
            aliases = ("/tmp", "/var", "/etc") if sys.platform == "darwin" else ()
            if scan.is_link(path) or any(scan.is_link(p) and str(p) not in aliases for p in path.parents):
                raise ValueError
            root = path.resolve(strict=True)
            if (root == home or root in home.parents or is_mount(root)
                    or root == Path("/Volumes") or any(sensitive(p) for p in root.parts)
                    or any(scan.denied_path(p, p.parent)[0] for p in (root, *root.parents))):
                raise ValueError
            discovered = scan.discover_roots(home, [str(path)], only_sources=True)
            if not discovered:
                raise ValueError
            roots.append(Path(discovered[0]["path"]))
        except (OSError, ValueError, RuntimeError):
            if explicit:
                raise ValueError("请选可访问的普通资料目录或文件，避开整盘、主目录、工作区、链接和敏感路径") from None
            skipped["unavailable_root"] += 1

    selected = []
    for root in sorted(roots, key=lambda p: (len(p.parts), str(p))):
        if any(root.is_relative_to(parent) for parent in selected):
            skipped["duplicate_nested_root"] += 1
        else:
            selected.append(root)
    if not selected:
        raise ValueError("没有可供盘点的来源，请用 --source 指定资料目录")
    return selected


def link(path, title):
    return f"[[{path[:-3]}|{title}]]"


def run(args, base, vault, stage, *, local, clean, put, publish_generated, collect=None):
    skipped, counts = Counter(), Counter()
    roots = select_roots(args, Path.home().resolve(), skipped)
    # Isolate different selections so an older page never refers to the wrong root numbers.
    scope = loop.digest_text(json.dumps([str(p) for p in roots]))[:16]
    folder = f"分类清单/{scope}"
    buffers, by_kind = defaultdict(list), defaultdict(list)
    pages = []
    large = total = 0

    def publish(name, body):
        path = publish_generated(base, f"{folder}/{name}.md", body)
        pages.append(path)
        return path

    def flush(group):
        rows = buffers[group]
        number = len(by_kind[group]) + 1
        body = [
            f"# {group} · 第 {number} 页", "",
            "请从最新的「电脑清单」核对来源编号。只有文件属性，主题仅根据名称推测。", "",
            "| 来源 | 相对位置 | 大小（字节） | 主题提示（待确认） |",
            "| --- | --- | ---: | --- |", *rows, "",
        ]
        by_kind[group].append(publish(f"{group}-{number:04d}", "\n".join(body)))
        rows.clear()

    def skip(_path, reason):
        skipped[reason] += 1

    def visit(directory):
        if collect:
            try:
                if hidden(directory) or is_mount(directory):
                    skipped["hidden_or_mount"] += 1
                    return False
            except OSError:
                skipped["unreadable_directory"] += 1
                return False
        if sensitive(directory.name) or scan.denied_path(directory, directory.parent)[0]:
            skipped["sensitive_or_cache_directory"] += 1
            return False
        return True

    source_map = []
    for i, root in enumerate(roots, 1):
        source_map.append(f"- {i} · {literal(root.parent if root.is_file() else root)}")
        for path, relative in scan.iter_files(root, on_skip=skip, on_directory=visit):
            denied, reason = scan.denied_path(path, root)
            if denied or any(sensitive(p) for p in relative.parts):
                skipped[reason or "credential_or_secret_pattern"] += 1
                continue
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path:
                    skipped["link_or_not_file"] += 1
                    continue
            except (OSError, RuntimeError):
                skipped["stat_error"] += 1
                continue
            if collect:
                if hidden(path, info) or info.st_nlink > 1:
                    skipped["hidden_or_hardlink"] += 1
                    continue
                collect(root, path, relative, info)
            group = kind(path)
            topic = scan.classify(relative, "")[0]
            size = info.st_size
            big = size > loop.MAX_FILE_BYTES
            total += size
            large += int(big)
            counts[group] += 1
            buffers[group].append(
                f"| {i} | {literal(relative.as_posix())} | {size}{' · 大文件' if big else ''} | {topic} |"
            )
            if len(buffers[group]) >= PAGE_SIZE:
                flush(group)

    complete = not any(skipped[k] for k in ("stat_error", "unreadable_directory", "unavailable_root"))
    files = sum(counts.values())
    lines = [
        "# 电脑清单", "",
        f"共 {files} 份，合计 {total:,} 字节。超过 {loop.MAX_FILE_BYTES // 2**20} MiB 的有 {large} 份。",
        "已遍历所选范围，排除项见下方。" if complete else "部分位置无法遍历，清单不完整，请查看跳过原因。",
        ("这是目录清单。自动建库的正文读取结果另见资料地图，原件保留在原处。" if collect else
         "仅按文件名和属性盘点，未打开或移动原件。主题提示待确认。"), "",
        "## 按类型浏览", "",
    ]
    for group in [*FORMATS, "其他"]:
        if buffers[group]:
            flush(group)
        refs = by_kind[group]
        if not refs:
            continue
        first = link(refs[0], group)
        # Keep even very large categories off the home page.
        extra = ""
        if len(refs) > 1:
            following = ""
            for start in reversed(range(0, len(refs), LINKS_PER_PAGE)):
                chunk = refs[start:start + LINKS_PER_PAGE]
                links = [f"- {link(p, f'第 {i} 页')}" for i, p in enumerate(chunk, start + 1)]
                body = [f"# {group} · 共 {len(refs)} 页", "", *links, "", following, ""]
                directory = publish(f"{group}-目录-{start + 1:04d}", "\n".join(body))
                following = link(directory, "下一批页码")
            extra = " · " + link(directory, f"全部 {len(refs)} 页")
        lines.append(f"- {first} · {counts[group]} 份{extra}")
    if not files:
        lines.append("本次范围内没有可列出的文件。")
    lines += [
        "", "## 找回原件", "", "将来源编号对应的目录和相对位置拼在一起。位置用 JSON 字符串表示，特殊字符已转义。",
        "只以本页链接的分类清单为准。旧页和手工改过的页面会保留。", "", *source_map,
        "", "## 跳过的项目", "",
    ]
    lines.extend(f"- {clean(REASONS.get(k, k))} × {n}" for k, n in sorted(skipped.items()))
    if not skipped:
        lines.append("无。")
    index = publish_generated(base, INDEX, "\n".join(lines) + "\n")
    return dict(index=index, pages=pages, counts=dict(counts), files=files, size_bytes=total,
                large_files=large, skipped=dict(skipped), complete=complete, truncated=False,
                metadata_only=True,
                next="先请本人挑文件，说明只预览不打开。选好后用 plan 预览并停下，等下一次同意再 build。")
