#!/usr/bin/env python3
"""Create a portable ZIP only from a newly initialized, empty workspace."""
from __future__ import annotations

import argparse
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def package(target):
    # No source workspace parameter. Only the fixed guide and clean init output go into the archive.
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp).resolve() / "我的助理"
        subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/assistant.py"),
                        "--workspace", str(work), "init"], check=True, stdout=subprocess.DEVNULL)
        files = {path.relative_to(work).as_posix(): path for path in work.rglob("*")}
        files.update({"开始使用.html": ROOT / "assets/开始使用.html", "LICENSE": ROOT / "LICENSE",
                      "THIRD_PARTY.md": ROOT / "THIRD_PARTY.md"})
        with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, path in sorted(files.items()):
                if path.is_symlink():
                    raise ValueError("拒绝打包链接")
                directory = path.is_dir()
                entry = zipfile.ZipInfo("我的助理/" + name + ("/" if directory else ""))
                entry.create_system = 3
                entry.external_attr = ((stat.S_IFDIR | 0o700) if directory else (stat.S_IFREG | 0o600)) << 16
                if directory:
                    entry.external_attr |= 0x10
                archive.writestr(entry, b"" if directory else path.read_bytes(),
                                 compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError("压缩包校验未通过")
    print(f"已生成空白工作区 {target}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", type=Path, help="新 ZIP 文件，若已存在则停止")
    package(cli.parse_args().target)
