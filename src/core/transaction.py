"""审计事务的持久化：每次执行都可追溯、可撤销。"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from src.core.errors import ValidationError
from src.core.models import MoveRecord, Transaction
from src.utils.logging_utils import get_logger
from src.utils.redaction import redact

logger = get_logger("transaction")
STATE_DIR_NAME = ".organizer"
_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_VALID_TX_STATUS = {
    "in_progress",
    "completed",
    "completed_with_errors",
    "undone",
    "partially_undone",
}
_VALID_MOVE_STATUS = {"pending", "done", "failed", "undone", "undo_failed"}


def state_dir(workspace: Path | str) -> Path:
    return Path(workspace).resolve() / STATE_DIR_NAME


def plans_dir(workspace: Path | str) -> Path:
    return state_dir(workspace) / "plans"


def transactions_dir(workspace: Path | str) -> Path:
    return state_dir(workspace) / "transactions"


def logs_dir(workspace: Path | str) -> Path:
    return state_dir(workspace) / "logs"


def transaction_path(workspace: Path | str, transaction_id: str) -> Path:
    if not _ID_RE.match(transaction_id):
        raise ValidationError("事务 ID 格式非法")
    return transactions_dir(workspace) / f"{transaction_id}.json"


def _require_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"事务字段 {key} 必须是非空字符串")
    return value


def transaction_from_dict(data: Any) -> Transaction:
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValidationError("事务文件格式非法")
    status = _require_str(data, "status")
    if status not in _VALID_TX_STATUS:
        raise ValidationError(f"未知的事务状态: {status}")
    raw_moves = data.get("moves")
    if not isinstance(raw_moves, list):
        raise ValidationError("事务字段 moves 必须是数组")
    moves: list[MoveRecord] = []
    for index, raw in enumerate(raw_moves):
        if not isinstance(raw, dict):
            raise ValidationError(f"moves[{index}] 必须是对象")
        move_status = _require_str(raw, "status")
        if move_status not in _VALID_MOVE_STATUS:
            raise ValidationError(f"未知的移动状态: {move_status}")
        message = raw.get("message", "")
        if not isinstance(message, str):
            raise ValidationError("moves.message 必须是字符串")
        moves.append(
            MoveRecord(
                source=_require_str(raw, "source"),
                destination=_require_str(raw, "destination"),
                status=move_status,
                message=message,
            )
        )
    finished_at = data.get("finished_at")
    if finished_at is not None and not isinstance(finished_at, str):
        raise ValidationError("事务字段 finished_at 必须是字符串或 null")
    return Transaction(
        transaction_id=_require_str(data, "transaction_id"),
        plan_id=_require_str(data, "plan_id"),
        workspace=_require_str(data, "workspace"),
        created_at=_require_str(data, "created_at"),
        status=status,
        moves=moves,
        finished_at=finished_at,
        schema_version=1,
    )


def save_transaction(workspace: Path | str, transaction: Transaction) -> Path:
    path = transaction_path(workspace, transaction.transaction_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(
        json.dumps(transaction.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temp, path)
    return path


def load_transaction(path: Path | str) -> Transaction:
    source = Path(path)
    if not source.is_file():
        raise ValidationError(f"事务文件不存在: {source}")
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"事务文件不是合法 JSON: {source.name}") from exc
    return transaction_from_dict(data)


def list_transactions(workspace: Path | str) -> list[Transaction]:
    """按创建时间倒序返回全部合法事务，损坏文件记录警告后跳过。"""

    directory = transactions_dir(workspace)
    if not directory.is_dir():
        return []
    transactions: list[Transaction] = []
    for file_path in sorted(directory.glob("*.json")):
        try:
            transactions.append(load_transaction(file_path))
        except ValidationError as exc:
            logger.warning("跳过错损事务文件 %s: %s", file_path.name, redact(str(exc)))
    transactions.sort(key=lambda tx: (tx.created_at, tx.transaction_id), reverse=True)
    return transactions


def load_transaction_by_id(workspace: Path | str, transaction_id: str) -> Transaction:
    return load_transaction(transaction_path(workspace, transaction_id))


def has_undoable_moves(transaction: Transaction) -> bool:
    return any(move.status in {"done", "pending", "undo_failed"} for move in transaction.moves)
