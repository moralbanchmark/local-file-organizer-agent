from __future__ import annotations

from pathlib import Path

import pytest

from src.config import OrganizerConfig
from src.core.errors import UndoError, ValidationError
from src.core.executor import execute_plan
from src.core.models import MoveRecord, Transaction, new_id, now_iso
from src.core.transaction import (
    list_transactions,
    load_transaction,
    save_transaction,
    transaction_from_dict,
    transaction_path,
)
from src.core.undo import prepare_undo, undo_transaction
from tests.conftest import build_plan


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and ".organizer" not in path.parts
    }


def test_apply_then_undo_restores_tree(workspace: Path, config: OrganizerConfig):
    before = _snapshot(workspace)
    plan = build_plan(workspace, config)
    execute_plan(plan, workspace, config, apply=True)
    assert not (workspace / "organized" / "项目资料").exists() is False

    preview = undo_transaction(workspace, config, apply=False)
    assert preview.dry_run is True
    assert preview.failed == 0
    assert sum(item.status == "restore" for item in preview.preview) == 7
    assert _snapshot(workspace) != before

    result = undo_transaction(workspace, config, apply=True)
    assert result.restored == 7
    assert result.failed == 0
    assert result.transaction is not None
    assert result.transaction.status == "undone"
    assert _snapshot(workspace) == before
    assert not (workspace / "organized" / "项目资料").exists()
    assert not (workspace / "organized" / "票据").exists()
    with pytest.raises(UndoError, match="没有可撤销"):
        undo_transaction(workspace, config, apply=True)


def test_undo_conflict_waits_and_can_retry(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    execute_plan(plan, workspace, config, apply=True)
    conflict_path = workspace / "项目资料" / "需求说明_v2.md"
    conflict_path.write_text("new file uses original name", encoding="utf-8")

    preview = prepare_undo(workspace, config)
    item = next(item for item in preview[1] if item.source == "项目资料/需求说明_v2.md")
    assert item.status == "conflict"

    first = undo_transaction(workspace, config, apply=True)
    assert first.failed == 1
    assert first.status == "partially_undone"
    assert conflict_path.read_text(encoding="utf-8") == "new file uses original name"
    assert (workspace / "organized" / "项目资料" / "需求说明_v2.md").is_file()

    conflict_path.unlink()
    second = undo_transaction(workspace, config, apply=True)
    assert second.failed == 0
    assert second.transaction is not None
    assert second.transaction.status == "undone"
    assert conflict_path.read_text(encoding="utf-8") == "# 需求说明\n"


def test_undo_specific_transaction_and_invalid_id(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    result = execute_plan(plan, workspace, config, apply=True)
    tx_id = result.transaction.transaction_id
    preview = undo_transaction(workspace, config, tx_id, apply=False)
    assert preview.transaction is not None
    assert preview.transaction.transaction_id == tx_id
    with pytest.raises(UndoError):
        prepare_undo(workspace, config, "../bad")


def test_undo_with_no_transactions(workspace: Path, config: OrganizerConfig):
    with pytest.raises(UndoError, match="没有可撤销"):
        prepare_undo(workspace, config)


def test_undo_rejects_wrong_workspace_transaction(workspace: Path, config: OrganizerConfig):
    tx = Transaction(
        transaction_id=new_id("txn"),
        plan_id="plan-x",
        workspace=str(workspace.parent),
        created_at=now_iso(),
        status="completed",
        moves=[
            MoveRecord("项目资料/需求说明_v2.md", "organized/项目资料/需求说明_v2.md", "done")
        ],
    )
    save_transaction(workspace, tx)
    with pytest.raises(UndoError, match="工作区不一致"):
        prepare_undo(workspace, config)


def test_undo_marks_already_restored_and_invalid_paths(workspace: Path, config: OrganizerConfig):
    tx = Transaction(
        transaction_id=new_id("txn"),
        plan_id="plan-x",
        workspace=str(workspace.resolve()),
        created_at=now_iso(),
        status="in_progress",
        moves=[
            MoveRecord(
                "项目资料/需求说明_v2.md",
                "organized/项目资料/需求说明_v2.md",
                "pending",
            )
        ],
    )
    save_transaction(workspace, tx)
    preview = prepare_undo(workspace, config)
    assert preview[1][0].status == "already_undone"
    result = undo_transaction(workspace, config, apply=True)
    assert result.restored == 0
    assert result.failed == 0
    assert result.transaction.status == "undone"

    evil = Transaction(
        transaction_id=new_id("txn"),
        plan_id="plan-evil",
        workspace=str(workspace.resolve()),
        created_at="2099-01-01T00:00:00+08:00",
        status="completed",
        moves=[MoveRecord("../outside.txt", "organized/项目资料/outside.txt", "done")],
    )
    save_transaction(workspace, evil)
    preview = prepare_undo(workspace, config)
    assert preview[1][0].status == "invalid"
    result = undo_transaction(workspace, config, apply=True)
    assert result.failed == 1
    assert result.transaction.status == "partially_undone"
    assert not (workspace.parent / "outside.txt").exists()


def test_transaction_roundtrip_and_corrupt_history(workspace: Path, config: OrganizerConfig):
    tx = Transaction(
        transaction_id="txn-test-1",
        plan_id="plan-1",
        workspace=str(workspace.resolve()),
        created_at=now_iso(),
        status="completed",
        moves=[MoveRecord("a.txt", "organized/x/a.txt", "done")],
        finished_at=now_iso(),
    )
    path = save_transaction(workspace, tx)
    loaded = load_transaction(path)
    assert loaded.transaction_id == tx.transaction_id
    assert loaded.moves[0].destination == "organized/x/a.txt"

    corrupt = transaction_path(workspace, "txn-corrupt")
    corrupt.write_text("not json", encoding="utf-8")
    assert [item.transaction_id for item in list_transactions(workspace)] == ["txn-test-1"]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({}, "格式非法"),
        ({"schema_version": 1, "status": "weird"}, "状态"),
        (
            {
                "schema_version": 1,
                "transaction_id": "t",
                "plan_id": "p",
                "workspace": "w",
                "created_at": "now",
                "status": "completed",
                "moves": [{"source": "s", "destination": "d", "status": "weird"}],
            },
            "移动状态",
        ),
        (
            {
                "schema_version": 1,
                "transaction_id": "t",
                "plan_id": "p",
                "workspace": "w",
                "created_at": "now",
                "status": "completed",
                "moves": [],
                "finished_at": 3,
            },
            "finished_at",
        ),
    ],
)
def test_invalid_transaction_payloads(data, message: str):
    with pytest.raises(ValidationError, match=message):
        transaction_from_dict(data)


def test_bad_transaction_id_rejected(workspace: Path):
    with pytest.raises(ValidationError, match="ID"):
        transaction_path(workspace, "../escape")
