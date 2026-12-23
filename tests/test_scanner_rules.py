from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from src.core.errors import ValidationError
from src.core.models import FileInfo
from src.core.rules import RuleClassifier
from src.core.scanner import scan_workspace


def test_scan_workspace_skips_hidden_protected_and_target(workspace: Path, config):
    result = scan_workspace(workspace, config)
    paths = {item.relative_path for item in result.files}
    assert paths == {
        "项目资料/需求说明_v2.md",
        "项目资料/项目例会纪要.txt",
        "票据/报销单_示例.txt",
        "图片/校园秋景照片.png",
        "学习资料/操作系统复习笔记.txt",
        "学习资料/数据库作业统计_示例.csv",
        "项目备份_2026-11.zip",
        "待确认/misc_notes.dat",
    }
    assert all(not path.startswith(".") for path in paths)
    assert "organized/已整理.txt" not in paths
    assert "Thumbs.db" not in paths
    assert result.skipped_count >= 4
    by_path = {item.relative_path: item for item in result.files}
    assert by_path["票据/报销单_示例.txt"].suffix == ".txt"
    assert by_path["票据/报销单_示例.txt"].size > 0


def test_scan_snippets_are_opt_in_and_bounded(workspace: Path, config):
    without = scan_workspace(workspace, config, include_snippets=False)
    assert all(item.snippet is None for item in without.files)
    with_snippets = scan_workspace(workspace, config, include_snippets=True)
    by_path = {item.relative_path: item for item in with_snippets.files}
    assert "需求说明" in (by_path["项目资料/需求说明_v2.md"].snippet or "")
    assert by_path["待确认/misc_notes.dat"].snippet is None
    tiny_config = replace(config, snippet_chars=3)
    tiny = scan_workspace(workspace, tiny_config, include_snippets=True)
    tiny_by_path = {item.relative_path: item for item in tiny.files}
    assert len(tiny_by_path["项目资料/需求说明_v2.md"].snippet or "") <= 3


def test_scan_rejects_missing_and_file_workspace(tmp_path: Path, config):
    with pytest.raises(ValidationError, match="不存在"):
        scan_workspace(tmp_path / "missing", config)
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(ValidationError, match="不是目录"):
        scan_workspace(file_path, config)


def test_scan_enforces_max_files(workspace: Path, config):
    with pytest.raises(ValidationError, match="超过上限"):
        scan_workspace(workspace, replace(config, max_files=2))


def test_scan_skips_symlink_file(workspace: Path, config, monkeypatch):
    link = workspace / "link.txt"
    link.write_text("linked fixture", encoding="utf-8")
    monkeypatch.setattr(Path, "is_symlink", lambda self: self == link)
    paths = {item.relative_path for item in scan_workspace(workspace, config).files}
    assert "link.txt" not in paths


def test_rule_classifier_prefers_matching_keywords(config):
    classifier = RuleClassifier(config)
    result = classifier.classify(
        FileInfo("票据/差旅发票_示例.png", 10, ".png", "2026-01-01T00:00:00+08:00")
    )
    assert result.category == "票据"
    assert result.confidence >= 0.9
    assert "发票" in result.reason


def test_rule_classifier_extension_only_and_fallback(config):
    classifier = RuleClassifier(config)
    image = classifier.classify(FileInfo("holiday.png", 10, ".png", "now"))
    assert image.category in {"图片", "票据"}
    unknown = classifier.classify(FileInfo("mystery.dat", 3, ".dat", "now"))
    assert unknown.category == "待确认"
    assert unknown.confidence < config.rule_min_confidence


def test_rule_hints_cover_all_files(config, scan):
    hints = RuleClassifier(config).hints(scan.files)
    assert set(hints) == {item.relative_path for item in scan.files}
    assert hints["项目备份_2026-11.zip"]["category"] == "压缩包"
