"""Function Calling 工具 schema 与参数解析。"""

from __future__ import annotations

import json
from typing import Any

from src.core.errors import LLMError
from src.llm.base import LLMAssignment, LLMPlanDraft

SUBMIT_PLAN_TOOL_NAME = "submit_organization_plan"

SUBMIT_PLAN_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": SUBMIT_PLAN_TOOL_NAME,
        "description": (
            "提交结构化的本地文件整理计划。只生成计划，不执行文件移动；"
            "source 必须逐字来自输入清单，category 必须是安全的单层目录名。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "description": "对清单中每个文件的分类或跳过决定",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source": {
                                "type": "string",
                                "description": "清单中的 relative_path",
                            },
                            "action": {
                                "type": "string",
                                "enum": ["move", "skip"],
                            },
                            "category": {
                                "type": "string",
                                "description": "单层分类名；skip 时可填待确认",
                            },
                            "confidence": {
                                "type": "number",
                                "minimum": 0,
                                "maximum": 1,
                            },
                            "reason": {
                                "type": "string",
                                "description": "不超过 80 字的中文理由",
                            },
                        },
                        "required": [
                            "source",
                            "action",
                            "category",
                            "confidence",
                            "reason",
                        ],
                    },
                },
                "notes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "可选的整体说明",
                },
            },
            "required": ["items"],
        },
    },
}

LLM_TOOLS: list[dict[str, Any]] = [SUBMIT_PLAN_SCHEMA]


def parse_plan_tool_arguments(arguments: str | dict[str, Any]) -> LLMPlanDraft:
    """解析模型 tool_call 参数；对单条坏数据做隔离，整体失败才抛错。"""

    if isinstance(arguments, str):
        try:
            raw = json.loads(arguments)
        except json.JSONDecodeError as exc:
            raise LLMError("模型返回的计划参数不是合法 JSON") from exc
    elif isinstance(arguments, dict):
        raw = arguments
    else:
        raise LLMError("模型返回的计划参数类型非法")

    if not isinstance(raw, dict):
        raise LLMError("模型返回的计划参数顶层必须是对象")
    raw_items = raw.get("items")
    if not isinstance(raw_items, list):
        raise LLMError("模型返回的参数缺少 items 数组")

    notes_raw = raw.get("notes", [])
    notes = [str(note).strip()[:200] for note in notes_raw] if isinstance(notes_raw, list) else []
    assignments: list[LLMAssignment] = []
    invalid_count = 0

    for raw_item in raw_items:
        if not isinstance(raw_item, dict):
            invalid_count += 1
            continue
        source = raw_item.get("source")
        action = raw_item.get("action")
        category = raw_item.get("category", "")
        reason = raw_item.get("reason", "")
        confidence = raw_item.get("confidence")
        if (
            not isinstance(source, str)
            or not source.strip()
            or action not in {"move", "skip"}
            or not isinstance(category, str)
            or not isinstance(reason, str)
            or isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
        ):
            invalid_count += 1
            continue
        if action == "move" and not category.strip():
            invalid_count += 1
            continue
        assignments.append(
            LLMAssignment(
                source=source.strip(),
                action=action,
                category=category.strip(),
                confidence=max(0.0, min(1.0, float(confidence))),
                reason=reason.strip()[:200],
            )
        )

    if invalid_count:
        notes.append(f"已忽略 {invalid_count} 条格式不合法的模型计划项")
    return LLMPlanDraft(items=assignments, notes=notes)
