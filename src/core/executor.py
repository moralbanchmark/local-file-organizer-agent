"""计划执行器：默认预览，实际执行时采用不覆盖移动并写入事务日志。"""

from __future__ import annotations

import errno
import os
import shutil
from pathlib import Path
from typing import Any

from src.config import OrganizerConfig
from src.core.errors import ExecutionError, ValidationError
from src.core.models import (
    ExecutionResult,
    MoveRecord,
    Plan,
    PreviewItem,
    Transaction,
    new_id,
    now_iso,
)
from src.core.plan_validator import validate_plan
from src.core.transaction import save_transaction
from src.utils.logging_utils import get_logger
from src.utils.paths import safe_join, unique_destination
from src.utils.redaction import redact

logger = get_logger("executor")


def _rel(workspace: Path, path: Path) -> str:
    return path.relative_to(workspace).as_posix()


def _move_file(source: Path, destination: Path) -> None:
    """同卷原子改名；跨卷时退回 shutil.move，并保持不覆盖语义。"""

    if destination.exists():
        raise FileExistsError(f"目标已存在: {destination.name}")
    try:
        os.rename(source, destination)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        if destination.exists():
            raise FileExistsError(f"目标已存在: {destination.name}") from exc
        shutil.move(str(source), str(destination))


def build_preview(
    plan: Plan,
    workspace: Path | str,
    config: OrganizerConfig,
) -> list[PreviewItem]:
    """计算真实目标路径与冲突处理结果，不创建目录、不移动文件。"""

    root = Path(workspace).resolve()
    validate_plan(plan, root, config)
    previews: list[PreviewItem] = []
    reserved: set[Path] = set()

    for item in plan.items:
        if item.action == "skip":
            previews.append(
                PreviewItem(
                    source=item.source,
                    destination=None,
                    action="skip",
                    status="skip",
                    message=item.reason,
                )
            )
            continue

        source = safe_join(root, item.source, "source")
        destination = safe_join(root, item.destination or "", "destination")
        if not source.exists():
            if destination.exists():
                previews.append(
                    PreviewItem(
                        source=item.source,
                        destination=_rel(root, destination),
                        action="move",
                        status="already_done",
                        message="源文件已不在原位且目标存在，视为已执行",
                    )
                )
            else:
                previews.append(
                    PreviewItem(
                        source=item.source,
                        destination=_rel(root, destination),
                        action="move",
                        status="missing",
                        message="源文件与目标文件均不存在",
                    )
                )
            continue

        if source.is_symlink() or not source.is_file():
            previews.append(
                PreviewItem(
                    source=item.source,
                    destination=_rel(root, destination),
                    action="move",
                    status="invalid",
                    message="源路径已变为符号链接或非普通文件",
                )
            )
            continue

        resolved = unique_destination(destination, reserved=reserved)
        message = "目标重名，将自动追加序号" if resolved != destination else "等待确认"
        previews.append(
            PreviewItem(
                source=item.source,
                destination=_rel(root, resolved),
                action="move",
                status="move",
                message=message,
            )
        )
        reserved.add(resolved)

    return previews


def execute_plan(
    plan: Plan,
    workspace: Path | str,
    config: OrganizerConfig,
    apply: bool = False,
) -> ExecutionResult:
    """执行计划。apply=False 时只返回预览；apply=True 时移动文件并记录事务。"""

    root = Path(workspace).resolve()
    preview = build_preview(plan, root, config)
    preflight_failed = sum(item.status in {"missing", "invalid"} for item in preview)
    preflight_skipped = sum(item.status in {"skip", "already_done"} for item in preview)

    if not apply:
        return ExecutionResult(
            dry_run=True,
            preview=preview,
            skipped=preflight_skipped,
            failed=preflight_failed,
        )

    planned = [item for item in preview if item.status == "move"]
    if not planned:
        return ExecutionResult(
            dry_run=False,
            preview=preview,
            skipped=preflight_skipped,
            failed=preflight_failed,
        )

    transaction = Transaction(
        transaction_id=new_id("txn"),
        plan_id=plan.plan_id,
        workspace=str(root),
        created_at=now_iso(),
        status="in_progress",
    )
    for item in preview:
        if item.status == "move":
            transaction.moves.append(
                MoveRecord(
                    source=item.source,
                    destination=item.destination or "",
                    status="pending",
                )
            )
        elif item.status in {"missing", "invalid"}:
            transaction.moves.append(
                MoveRecord(
                    source=item.source,
                    destination=item.destination or "",
                    status="failed",
                    message=item.message,
                )
            )
    try:
        save_transaction(root, transaction)
    except OSError as exc:
        raise ExecutionError(f"无法写入事务日志: {redact(str(exc))}") from exc

    records = {record.source: record for record in transaction.moves}
    moved = 0
    failed = preflight_failed
    skipped = preflight_skipped

    for item in preview:
        if item.status != "move":
            continue
        record = records[item.source]
        try:
            source = safe_join(root, record.source, "source")
            destination = safe_join(
                root, item.destination or record.destination, "destination"
            )
            if not source.exists():
                raise FileNotFoundError("源文件在移动前消失")
            if source.is_symlink() or not source.is_file():
                raise ValidationError("源路径已变为符号链接或非普通文件")
            if destination.exists():
                destination = unique_destination(destination)
                item.destination = _rel(root, destination)
                item.message = "执行时发现重名，已自动追加序号"
                record.destination = _rel(root, destination)
            destination.parent.mkdir(parents=True, exist_ok=True)
            # 创建目录后再次校验，防止运行期间出现指向工作区外的符号链接。
            destination = safe_join(root, record.destination, "destination")
            _move_file(source, destination)
        except (OSError, ValidationError) as exc:
            record.status = "failed"
            record.message = redact(str(exc))[:240]
            item.status = "failed"
            item.message = record.message
            failed += 1
            logger.error("移动失败 %s: %s", item.source, record.message)
        else:
            record.status = "done"
            record.message = ""
            item.status = "moved"
            item.message = "已移动"
            moved += 1
            logger.info("已移动 %s -> %s", record.source, record.destination)
        try:
            save_transaction(root, transaction)
        except OSError as exc:
            raise ExecutionError(
                f"事务日志更新失败，请先保留现场并检查 {redact(str(exc))}"
            ) from exc

    transaction.status = "completed" if failed == 0 else "completed_with_errors"
    transaction.finished_at = now_iso()
    try:
        save_transaction(root, transaction)
    except OSError as exc:
        raise ExecutionError(f"无法写入最终事务状态: {redact(str(exc))}") from exc

    return ExecutionResult(
        dry_run=False,
        preview=preview,
        transaction=transaction,
        moved=moved,
        skipped=skipped,
        failed=failed,
    )
