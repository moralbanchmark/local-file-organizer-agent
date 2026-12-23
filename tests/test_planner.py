from __future__ import annotations

import copy
from pathlib import Path

import pytest

from src.config import OrganizerConfig
from src.core.errors import LLMError, PlanningError, ValidationError
from src.core.models import Plan
from src.core.plan_validator import load_plan, plan_from_dict, save_plan, validate_plan
from src.core.planner import AgentPlanner
from src.core.scanner import scan_workspace
from src.llm.base import LLMAssignment
from tests.conftest import FakeProvider, INSTRUCTION, build_plan


def _by_source(plan: Plan) -> dict[str, object]:
    return {item.source: item for item in plan.items}


def test_offline_plan_classifies_and_keeps_unknown(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    items = _by_source(plan)
    assert plan.provider == "rules"
    assert plan.model == "local-rules-v1"
    assert items["项目资料/需求说明_v2.md"].category == "项目资料"
    assert items["票据/报销单_示例.txt"].category == "票据"
    assert items["图片/校园秋景照片.png"].category == "图片"
    assert items["学习资料/操作系统复习笔记.txt"].category == "学习资料"
    assert items["学习资料/数据库作业统计_示例.csv"].category == "表格"
    assert items["项目备份_2026-11.zip"].category == "压缩包"
    assert items["待确认/misc_notes.dat"].action == "skip"
    assert items["待确认/misc_notes.dat"].destination is None
    assert plan.move_count == 7
    assert plan.skip_count == 1


def test_online_merge_rules_and_model_guards(workspace: Path, config: OrganizerConfig):
    provider = FakeProvider(
        assignments=[
            LLMAssignment("待确认/misc_notes.dat", "move", "待确认", 0.9, "内容无法识别"),
            LLMAssignment("学习资料/操作系统复习笔记.txt", "move", "待确认", 0.1, "低置信度"),
            LLMAssignment("项目备份_2026-11.zip", "move", "项目资料", 1.0, "名字含项目"),
            LLMAssignment("票据/报销单_示例.txt", "skip", "待确认", 0.8, "模型要求先不动"),
            LLMAssignment("不存在.txt", "move", "项目资料", 1.0, "编造来源"),
            LLMAssignment("项目资料/需求说明_v2.md", "move", "学习资料", 0.95, "第一次"),
            LLMAssignment("项目资料/需求说明_v2.md", "skip", "待确认", 0.5, "重复"),
        ],
        notes=["整体备注"],
    )
    plan = build_plan(workspace, config, use_llm=True, client=provider)
    items = _by_source(plan)
    assert plan.provider == "fake"
    assert plan.model == "fake-model-1"
    assert items["待确认/misc_notes.dat"].action == "move"
    assert items["待确认/misc_notes.dat"].category == "待确认"
    assert items["待确认/misc_notes.dat"].confidence <= 0.4
    assert items["学习资料/操作系统复习笔记.txt"].category == "学习资料"
    assert "模型置信度不足" in items["学习资料/操作系统复习笔记.txt"].reason
    assert items["项目备份_2026-11.zip"].category == "压缩包"
    assert "规则约束" in items["项目备份_2026-11.zip"].reason
    assert items["票据/报销单_示例.txt"].action == "skip"
    assert items["项目资料/需求说明_v2.md"].category == "学习资料"
    assert len(provider.calls) == 1
    joined = " ".join(plan.warnings)
    assert "清单外文件" in joined
    assert "重复分类" in joined
    assert "整体备注" in joined


def test_model_matching_rule_uses_rule_reason(workspace: Path, config: OrganizerConfig):
    provider = FakeProvider(
        assignments=[
            LLMAssignment("图片/校园秋景照片.png", "move", "图片", 0.98, "看文件名"),
        ]
    )
    plan = build_plan(workspace, config, use_llm=True, client=provider)
    item = _by_source(plan)["图片/校园秋景照片.png"]
    assert item.category == "图片"
    assert "模型与规则一致" in item.reason
    assert "照片" in item.reason


def test_model_low_confidence_without_rule_is_skipped(workspace: Path, config: OrganizerConfig):
    provider = FakeProvider(
        assignments=[
            LLMAssignment("待确认/misc_notes.dat", "move", "未知分类", 0.1, "猜的"),
        ]
    )
    plan = build_plan(workspace, config, use_llm=True, client=provider)
    item = _by_source(plan)["待确认/misc_notes.dat"]
    assert item.action == "skip"


def test_model_error_falls_back_to_rules_with_redaction(
    workspace: Path, config: OrganizerConfig
):
    provider = FakeProvider(error=LLMError("调用超时 phone=13812345678 key=secret"))
    plan = build_plan(workspace, config, use_llm=True, client=provider)
    assert plan.provider == "rules-fallback"
    assert "13812345678" not in " ".join(plan.warnings)
    assert "REDACTED_PHONE" in " ".join(plan.warnings)
    assert len(plan.items) == 8


def test_model_error_without_fallback_raises(workspace: Path, config: OrganizerConfig):
    provider = FakeProvider(error=LLMError("timeout"))
    with pytest.raises(PlanningError, match="模型规划失败"):
        build_plan(
            workspace,
            config,
            use_llm=True,
            client=provider,
            allow_fallback=False,
        )


def test_missing_client_and_bad_instruction(workspace: Path, config: OrganizerConfig):
    scan_result = scan_workspace(workspace, config)
    planner = AgentPlanner(workspace, config, client=None)
    with pytest.raises(PlanningError, match="模型客户端"):
        planner.create_plan(INSTRUCTION, scan_result, use_llm=True)
    with pytest.raises(ValidationError, match="不能为空"):
        planner.create_plan("   ", scan_result, use_llm=False)
    with pytest.raises(ValidationError, match="2000"):
        planner.create_plan("x" * 2001, scan_result, use_llm=False)


def test_plan_serialization_roundtrip(tmp_path: Path, workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)
    path = save_plan(plan, tmp_path / "nested" / "plan.json")
    loaded = load_plan(path)
    assert loaded.to_dict() == plan.to_dict()
    assert plan_from_dict(plan.to_dict()).plan_id == plan.plan_id


def test_plan_loading_errors(tmp_path: Path):
    with pytest.raises(ValidationError, match="不存在"):
        load_plan(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    with pytest.raises(ValidationError, match="合法 JSON"):
        load_plan(bad)


def test_plan_from_dict_rejects_bad_shapes(workspace: Path, config: OrganizerConfig):
    base = build_plan(workspace, config).to_dict()
    cases = []
    data = copy.deepcopy(base); data["schema_version"] = 2; cases.append((data, "schema_version"))
    data = copy.deepcopy(base); data["items"] = {}; cases.append((data, "items"))
    data = copy.deepcopy(base); data["items"] = [1]; cases.append((data, "items"))
    data = copy.deepcopy(base); data["items"][0]["confidence"] = 2; cases.append((data, "confidence"))
    data = copy.deepcopy(base); data["items"][0]["confidence"] = True; cases.append((data, "confidence"))
    data = copy.deepcopy(base); data["items"][0]["destination"] = 123; cases.append((data, "destination"))
    data = copy.deepcopy(base); data["warnings"] = "bad"; cases.append((data, "warnings"))
    data = copy.deepcopy(base); data["plan_id"] = ""; cases.append((data, "plan_id"))
    for data, message in cases:
        with pytest.raises(ValidationError, match=message):
            plan_from_dict(data)


def test_validate_plan_rejects_tampering(workspace: Path, config: OrganizerConfig):
    plan = build_plan(workspace, config)

    def bad(mutator, message: str):
        clone = copy.deepcopy(plan)
        mutator(clone)
        with pytest.raises(ValidationError, match=message):
            validate_plan(clone, workspace, config)

    bad(lambda p: p.items[0].__setattr__("destination", "../evil.txt"), r"\.\.")
    bad(
        lambda p: p.items[0].__setattr__("destination", "organized/压缩包/other.txt"),
        "保留原文件名",
    )
    bad(lambda p: p.items[0].__setattr__("category", "其他"), "分类与 category 不一致")
    bad(
        lambda p: p.items[0].__setattr__("destination", "other/项目资料/需求说明_v2.md"),
        "必须位于 organized",
    )
    bad(lambda p: p.items[0].__setattr__("action", "copy"), "move 或 skip")
    bad(lambda p: p.items[0].__setattr__("source", "../secret.txt"), r"\.\.")
    bad(lambda p: p.items[0].__setattr__("source", ".env"), "受保护")
    bad(lambda p: p.items[0].__setattr__("reason", " "), "不能为空")
    bad(lambda p: p.items[0].__setattr__("source", "项目资料"), "目录")
    bad(lambda p: p.items.append(copy.deepcopy(p.items[0])), "重复")

    clone = copy.deepcopy(plan)
    clone.target_root = "elsewhere"
    with pytest.raises(ValidationError, match="目标目录"):
        validate_plan(clone, workspace, config)
    clone = copy.deepcopy(plan)
    clone.workspace = str(workspace.parent)
    with pytest.raises(ValidationError, match="工作区不一致"):
        validate_plan(clone, workspace, config)
    clone = copy.deepcopy(plan)
    skip = next(item for item in clone.items if item.action == "skip")
    skip.destination = "organized/待确认/misc_notes.dat"
    with pytest.raises(ValidationError, match="skip"):
        validate_plan(clone, workspace, config)
