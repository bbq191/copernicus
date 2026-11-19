"""脱敏预检：合成夹具不得泄漏匹配文本，被拒绝的目标不得被打开。"""

import builtins
import importlib.util
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from copernicus.config import Settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
FIXTURE = BACKEND_DIR / "tests" / "fixtures" / "synthetic" / "meeting.txt"
PUBLIC_TEMPLATE = BACKEND_DIR / ".env.example.public"


def _load():
    path = BACKEND_DIR / "scripts" / "redaction_precheck.py"
    spec = importlib.util.spec_from_file_location("redaction_precheck", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@contextmanager
def _forbid_open(targets: list[Path]):
    """打开被拒绝目标的设备号和 inode 时立刻失败。只用于本测试的合成文件。"""
    idents = set()
    for target in targets:
        info = target.stat()
        idents.add((info.st_dev, info.st_ino))
    real_os_open = os.open
    real_open = builtins.open

    def os_open(path, flags, mode=0o777, *, dir_fd=None):
        fd = real_os_open(path, flags, mode, dir_fd=dir_fd)
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) in idents:
            os.close(fd)
            raise AssertionError("rejected target was opened")
        return fd

    def py_open(file, *args, **kwargs):
        handle = real_open(file, *args, **kwargs)
        try:
            info = os.fstat(handle.fileno())
        except OSError:
            return handle
        if (info.st_dev, info.st_ino) in idents:
            handle.close()
            raise AssertionError("rejected target was opened")
        return handle

    with patch("os.open", os_open), patch("builtins.open", py_open):
        yield


def test_synthetic_fixture_has_no_blocking_hits():
    mod = _load()
    findings = mod.scan_file(FIXTURE, FIXTURE.parent)
    assert findings == []
    assert "虚构示例" in FIXTURE.read_text(encoding="utf-8")


def test_secret_file_is_not_opened_and_match_text_is_absent(tmp_path: Path):
    mod = _load()
    sentinel = "synthetic-sentinel-do-not-print"
    hidden_file = tmp_path / ".env.prod"
    secret_key = "LLM_" + "API_KEY"
    hidden_file.write_text(f"{secret_key}=\"{sentinel}-value1\"\n", encoding="utf-8")
    email = "synthetic" + "@" + "example.com"
    ip = ".".join(("10", "1", "2", "3"))
    home = "/home" + "/synthetic"
    field = "pass" + "word"
    note = tmp_path / "note.txt"
    note.write_text(
        f"联系 {email} ，地址 {ip} ，家目录 {home} 。\n"
        f"{field}=\"{sentinel}-value2\"\n",
        encoding="utf-8",
    )
    with _forbid_open([hidden_file]):
        findings = mod.scan_roots([tmp_path])
    report = mod.format_report(findings)
    assert sentinel not in report
    assert email not in report
    assert ip not in report
    assert home not in report
    categories = {item.category for item in findings}
    assert "skipped_secret_file" in categories
    assert "private_ip" in categories
    assert "email_like" in categories
    assert "home_path" in categories
    assert "secret_assignment" in categories
    assert mod.blocking(findings)


def test_media_path_is_counted_without_reading(tmp_path: Path):
    mod = _load()
    media = tmp_path / "clip.wav"
    media.write_bytes(b"not-a-real-recording")
    with _forbid_open([media]):
        findings = mod.scan_file(media, tmp_path)
    assert findings == [mod.Finding("clip.wav", "skipped_media", 1)]


def test_symlinks_are_rejected_without_opening_targets(tmp_path: Path):
    mod = _load()
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "hidden.env"
    secret.write_text("synthetic-secret-body\n", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    (root / "alias.txt").symlink_to(secret)
    (root / "clip.wav").symlink_to(secret)
    linked_root = tmp_path / "linked-root"
    linked_root.symlink_to(outside, target_is_directory=True)
    parent = tmp_path / "parent-link"
    parent.symlink_to(outside, target_is_directory=True)

    with _forbid_open([secret]):
        inside = mod.scan_roots([root])
        as_root = mod.scan_roots([linked_root])
        via_parent = mod.scan_roots([parent / "hidden.env"])

    assert {item.category for item in inside} == {"skipped_symlink"}
    assert {item.category for item in as_root} == {"skipped_symlink"}
    assert {item.category for item in via_parent} == {"skipped_symlink"}
    assert mod.exit_code(inside) == 1


def test_pruned_directory_and_unknown_type_are_not_opened(tmp_path: Path):
    mod = _load()
    root = tmp_path / "tree"
    nested = root / "node_modules"
    nested.mkdir(parents=True)
    hidden = nested / "pkg.txt"
    hidden.write_text("synthetic-hidden\n", encoding="utf-8")
    unknown = root / "blob.dat"
    unknown.write_bytes(b"synthetic-bytes")
    with _forbid_open([hidden, unknown]):
        findings = mod.scan_roots([root])
        default_code = mod.exit_code(findings, strict=False)
        strict_code = mod.exit_code(findings, strict=True)
    categories = {item.category for item in findings}
    assert "skipped_dir" in categories
    assert "skipped_unlisted" in categories
    assert default_code == 0
    assert strict_code == 2


def test_read_error_exits_nonzero(tmp_path: Path, monkeypatch):
    mod = _load()
    target = tmp_path / "blocked.txt"
    target.write_text("synthetic\n", encoding="utf-8")

    def boom(path: Path, limit: int) -> bytes:
        raise OSError(13, "denied")

    monkeypatch.setattr(mod, "_read_nofollow", boom)
    assert mod.main([str(target)]) == 1
    report = mod.format_report(mod.scan_roots([target]))
    assert "denied" not in report
    assert "unreadable" in report


def test_missing_unreadable_and_oversized_are_nonzero(tmp_path: Path, monkeypatch):
    mod = _load()
    assert mod.main([str(tmp_path / "missing-input")]) == 1

    blocked = tmp_path / "blocked.txt"
    blocked.write_text("synthetic\n", encoding="utf-8")
    blocked.chmod(0)
    try:
        if os.geteuid() != 0:
            assert mod.main([str(blocked)]) == 1
    finally:
        blocked.chmod(0o644)

    monkeypatch.setattr(mod, "_MAX_BYTES", 4)
    oversized = tmp_path / "big.txt"
    oversized.write_text("abcdef", encoding="utf-8")
    with _forbid_open([oversized]):
        assert mod.main([str(oversized)]) == 2


def test_secret_assignment_heuristic_covers_prefix_and_bare_value(tmp_path: Path):
    mod = _load()
    key = "SERVICE_" + "API_KEY"
    quoted = "synthetic" + "value99"
    bare_key = "pass" + "word"
    bare = "synthetic" + "bare99"
    sample = tmp_path / "sample.txt"
    sample.write_text(f"{key}=\n{key}=\"{quoted}\"\n{bare_key}={bare}\n", encoding="utf-8")
    findings = mod.scan_file(sample, tmp_path)
    report = mod.format_report(findings)
    assert quoted not in report
    assert bare not in report
    matched = [item for item in findings if item.category == "secret_assignment"]
    assert len(matched) == 1
    assert matched[0].count == 2


def test_public_template_is_placeholders_only():
    text = PUBLIC_TEMPLATE.read_text(encoding="utf-8")
    assert "\nLLM_API_KEY=\n" in text
    assert "待权属确认" in text
    mod = _load()
    assert mod.scan_file(PUBLIC_TEMPLATE, PUBLIC_TEMPLATE.parent) == []


def test_swagger_dist_base_defaults_and_can_be_overridden(monkeypatch):
    default = Settings(_env_file=None).swagger_ui_dist_base
    assert default == "https://registry.npmmirror.com/swagger-ui-dist/5/files"
    monkeypatch.setenv("SWAGGER_UI_DIST_BASE", "https://example.com/swagger-ui-dist")
    overridden = Settings(_env_file=None).swagger_ui_dist_base
    assert overridden == "https://example.com/swagger-ui-dist"
    assert (REPO_DIR / "frontend" / "vite.config.ts").read_text(encoding="utf-8").count("devApiProxy") >= 2
