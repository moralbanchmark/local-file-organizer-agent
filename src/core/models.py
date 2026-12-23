"""数据结构定义与序列化辅助。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from secrets import token_hex
from typing import Any


def now_iso() -> str:
    """返回带本地时区的 ISO 时间。"""

    return datetime.now().astimezone().isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    """生成可读且低碰撞的短 ID。"""

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{prefix}-{stamp}-{token_hex(3)}"


@dataclass
class FileInfo:
    """待分类文件的元数据。"""

    relative_path: str
    size: int
    suffix: str
    modified_at: str
    snippet: str | None = None

    def to_dict(self, include_snippet: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {
            "relative_path": self.relative_path,
            "size": self.size,
            "suffix": self.suffix,
            "modified_at": self.modified_at,
        }
        if include_snippet and self.snippet:
            data["snippet"] = self.snippet
        return data


@dataclass
class ScanResult:
    """工作区扫描结果。"""

    files: list[FileInfo] = field(default_factory=list)
    skipped_count: int = 0
    warnings: list[str] = field(default_factory=list)


@dataclass
class PlanItem:
    """单个文件的整理动作。"""

    source: str
    action: str
    category: str
    destination: str | None
    confidence: float
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Plan:
    """可序列化、可审查的整理计划。"""

    plan_id: str
    workspace: str
    target_root: str
    instruction: str
    created_at: str
    provider: str
    model: str
    items: list[PlanItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["items"] = [item.to_dict() for item in self.items]
        return data

    @property
    def move_count(self) -> int:
        return sum(1 for item in self.items if item.action == "move")

    @property
    def skip_count(self) -> int:
        return sum(1 for item in self.items if item.action == "skip")


@dataclass
class MoveRecord:
    """事务中的单条移动记录。"""

    source: str
    destination: str
    status: str = "pending"
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Transaction:
    """一次实际执行的审计事务。"""

    transaction_id: str
    plan_id: str
    workspace: str
    created_at: str
    status: str
    moves: list[MoveRecord] = field(default_factory=list)
    finished_at: str | None = None
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["moves"] = [move.to_dict() for move in self.moves]
        return data


@dataclass
class PreviewItem:
    """执行前预览条目。"""

    source: str
    destination: str | None
    action: str
    status: str
    message: str = ""


@dataclass
class ExecutionResult:
    """一次 dry-run / apply 的结果。"""

    dry_run: bool
    preview: list[PreviewItem] = field(default_factory=list)
    transaction: Transaction | None = None
    moved: int = 0
    skipped: int = 0
    failed: int = 0

    @property
    def status(self) -> str:
        if self.dry_run:
            return "dry-run"
        if self.transaction is None:
            return "no-op"
        return self.transaction.status


@dataclass
class UndoResult:
    """一次撤销预览或执行的结果。"""

    dry_run: bool
    preview: list[PreviewItem] = field(default_factory=list)
    transaction: Transaction | None = None
    restored: int = 0
    failed: int = 0

    @property
    def status(self) -> str:
        if self.dry_run:
            return "dry-run"
        if self.transaction is None:
            return "no-op"
        return self.transaction.status
