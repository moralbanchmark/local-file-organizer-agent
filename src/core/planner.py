"""规划器：模型 Function Calling 与本地规则混合，输出可审查计划。"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

from src.config import OrganizerConfig
from src.core.errors import LLMError, PlanningError, ValidationError
from src.core.models import FileInfo, Plan, PlanItem, ScanResult, new_id, now_iso
from src.core.plan_validator import validate_plan
from src.core.rules import RuleClassifier
from src.llm.base import LLMAssignment, LLMProvider
from src.utils.paths import sanitize_category
from src.utils.redaction import redact


def _clean_text(value: str | None, fallback: str, limit: int = 160) -> str:
    cleaned = " ".join((value or "").split())
    return (cleaned or fallback)[:limit]


class AgentPlanner:
    """Agent 的规划阶段：生成计划但不修改文件系统。"""

    def __init__(
        self,
        workspace: Any,
        config: OrganizerConfig,
        client: LLMProvider | None = None,
        include_snippets: bool = False,
        allow_fallback: bool = True,
    ):
        self.workspace = Path(workspace).resolve()
        self.config = config
        self.client = client
        self.include_snippets = include_snippets
        self.allow_fallback = allow_fallback
        self.classifier = RuleClassifier(config)

    def create_plan(
        self,
        instruction: str,
        scan_result: ScanResult,
        use_llm: bool,
    ) -> Plan:
        instruction = (instruction or "").strip()
        if not instruction:
            raise ValidationError("整理指令不能为空")
        if len(instruction) > 2000:
            raise ValidationError("整理指令不能超过 2000 个字符")

        hints = self.classifier.hints(scan_result.files)
        warnings: list[str] = []
        assignments: dict[str, LLMAssignment] = {}
        provider_name = "rules"
        model = "local-rules-v1"

        if use_llm:
            if self.client is None:
                raise PlanningError("在线规划需要可用的模型客户端")
            try:
                draft = self.client.propose_plan(
                    instruction, scan_result.files, self.config, hints
                )
            except LLMError as exc:
                if not self.allow_fallback:
                    raise PlanningError(f"模型规划失败: {redact(str(exc))}") from exc
                warnings.append(
                    "模型调用失败，已改用本地规则兜底：" + redact(str(exc))[:240]
                )
                provider_name = "rules-fallback"
            else:
                provider_name = getattr(self.client, "provider_name", "llm")
                model = getattr(self.client, "model", "unknown")
                invalid_sources = 0
                duplicate_sources = 0
                for assignment in draft.items:
                    if assignment.source not in hints:
                        invalid_sources += 1
                        continue
                    if assignment.source in assignments:
                        duplicate_sources += 1
                        continue
                    assignments[assignment.source] = assignment
                if invalid_sources:
                    warnings.append(f"模型返回了 {invalid_sources} 条清单外文件，已忽略")
                if duplicate_sources:
                    warnings.append(f"模型对 {duplicate_sources} 个文件重复分类，仅采用首条")
                warnings.extend(f"模型备注：{note}" for note in draft.notes[:5])

        items = [
            self._merge_item(file_info, assignments.get(file_info.relative_path), hints[file_info.relative_path])
            for file_info in scan_result.files
        ]
        plan = Plan(
            plan_id=new_id("plan"),
            workspace=str(self.workspace),
            target_root=self.config.target_root,
            instruction=instruction,
            created_at=now_iso(),
            provider=provider_name,
            model=model,
            items=items,
            warnings=warnings,
        )
        return validate_plan(plan, self.workspace, self.config)

    def _skip_item(
        self,
        file_info: FileInfo,
        category: str,
        confidence: float,
        reason: str,
    ) -> PlanItem:
        return PlanItem(
            source=file_info.relative_path,
            action="skip",
            category=category,
            destination=None,
            confidence=round(max(0.0, min(1.0, confidence)), 2),
            reason=_clean_text(reason, "保持原位"),
        )

    def _move_item(
        self,
        file_info: FileInfo,
        category: str,
        confidence: float,
        reason: str,
    ) -> PlanItem:
        filename = PurePosixPath(file_info.relative_path).name
        return PlanItem(
            source=file_info.relative_path,
            action="move",
            category=category,
            destination=f"{self.config.target_root}/{category}/{filename}",
            confidence=round(max(0.0, min(1.0, confidence)), 2),
            reason=_clean_text(reason, "按分类整理"),
        )

    def _is_unique_extension_category(
        self, file_info: FileInfo, category: str
    ) -> bool:
        """返回该扩展名是否只对应一个配置分类，用于约束明显误分类。"""

        if not file_info.suffix:
            return False
        owners = [
            rule.name
            for rule in self.config.categories.values()
            if rule.name != self.config.fallback_category
            and file_info.suffix.lower() in rule.extensions
        ]
        return len(owners) == 1 and owners[0] == category

    def _merge_item(
        self,
        file_info: FileInfo,
        assignment: LLMAssignment | None,
        hint: dict[str, Any],
    ) -> PlanItem:
        hint_category = str(hint.get("category", self.config.fallback_category))
        hint_confidence = float(hint.get("confidence", 0.0))
        hint_reason = str(hint.get("reason", "本地规则"))
        rule_guard = (
            hint_confidence >= 0.9
            and hint_category != self.config.fallback_category
            and self._is_unique_extension_category(file_info, hint_category)
        )

        if assignment is not None:
            try:
                category = sanitize_category(assignment.category)
            except ValidationError:
                category = ""
            if assignment.action == "skip":
                category = category or self.config.fallback_category
                confidence = max(0.0, min(1.0, assignment.confidence))
                return self._skip_item(
                    file_info,
                    category,
                    confidence,
                    assignment.reason or "模型建议暂不整理，保持原位",
                )
            if category and assignment.confidence >= self.config.llm_min_confidence:
                if rule_guard and category != hint_category:
                    return self._move_item(
                        file_info,
                        hint_category,
                        hint_confidence,
                        f"高置信度规则约束修正模型分类：{hint_reason}",
                    )
                if category == hint_category and hint_confidence >= 0.9:
                    return self._move_item(
                        file_info,
                        hint_category,
                        hint_confidence,
                        f"模型与规则一致：{hint_reason}",
                    )
                confidence = max(0.0, min(1.0, assignment.confidence))
                if category == self.config.fallback_category:
                    confidence = min(confidence, 0.4)
                return self._move_item(
                    file_info,
                    category,
                    confidence,
                    assignment.reason or "由模型分类",
                )

        if hint_confidence >= self.config.rule_min_confidence and hint_category != self.config.fallback_category:
            prefix = "模型置信度不足，" if assignment is not None else ""
            return self._move_item(
                file_info,
                hint_category,
                hint_confidence,
                f"{prefix}本地规则兜底：{hint_reason}",
            )

        return self._skip_item(
            file_info,
            self.config.fallback_category,
            hint_confidence,
            "缺少高置信度分类，按保守策略保持原位",
        )
