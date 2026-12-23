from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pytest

from src.config import OrganizerConfig, Settings, load_rules
from src.core.models import Plan, ScanResult
from src.core.planner import AgentPlanner
from src.core.scanner import scan_workspace
from src.llm.base import LLMAssignment, LLMPlanDraft

INSTRUCTION = (
    "按项目资料、票据、图片、学习资料、表格、压缩包、待确认分类整理到 organized 下；"
    "无法确认的文件放入待确认；不确定时保持保守。"
)


class FakeProvider:
    provider_name = "fake"
    model = "fake-model-1"

    def __init__(
        self,
        assignments: Iterable[LLMAssignment] | None = None,
        notes: list[str] | None = None,
        error: Exception | None = None,
    ):
        self.assignments = list(assignments or [])
        self.notes = notes or []
        self.error = error
        self.calls: list[dict[str, object]] = []

    def propose_plan(self, instruction, files, config, rule_hints) -> LLMPlanDraft:
        self.calls.append(
            {
                "instruction": instruction,
                "files": files,
                "config": config,
                "rule_hints": rule_hints,
            }
        )
        if self.error is not None:
            raise self.error
        return LLMPlanDraft(items=list(self.assignments), notes=list(self.notes))


def py_files(root: Path) -> list[str]:
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and ".organizer" not in path.parts
    )


@pytest.fixture
def config() -> OrganizerConfig:
    return load_rules()


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "workspace"
    (root / "项目资料").mkdir(parents=True)
    (root / "票据").mkdir()
    (root / "图片").mkdir()
    (root / "学习资料").mkdir()
    (root / "待确认").mkdir()
    (root / ".git").mkdir()
    (root / "organized").mkdir()

    (root / "项目资料" / "需求说明_v2.md").write_text("# 需求说明\n", encoding="utf-8")
    (root / "项目资料" / "项目例会纪要.txt").write_text("会议纪要\n", encoding="utf-8")
    (root / "票据" / "报销单_示例.txt").write_text("报销单\n", encoding="utf-8")
    (root / "图片" / "校园秋景照片.png").write_bytes(b"not-a-real-png")
    (root / "学习资料" / "操作系统复习笔记.txt").write_text("复习笔记\n", encoding="utf-8")
    (root / "学习资料" / "数据库作业统计_示例.csv").write_text(
        "a,b\n1,2\n", encoding="utf-8"
    )
    (root / "项目备份_2026-11.zip").write_bytes(b"PK\x03\x04fake-zip")
    (root / "待确认" / "misc_notes.dat").write_bytes(b"\x00\x01unknown")
    (root / ".hidden.txt").write_text("hidden", encoding="utf-8")
    (root / ".git" / "config").write_text("git", encoding="utf-8")
    (root / ".env.local").write_text("SECRET=hidden", encoding="utf-8")
    (root / "organized" / "已整理.txt").write_text("existing", encoding="utf-8")
    (root / "Thumbs.db").write_bytes(b"thumb")
    return root


@pytest.fixture
def offline_settings() -> Settings:
    return Settings(api_key=None, backoff_seconds=0.0)


@pytest.fixture
def scan(workspace: Path, config: OrganizerConfig) -> ScanResult:
    return scan_workspace(workspace, config)


def build_plan(
    workspace: Path,
    config: OrganizerConfig,
    *,
    use_llm: bool = False,
    client=None,
    instruction: str = INSTRUCTION,
    allow_fallback: bool = True,
) -> Plan:
    scan_result = scan_workspace(workspace, config)
    planner = AgentPlanner(
        workspace,
        config,
        client=client,
        allow_fallback=allow_fallback,
    )
    return planner.create_plan(instruction, scan_result, use_llm=use_llm)
