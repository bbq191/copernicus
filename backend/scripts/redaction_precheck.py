#!/usr/bin/env python3
"""源码文本的启发式预检。

只打印路径、类别和次数，不打印匹配内容。软链接（含扫描根、父目录和文件）
一律不跟随、不打开。只有白名单里的普通源码文本才会读取；凭据名称、媒体和
未知类型只登记。缺失和不可读返回 1；打算读取却因过大或二进制而未完成返回 2。
故意跳过的锁文件、媒体、未知类型和剪枝目录在非严格模式下不导致失败。
`--strict` 把未知类型也视为未完成。计数为零不等于可以发布，也不能代替人工范围审查。
"""

from __future__ import annotations

import argparse
import errno
import os
import re
import stat
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

SKIP_DIR_NAMES = frozenset({
    ".git", "node_modules", ".venv", "venv", "models", "uploads", "dist",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
})
SKIP_LOCKFILES = frozenset({"package-lock.json", "uv.lock", "pnpm-lock.yaml"})
MEDIA_SUFFIXES = frozenset({
    ".wav", ".mp3", ".m4a", ".flac", ".ogg", ".mp4", ".mov", ".avi", ".mkv", ".webm",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".har", ".pt", ".onnx", ".bin",
    ".safetensors", ".ttf", ".woff", ".woff2", ".zip", ".gz", ".tgz", ".tar", ".pyc",
})
CREDENTIAL_NAMES = frozenset({
    "auth.json", "credentials.json", "secrets.json",
    ".netrc", ".npmrc", ".pypirc",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
})
CREDENTIAL_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx"})
TEXT_SUFFIXES = frozenset({
    ".py", ".pyi", ".toml", ".cfg", ".ini", ".md", ".txt", ".rst",
    ".yml", ".yaml", ".json", ".sh", ".bash", ".ts", ".tsx", ".js", ".jsx",
    ".mjs", ".cjs", ".css", ".html", ".svg", ".in", ".xml",
})
TEXT_NAMES = frozenset({".gitignore", "Dockerfile", "Makefile", "LICENSE", "NOTICE"})
PUBLIC_TEMPLATE_NAME = ".env.example.public"

# 这些类别表示检查没有可靠完成，或命中了需要人看的内容。
ERROR_CATEGORIES = frozenset({
    "missing_root", "unreadable", "rejected_path", "skipped_symlink",
    "private_ip", "email_like", "home_path", "secret_assignment", "skipped_secret_file",
})
# 白名单文件没能读完。退出码 2。
INCOMPLETE_CATEGORIES = frozenset({"too_large_unscanned", "skipped_binary"})
# 只在 --strict 时视为未完成。未知类型默认是有意不读。
STRICT_INCOMPLETE = frozenset({"skipped_unlisted"})

_MAX_BYTES = 2_000_000


def _patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    # 家目录标记用字符码拼接，避免规则文本扫描自己。
    tilde_home = chr(126) + chr(47)
    user_home = "/home/"
    key = r"(?:[A-Za-z0-9]+[_-])*(?:api[_-]?key|secret|access[_-]?token|password)"
    quoted = r"(?:\"[^\"\s]{8,}\"|'[^'\s]{8,}')"
    bare = r"[A-Za-z0-9+/=._-]{8,}"
    return (
        ("private_ip", re.compile(
            r"\b(?:10\.\d{1,3}(?:\.\d{1,3}){2}|192\.168\.\d{1,3}\.\d{1,3}|"
            r"172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
        )),
        ("email_like", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
        ("home_path", re.compile(rf"(?:{re.escape(tilde_home)}|{re.escape(user_home)}[A-Za-z0-9._-]+)")),
        ("secret_assignment", re.compile(
            rf"(?i)(?<![A-Za-z0-9]){key}[ \t]*[:=][ \t]*(?:{quoted}|{bare})"
        )),
    )


_PATTERNS = _patterns()


@dataclass(frozen=True)
class Finding:
    path: str
    category: str
    count: int


class _TooLarge(Exception):
    pass


def _absolute(path: Path) -> Path:
    """变成绝对路径，但不解析、不跟随符号链接。"""
    return path if path.is_absolute() else path.absolute()


def _has_symlink_or_dotdot(path: Path) -> str | None:
    absolute = _absolute(path)
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        if part in ("", "."):
            continue
        if part == "..":
            return "rejected_path"
        current = current / part
        try:
            if current.is_symlink():
                return "skipped_symlink"
        except OSError:
            return "unreadable"
    return None


def _secret_name(name: str) -> bool:
    if name == PUBLIC_TEMPLATE_NAME:
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    if name in CREDENTIAL_NAMES:
        return True
    return Path(name).suffix.lower() in CREDENTIAL_SUFFIXES


def _text_candidate(path: Path) -> bool:
    return path.name == PUBLIC_TEMPLATE_NAME or path.name in TEXT_NAMES or path.suffix.lower() in TEXT_SUFFIXES


def _classify_unopened(path: Path) -> str | None:
    name = path.name
    if _secret_name(name):
        return "skipped_secret_file"
    if name in SKIP_LOCKFILES:
        return "skipped_lockfile"
    if path.suffix.lower() in MEDIA_SUFFIXES:
        return "skipped_media"
    if not _text_candidate(path):
        return "skipped_unlisted"
    return None


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _open_nofollow(path: Path) -> int:
    """从锚点逐段打开。任一段是符号链接时由 O_NOFOLLOW 失败，不替换成目标。"""
    absolute = _absolute(path)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    dirfd = os.open(absolute.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        parts = [part for part in absolute.parts[1:] if part not in ("", ".")]
        for index, part in enumerate(parts):
            if part == "..":
                raise OSError(errno.EPERM, "rejected parent segment")
            flags = os.O_RDONLY | nofollow
            if index != len(parts) - 1:
                flags |= os.O_DIRECTORY
            nxt = os.open(part, flags, dir_fd=dirfd)
            os.close(dirfd)
            dirfd = nxt
        return dirfd
    except Exception:
        os.close(dirfd)
        raise


def _read_nofollow(path: Path, max_bytes: int) -> bytes:
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        raise OSError(errno.ELOOP, "symlink")
    if not stat.S_ISREG(info.st_mode):
        raise OSError(errno.EINVAL, "not regular")
    if info.st_size > max_bytes:
        raise _TooLarge()
    fd = _open_nofollow(path)
    try:
        confirmed = os.fstat(fd)
        if not stat.S_ISREG(confirmed.st_mode) or confirmed.st_size > max_bytes:
            raise _TooLarge() if confirmed.st_size > max_bytes else OSError(errno.EINVAL, "not regular")
        remaining = confirmed.st_size
        chunks: list[bytes] = []
        while remaining:
            piece = os.read(fd, min(remaining, 1024 * 1024))
            if not piece:
                break
            chunks.append(piece)
            remaining -= len(piece)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _scan_text(text: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    for category, pattern in _PATTERNS:
        count = sum(1 for _ in pattern.finditer(text))
        if count:
            counts[category] = count
    return counts


def _oserror_category(exc: OSError) -> str:
    if exc.errno == errno.ELOOP:
        return "skipped_symlink"
    return "unreadable"


def scan_file(path: Path, root: Path, max_bytes: int | None = None) -> list[Finding]:
    """扫描一个已确认不是目录的路径。被拒绝的目标不会打开。"""
    limit = _MAX_BYTES if max_bytes is None else max_bytes
    rel = _rel(path, root)
    boundary = _has_symlink_or_dotdot(path)
    if boundary is not None:
        return [Finding(rel, boundary, 1)]
    if not path.exists():
        return [Finding(rel, "missing_root", 1)]
    kind = _classify_unopened(path)
    if kind is not None:
        return [Finding(rel, kind, 1)]
    try:
        blob = _read_nofollow(path, limit)
    except _TooLarge:
        return [Finding(rel, "too_large_unscanned", 1)]
    except OSError as exc:
        return [Finding(rel, _oserror_category(exc), 1)]
    if b"\0" in blob[:1024]:
        return [Finding(rel, "skipped_binary", 1)]
    counts = _scan_text(blob.decode("utf-8", errors="replace"))
    return [Finding(rel, category, count) for category, count in sorted(counts.items())]


def _walk(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            findings.append(Finding(_rel(current, root), "unreadable", 1))
            continue
        for entry in sorted(entries, key=lambda item: item.name):
            child = Path(entry.path)
            try:
                is_link = entry.is_symlink()
            except OSError:
                findings.append(Finding(_rel(child, root), "unreadable", 1))
                continue
            if is_link:
                findings.append(Finding(_rel(child, root), "skipped_symlink", 1))
                continue
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                findings.append(Finding(_rel(child, root), "unreadable", 1))
                continue
            if is_dir:
                if entry.name in SKIP_DIR_NAMES:
                    findings.append(Finding(_rel(child, root), "skipped_dir", 1))
                    continue
                stack.append(child)
                continue
            findings.extend(scan_file(child, root))
    return findings


def scan_roots(roots: list[Path]) -> list[Finding]:
    findings: list[Finding] = []
    for root in roots:
        path = _absolute(root)
        boundary = _has_symlink_or_dotdot(path)
        if boundary is not None:
            findings.append(Finding(path.as_posix(), boundary, 1))
            continue
        if not path.exists():
            findings.append(Finding(path.as_posix(), "missing_root", 1))
            continue
        try:
            mode = os.lstat(path).st_mode
        except OSError:
            findings.append(Finding(path.as_posix(), "unreadable", 1))
            continue
        if stat.S_ISREG(mode):
            findings.extend(scan_file(path, path.parent))
        elif stat.S_ISDIR(mode):
            findings.extend(_walk(path))
        else:
            findings.append(Finding(path.as_posix(), "skipped_unlisted", 1))
    return findings


def exit_code(findings: list[Finding], *, strict: bool = False) -> int:
    categories = {item.category for item in findings if item.count}
    if categories & ERROR_CATEGORIES:
        return 1
    incomplete = set(INCOMPLETE_CATEGORIES)
    if strict:
        incomplete |= STRICT_INCOMPLETE
    if categories & incomplete:
        return 2
    return 0


def blocking(findings: list[Finding]) -> bool:
    return exit_code(findings) != 0


def format_report(findings: list[Finding]) -> str:
    return "\n".join(f"{item.path}\t{item.category}\t{item.count}" for item in findings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="脱敏预检：只打印路径、类别和次数")
    parser.add_argument("paths", nargs="*", type=Path, help="要扫描的文件或目录；默认当前目录")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="未知类型也视为未完成并返回 2；默认只登记、不因此失败",
    )
    args = parser.parse_args(argv)
    roots = args.paths or [Path.cwd()]
    findings = scan_roots(roots)
    report = format_report(findings)
    if report:
        print(report)
    return exit_code(findings, strict=args.strict)


if __name__ == "__main__":
    sys.exit(main())
