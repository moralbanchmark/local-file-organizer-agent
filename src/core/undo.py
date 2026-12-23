"""撤销回滚：反向移动并在每一步持久化，支持中断后重试。"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from src.config import OrganizerConfig
from src.core.errors import UndoError, ValidationError
from src.core.executor import _move_file
from src.core.models import MoveRecord, PreviewItem, Transaction, UndoResult, now_iso
from src.core.plan_validator import source_is_protected
from src.core.transaction import (
    has_undoable_moves,
    list_transactions,
    load_transaction_by_id,
    save_transaction,
)
from src.utils.logging_utils import get_logger
from src.utils.paths import (
    remove_empty_dirs,
    safe_join,
    validate_relative_path,
)
from src.utils.redaction import redact

logger = get_logger("undo")
_UNDOABLE_STATUSES = {"done", "pending", "undo_failed"}


def _validate_record_paths(
    record: MoveRecord,
    root: Path,
    config: OrganizerConfig,
) -> tuple[Path, Path]:
    source_rel = validate_relative_path(record.source, "transaction.source")
    dest_rel = validate_relative_path(record.destination, "transaction.destination")
    if source_is_protected(record.source, config):
        raise ValidationError("事务源路径指向受保护文件或目录")
    if len(dest_rel.parts) != 3 or dest_rel.parts[0] != config.target_root:
        raise ValidationError("事务目标路径不在允许的整理目录内")
    if dest_rel.parts[2] != source_rel.name:
        raise ValidationError("事务目标文件名与源文件名不一致")
    source = safe_join(root, record.source, "transaction.source")
    destination = safe_join(root, record.destination, "transaction.destination")
    return source, destination


def _build_undo_preview(
    transaction: Transaction,
    root: Path,
    config: OrganizerConfig,
) -> list[tuple[MoveRecord, PreviewItem]]:
    pairs: list[tuple[MoveRecord, PreviewItem]] = []
    for record in reversed(transaction.moves):
        if record.status not in _UNDOABLE_STATUSES:
            continue
        preview = PreviewItem(
            source=record.source,
            destination=record.destination,
            action="undo",
            status="unknown",
        )
        try:
            source, destination = _validate_record_paths(record, root, config)
        except ValidationError as exc:
            preview.status = "invalid"
            preview.message = redact(str(exc))[:240]
            pairs.append((record, preview))
            continue

        source_exists = source.exists()
        destination_exists = destination.exists()
        if source_exists and not destination_exists:
            preview.status = "already_undone"
            preview.message = "源文件已在原位，无需移动"
        elif not source_exists and destination_exists:
            if destination.is_symlink() or not destination.is_file():
                preview.status = "invalid"
                preview.message = "待撤销目标是符号链接或非普通文件"
            else:
                preview.status = "restore"
                preview.message = "将移回原路径"
        elif source_exists and destination_exists:
            preview.status = "conflict"
            preview.message = "原路径与目标路径同时存在，拒绝覆盖"
        else:
            preview.status = "missing"
            preview.message = "原路径与目标路径均不存在"
        pairs.append((record, preview))
    return pairs


def prepare_undo(
    workspace: Path | str,
    config: OrganizerConfig,
    transaction_id: str | None = None,
) -> tuple[Transaction, list[PreviewItem]]:
    """选择最近一个可撤销事务并生成预览，不修改文件。"""

    root = Path(workspace).resolve()
    if transaction_id:
        try:
            transaction = load_transaction_by_id(root, transaction_id)
        except ValidationError as exc:
            raise UndoError(str(exc)) from exc
        if not has_undoable_moves(transaction):
            raise UndoError("指定事务没有可撤销的移动记录")
    else:
        candidates = [tx for tx in list_transactions(root) if has_undoable_moves(tx)]
        if not candidates:
            raise UndoError("没有可撤销的执行记录")
        transaction = candidates[0]
    if Path(transaction.workspace).resolve() != root:
        raise UndoError("事务所属工作区与当前工作区不一致")
    pairs = _build_undo_preview(transaction, root, config)
    if not pairs:
        raise UndoError("该事务没有可撤销的移动记录")
    return transaction, [preview for _, preview in pairs]


def undo_transaction(
    workspace: Path | str,
    config: OrganizerConfig,
    transaction_id: str | None = None,
    apply: bool = False,
) -> UndoResult:
    """撤销事务；apply=False 仅预览，apply=True 逐步回滚并保存日志。"""

    root = Path(workspace).resolve()
    transaction, _ = prepare_undo(root, config, transaction_id)
    pairs = _build_undo_preview(transaction, root, config)

    if not apply:
        return UndoResult(
            dry_run=True,
            preview=[preview for _, preview in pairs],
            transaction=transaction,
            failed=sum(
                preview.status in {"invalid", "conflict", "missing"}
                for _, preview in pairs
            ),
        )

    restored = 0
    failed = 0
    for record, preview in pairs:
        if preview.status in {"invalid", "conflict", "missing"}:
            record.status = "undo_failed"
            record.message = preview.message
            failed += 1
            try:
                save_transaction(root, transaction)
            except OSError as exc:
                raise UndoError(f"无法保存撤销日志: {redact(str(exc))}") from exc
            continue
        if preview.status == "already_undone":
            record.status = "undone"
            record.message = ""
            try:
                save_transaction(root, transaction)
            except OSError as exc:
                raise UndoError(f"无法保存撤销日志: {redact(str(exc))}") from exc
            continue

        try:
            source, destination = _validate_record_paths(record, root, config)
            if source.exists():
                raise FileExistsError("原路径已被占用")
            if destination.is_symlink() or not destination.is_file():
                raise ValidationError("待撤销目标已变为符号链接或非普通文件")
            source.parent.mkdir(parents=True, exist_ok=True)
            source = safe_join(root, record.source, "transaction.source")
            _move_file(destination, source)
        except (OSError, ValidationError) as exc:
            record.status = "undo_failed"
            record.message = redact(str(exc))[:240]
            preview.status = "undo_failed"
            preview.message = record.message
            failed += 1
            logger.error("撤销失败 %s: %s", record.source, record.message)
        else:
            record.status = "undone"
            record.message = ""
            preview.status = "restored"
            preview.message = "已恢复"
            restored += 1
            logger.info("已撤销移动 %s", record.destination)
            remove_empty_dirs(destination.parent, root)

        try:
            save_transaction(root, transaction)
        except OSError as exc:
            raise UndoError(f"无法保存撤销日志: {redact(str(exc))}") from exc

    transaction.status = "undone" if failed == 0 else "partially_undone"
    transaction.finished_at = now_iso()
    try:
        save_transaction(root, transaction)
    except OSError as exc:
        raise UndoError(f"无法保存最终撤销状态: {redact(str(exc))}") from exc

    return UndoResult(
        dry_run=False,
        preview=[preview for _, preview in pairs],
        transaction=transaction,
        restored=restored,
        failed=failed,
    )
