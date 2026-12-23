from __future__ import annotations

from pathlib import Path

import pytest

from src.core.errors import ValidationError
from src.utils.paths import (
    is_reserved_windows_name,
    remove_empty_dirs,
    safe_join,
    sanitize_category,
    unique_destination,
    validate_relative_path,
)
from src.utils.redaction import redact


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        " lead.txt",
        "trail.txt ",
        "a\\b.txt",
        "/abs/path.txt",
        "C:/abs/path.txt",
        "../escape.txt",
        "a/../b.txt",
        "a//b.txt",
        "bad\x00name.txt",
        "bad:name.txt",
        "CON.txt",
        "folder/LPT1",
        "dot.",
        "a/name. ",
    ],
)
def test_validate_relative_path_rejects_unsafe(value: str):
    with pytest.raises(ValidationError):
        validate_relative_path(value)


def test_validate_relative_path_accepts_unicode_nested():
    assert validate_relative_path("项目资料/需求说明.md").as_posix() == "项目资料/需求说明.md"
    assert is_reserved_windows_name("nul.txt") is True
    assert is_reserved_windows_name("normal.txt") is False


def test_safe_join_blocks_escape(tmp_path: Path):
    base = tmp_path / "root"
    base.mkdir()
    assert safe_join(base, "a/b.txt") == base.resolve() / "a" / "b.txt"
    with pytest.raises(ValidationError):
        safe_join(base, "../outside.txt")


def test_safe_join_rejects_symlink_component(tmp_path: Path, monkeypatch):
    base = tmp_path / "root"
    base.mkdir()
    link = base / "link"
    link.mkdir()
    monkeypatch.setattr(Path, "is_symlink", lambda self: self == link)
    with pytest.raises(ValidationError, match="符号链接"):
        safe_join(base, "link/file.txt")


@pytest.mark.parametrize("value", ["", ".", "..", "a/b", "a\\b", "CON", "bad?", "x" * 51, "name."])
def test_sanitize_category_rejects_bad(value: str):
    with pytest.raises(ValidationError):
        sanitize_category(value)


def test_sanitize_category_collapses_whitespace():
    assert sanitize_category("  项目   资料  ") == "项目 资料"


def test_unique_destination_handles_existing_and_reserved(tmp_path: Path):
    target = tmp_path / "report.txt"
    target.write_text("one", encoding="utf-8")
    first = unique_destination(target)
    assert first.name == "report (1).txt"
    second = unique_destination(target, reserved={first})
    assert second.name == "report (2).txt"
    empty = tmp_path / "fresh.tar.gz"
    assert unique_destination(empty) == empty


def test_unique_destination_exhaustion(tmp_path: Path):
    target = tmp_path / "x.txt"
    target.write_text("x", encoding="utf-8")
    (tmp_path / "x (1).txt").write_text("x", encoding="utf-8")
    with pytest.raises(ValidationError, match="可用名称"):
        unique_destination(target, max_attempts=1)


def test_remove_empty_dirs_stops_at_root(tmp_path: Path):
    root = tmp_path / "ws"
    deep = root / "a" / "b" / "c"
    deep.mkdir(parents=True)
    remove_empty_dirs(deep, root)
    assert root.exists()
    assert not (root / "a").exists()


def test_redact_sensitive_patterns():
    key = "0123456789abcdef0123456789abcdef.FAKEKEY0123456789"
    text = f"Authorization: Bearer {key} phone=13812345678 id=110105199001011234"
    result = redact(text)
    assert "0123456789abcdef0123" not in result
    assert "13812345678" not in result
    assert "110105199001011234" not in result
    assert "[REDACTED" in result
    assert redact("普通文本 2026-12-23") == "普通文本 2026-12-23"
    assert redact("") == ""
