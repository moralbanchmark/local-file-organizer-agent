"""模型适配器的公共数据结构与协议。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from src.config import OrganizerConfig
from src.core.models import FileInfo


@dataclass(frozen=True)
class LLMAssignment:
    """模型通过 Function Calling 提交的单条分类。"""

    source: str
    action: str
    category: str
    confidence: float
    reason: str


@dataclass
class LLMPlanDraft:
    """模型计划草稿；仍需本地合并、校验与预览。"""

    items: list[LLMAssignment] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


class LLMProvider(Protocol):
    provider_name: str
    model: str

    def propose_plan(
        self,
        instruction: str,
        files: list[FileInfo],
        config: OrganizerConfig,
        rule_hints: dict[str, dict[str, object]],
    ) -> LLMPlanDraft:
        """请求模型生成计划草稿。"""

        ...
