from __future__ import annotations

import copy
from pathlib import Path

import pytest

from src.config import OrganizerConfig
from src.core.errors import ValidationError
from src.core.executor import build_preview, execute_plan
from src.core.transaction import list_transactions
from tests.conftest import build_plan


def test_dry_run_does_not_touch_files(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    before = {
        path.relative_to(workspace).as_posix(): path.read_bytes()
        for path in workspace.rglob("*")
        if path.is_file()
    }
    result = execute_plan(plan, workspace, config, apply=False)
    after = {
        path.relative_to(workspace).as_posix(): path.read_bytes()
        for path in workspace.rglob("*")
        if path.is_file()
    }
    assert result.dry_run is True
    assert result.moved == 0
    assert result.failed == 0
    assert sum(item.status == "move" for item in result.preview) == 7
    assert sum(item.status == "skip" for item in result.preview) == 1
    assert result.transaction is None
    assert before == after
    assert list_transactions(workspace) == []


def test_apply_moves_files_and_records_transaction(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    result = execute_plan(plan, workspace, config, apply=True)
    assert result.dry_run is False
    assert result.moved == 7
    assert result.skipped == 1
    assert result.failed == 0
    assert result.status == "completed"
    assert result.transaction is not None
    assert result.transaction.status == "completed"
    assert len(result.transaction.moves) == 7
    assert all(move.status == "done" for move in result.transaction.moves)

    moved = workspace / "organized" / "项目资料" / "需求说明_v2.md"
    assert moved.is_file()
    assert moved.read_text(encoding="utf-8") == "# 需求说明\n"
    assert not (workspace / "项目资料" / "需求说明_v2.md").exists()
    assert (workspace / "待确认" / "misc_notes.dat").is_file()
    assert not (workspace / "organized" / "待确认" / "misc_notes.dat").exists()
    assert (workspace / "organized" / "已整理.txt").read_text(encoding="utf-8") == "existing"
    assert len(list_transactions(workspace)) == 1


def test_execute_is_idempotent_on_repeat(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    first = execute_plan(plan, workspace, config, apply=True)
    assert first.moved == 7
    second = execute_plan(plan, workspace, config, apply=True)
    assert second.dry_run is False
    assert second.moved == 0
    assert second.failed == 0
    assert second.transaction is None
    assert second.status == "no-op"
    assert sum(item.status == "already_done" for item in second.preview) == 7
    assert len(list_transactions(workspace)) == 1


def test_existing_destination_is_renamed_not_overwritten(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    target = workspace / "organized" / "票据" / "报销单_示例.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("existing", encoding="utf-8")
    preview = build_preview(plan, workspace, config)
    item = next(item for item in preview if item.source == "票据/报销单_示例.txt")
    assert item.destination == "organized/票据/报销单_示例 (1).txt"
    result = execute_plan(plan, workspace, config, apply=True)
    assert result.failed == 0
    assert target.read_text(encoding="utf-8") == "existing"
    renamed = workspace / "organized" / "票据" / "报销单_示例 (1).txt"
    assert renamed.read_text(encoding="utf-8") == "报销单\n"


def test_two_same_named_sources_get_distinct_targets(workspace: Path, config: OrganizerConfig):
    (workspace / "项目资料" / "重复文件.md").write_text("A", encoding="utf-8")
    (workspace / "图片" / "重复文件.md").write_text("B", encoding="utf-8")
    plan = build_plan(workspace, config)
    duplicate_items = [item for item in plan.items if item.source.endswith("重复文件.md")]
    assert len(duplicate_items) == 2
    preview = build_preview(plan, workspace, config)
    destinations = {
        item.destination
        for item in preview
        if item.source.endswith("重复文件.md") and item.status == "move"
    }
    assert len(destinations) == 2
    result = execute_plan(plan, workspace, config, apply=True)
    assert result.failed == 0
    contents = sorted(
        (workspace / rel).read_text(encoding="utf-8")
        for rel in destinations
        if rel is not None
    )
    assert contents == ["A", "B"]


def test_failure_midway_is_recorded_and_undo_recovers(
    workspace: Path, config: OrganizerConfig, monkeypatch
):
    plan = build_plan(workspace, config)
    import src.core.executor as executor_module

    original = executor_module._move_file
    calls = {"count": 0}

    def flaky_move(source: Path, destination: Path) -> None:
        calls["count"] += 1
        if calls["count"] == 2:
            raise PermissionError("simulated lock 13812345678")
        original(source, destination)

    monkeypatch.setattr(executor_module, "_move_file", flaky_move)
    result = execute_plan(plan, workspace, config, apply=True)
    assert result.status == "completed_with_errors"
    assert result.failed == 1
    assert result.moved == 6
    assert result.transaction is not None
    assert sum(move.status == "failed" for move in result.transaction.moves) == 1
    assert "13812345678" not in " ".join(move.message for move in result.transaction.moves)

    from src.core.undo import undo_transaction

    undone = undo_transaction(workspace, config, apply=True)
    assert undone.failed == 0
    assert undone.restored == 6
    assert undone.transaction.status == "undone"
    assert (workspace / "项目资料" / "需求说明_v2.md").is_file()
    assert (workspace / "票据" / "报销单_示例.txt").is_file()


def test_missing_source_preview_and_failed_result(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    (workspace / "票据" / "报销单_示例.txt").unlink()
    preview = build_preview(plan, workspace, config)
    item = next(item for item in preview if item.source == "票据/报销单_示例.txt")
    assert item.status == "missing"
    result = execute_plan(plan, workspace, config, apply=True)
    assert result.status == "completed_with_errors"
    assert result.failed == 1
    assert result.moved == 6


def test_no_planned_moves_returns_no_transaction(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    plan.items = [copy.deepcopy(plan.items[0])]
    plan.items[0].source = "不存在.txt"
    plan.items[0].destination = "organized/压缩包/不存在.txt"
    result = execute_plan(plan, workspace, config, apply=True)
    assert result.transaction is None
    assert result.status == "no-op"
    assert result.failed == 1
    assert list_transactions(workspace) == []


def test_directory_replacing_source_blocks_execution(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    source = workspace / "票据" / "报销单_示例.txt"
    source.unlink()
    source.mkdir()
    with pytest.raises(ValidationError, match="目录"):
        execute_plan(plan, workspace, config, apply=False)
