#!/usr/bin/env python3
"""backend 部署包打包脚本

用法：
    python backend/scripts/build_package.py [output_dir] [--no-models]

默认输出目录：项目根目录下的 dist/
输出文件名：copernicus-backend-{version}-{YYYYMMDD-HHMM}.tar.gz
--no-models：不打入 models/（模型体积可达数 GB，可单独传输）
"""

import argparse
import os
import stat
import tarfile
import tomllib
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent

# 相对于 backend/ 的顶层白名单：增减入包内容只改这里，避免无关文件意外入包
INCLUDE_ROOTS = [
    "src",
    "templates",
    "models",
    "scripts",
    "hotwords.txt",
    "pyproject.toml",
    ".env.example.public",
]

# 目录或文件名（相对 backend/ 的任一层级）命中即剔除
EXCLUDE_NAMES = frozenset({
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "tests", "uploads", "examples", ".env", ".env.prod", ".env.example", ".git", ".gitignore",
})
EXCLUDE_SUFFIXES = frozenset({".pyc", ".pyo"})
# 打包工具本身不属于运行时
EXCLUDE_FILES = frozenset({Path("scripts/build_package.py")})
CREDENTIAL_NAMES = frozenset({"auth.json", "credentials.json", "secrets.json"})
CREDENTIAL_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx"})
PUBLIC_TEMPLATE = Path(".env.example.public")


def _sensitive_name(name: str) -> bool:
    if name == ".env" or name.startswith(".env."):
        return True
    if name in CREDENTIAL_NAMES:
        return True
    return Path(name).suffix.lower() in CREDENTIAL_SUFFIXES


def _is_excluded(rel: Path) -> bool:
    """rel 为相对 backend/ 的路径。顶层公开模板是唯一例外。"""
    if rel == PUBLIC_TEMPLATE:
        return False
    return (
        rel in EXCLUDE_FILES
        or rel.suffix in EXCLUDE_SUFFIXES
        or any(part in EXCLUDE_NAMES or _sensitive_name(part) for part in rel.parts)
    )


def _regular_file(path: Path) -> bool:
    if path.is_symlink():
        return False
    try:
        return stat.S_ISREG(path.lstat().st_mode)
    except OSError:
        return False


def _iter_files(roots: list[str], base: Path):
    """不跟随符号链接。链接、嵌套环境文件和认证文件都不进入归档。"""
    for name in roots:
        entry = base / name
        if entry.is_symlink():
            continue
        if not entry.exists():
            print(f"[warn] 白名单条目不存在，已跳过：{name}")
            continue
        if _regular_file(entry):
            rel = Path(name)
            if not _is_excluded(rel):
                yield entry, rel
            continue
        if not entry.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(entry, followlinks=False):
            dirnames[:] = [
                item for item in dirnames
                if not (
                    Path(dirpath, item).is_symlink()
                    or item in EXCLUDE_NAMES
                    or _sensitive_name(item)
                )
            ]
            for filename in filenames:
                path = Path(dirpath, filename)
                if not _regular_file(path):
                    continue
                rel = path.relative_to(base)
                if not _is_excluded(rel):
                    yield path, rel


def _read_version(base: Path) -> str:
    """读取普通项目元数据中的版本。元数据本身是链接时不打开目标，改用兜底版本。"""
    meta = base / "pyproject.toml"
    try:
        info = meta.lstat()
    except OSError:
        return "0.0.0"
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return "0.0.0"
    try:
        with open(meta, "rb") as handle:
            return tomllib.load(handle)["project"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "0.0.0"


def build(
    output_dir: Path,
    include_models: bool = True,
    backend_dir: Path | None = None,
) -> tuple[Path, list[str]]:
    base = backend_dir or BACKEND_DIR
    roots = [r for r in INCLUDE_ROOTS if include_models or r != "models"]
    timestamp = datetime.now().strftime("%Y%m%d-%H%M")
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / f"copernicus-backend-{_read_version(base)}-{timestamp}.tar.gz"

    included: list[str] = []
    with tarfile.open(archive_path, "w:gz") as tar:
        for path, rel in _iter_files(roots, base):
            arcname = f"backend/{rel.as_posix()}"
            tar.add(path, arcname=arcname, recursive=False)
            included.append(arcname)
    return archive_path, included


def main() -> None:
    parser = argparse.ArgumentParser(description="打包 backend 部署包")
    parser.add_argument("output_dir", nargs="?", type=Path, default=BACKEND_DIR.parent / "dist")
    parser.add_argument("--no-models", action="store_true", help="不打入 models/ 目录")
    args = parser.parse_args()

    print(f"打包目录：{BACKEND_DIR}\n输出目录：{args.output_dir}\n")
    archive_path, included = build(args.output_dir, include_models=not args.no_models)

    print(f"已打包 {len(included)} 个文件")
    print(f"输出文件：{archive_path}")
    print(f"文件大小：{archive_path.stat().st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
