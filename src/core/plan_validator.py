"""整理计划的序列化、结构校验与安全校验。"""

from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
from typing import Any

from src.config import OrganizerConfig
from src.core.errors import ValidationError
from src.core.models import Plan, PlanItem
from src.utils.paths import (
    is_reserved_windows_name,
    safe_join,
    sanitize_category,
    validate_relative_path,
)


def _require_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"计划字段 {key} 必须是非空字符串")
    return value


def plan_from_dict(data: Any) -> Plan:
    """从 JSON 对象恢复 Plan，并校验字段类型。"""

    if not isinstance(data, dict):
        raise ValidationError("计划文件顶层必须是对象")
    if data.get("schema_version") != 1:
        raise ValidationError("不支持的计划 schema_version")
    raw_items = data.get("items")
    if not isinstance(raw_items, list):
        raise ValidationError("计划字段 items 必须是数组")
    items: list[PlanItem] = []
    for index, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise ValidationError(f"items[{index}] 必须是对象")
        action = _require_str(raw, "action")
        confidence = raw.get("confidence")
        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not 0 <= float(confidence) <= 1
        ):
            raise ValidationError(f"items[{index}].confidence 必须在 0 到 1 之间")
        destination = raw.get("destination")
        if destination is not None and not isinstance(destination, str):
            raise ValidationError(f"items[{index}].destination 必须是字符串或 null")
        items.append(
            PlanItem(
                source=_require_str(raw, "source"),
                action=action,
                category=_require_str(raw, "category"),
                destination=destination,
                confidence=float(confidence),
                reason=_require_str(raw, "reason"),
            )
        )
    warnings = data.get("warnings", [])
    if not isinstance(warnings, list) or not all(isinstance(w, str) for w in warnings):
        raise ValidationError("计划字段 warnings 必须是字符串数组")
    return Plan(
        plan_id=_require_str(data, "plan_id"),
        workspace=_require_str(data, "workspace"),
        target_root=_require_str(data, "target_root"),
        instruction=_require_str(data, "instruction"),
        created_at=_require_str(data, "created_at"),
        provider=_require_str(data, "provider"),
        model=_require_str(data, "model"),
        items=items,
        warnings=warnings,
        schema_version=1,
    )


def load_plan(path: Path | str) -> Plan:
    """读取并解析计划文件；格式错误统一转换为 ValidationError。"""

    plan_path = Path(path)
    if not plan_path.is_file():
        raise ValidationError(f"计划文件不存在: {plan_path}")
    try:
        data = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"计划文件不是合法 JSON: {plan_path}") from exc
    return plan_from_dict(data)


def save_plan(plan: Plan, path: Path | str) -> Path:
    """原子写入计划 JSON，避免中断留下半个文件。"""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(
        json.dumps(plan.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temp, target)
    return target


def source_is_protected(relative: str, config: OrganizerConfig) -> bool:
    parts = PurePosixPath(relative).parts
    ignored = {name.lower() for name in config.ignore_dirs}
    protected = {name.lower() for name in config.protected_names}
    if any(part.startswith(".") for part in parts):
        return True
    if any(part.lower() in ignored for part in parts):
        return True
    if parts[-1].lower() in protected:
        return True
    return is_reserved_windows_name(parts[-1])


def validate_plan(plan: Plan, workspace: Path | str, config: OrganizerConfig) -> Plan:
    """校验计划中的每一条路径，拦截越界、受保护文件与重名来源。"""

    root = Path(workspace).resolve()
    if not root.is_dir():
        raise ValidationError(f"工作区不存在或不是目录: {root}")
    if Path(plan.workspace).resolve() != root:
        raise ValidationError("计划所属工作区与当前工作区不一致")
    if plan.target_root != config.target_root:
        raise ValidationError("计划目标目录与当前规则配置不一致")

    seen_sources: set[str] = set()
    for index, item in enumerate(plan.items):
        where = f"items[{index}]"
        if item.action not in {"move", "skip"}:
            raise ValidationError(f"{where}.action 只能是 move 或 skip")
        source_rel = validate_relative_path(item.source, f"{where}.source")
        if source_is_protected(item.source, config):
            raise ValidationError(f"{where}.source 指向受保护文件或目录")
        if item.source in seen_sources:
            raise ValidationError(f"{where}.source 重复: {item.source}")
        seen_sources.add(item.source)
        sanitize_category(item.category)
        if not item.reason.strip():
            raise ValidationError(f"{where}.reason 不能为空")

        source_path = safe_join(root, item.source, f"{where}.source")
        if source_path.exists() and source_path.is_dir():
            raise ValidationError(f"{where}.source 不能是目录")
        if source_path.is_symlink():
            raise ValidationError(f"{where}.source 不能是符号链接")

        if item.action == "skip":
            if item.destination is not None:
                raise ValidationError(f"{where}.destination 在 skip 动作中必须为 null")
            continue

        if not item.destination:
            raise ValidationError(f"{where}.destination 在 move 动作中不能为空")
        dest_rel = validate_relative_path(item.destination, f"{where}.destination")
        if len(dest_rel.parts) != 3:
            raise ValidationError(
                f"{where}.destination 必须位于 target_root/分类/文件名 三层结构"
            )
        if dest_rel.parts[0] != config.target_root:
            raise ValidationError(f"{where}.destination 必须位于 {config.target_root} 下")
        if dest_rel.parts[1] != item.category:
            raise ValidationError(f"{where}.destination 的分类与 category 不一致")
        if dest_rel.parts[2] != source_rel.name:
            raise ValidationError(f"{where}.destination 必须保留原文件名")
        dest_path = safe_join(root, item.destination, f"{where}.destination")
        if dest_path.exists() and dest_path.is_symlink():
            raise ValidationError(f"{where}.destination 不能经过符号链接")

    return plan
