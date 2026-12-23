from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.main import main
from tests.conftest import INSTRUCTION


def _json_out(capsys) -> object:
    return json.loads(capsys.readouterr().out)


def test_cli_scan_json(workspace: Path, capsys):
    code = main(["scan", "--workspace", str(workspace), "--json"])
    data = _json_out(capsys)
    assert code == 0
    assert len(data["files"]) == 8
    assert data["skipped_count"] >= 4


def test_cli_help_and_version(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    assert "1.0.0" in capsys.readouterr().out


def test_cli_plan_execute_undo_flow(workspace: Path, capsys):
    code = main(
        [
            "plan",
            "--workspace",
            str(workspace),
            "--instruction",
            INSTRUCTION,
            "--json",
        ]
    )
    plan = _json_out(capsys)
    assert code == 0
    assert plan["provider"] == "rules"
    plan_files = list((workspace / ".organizer" / "plans").glob("*.json"))
    assert len(plan_files) == 1
    assert not (workspace / "organized" / "项目资料" / "需求说明_v2.md").exists()

    code = main(
        [
            "execute",
            "--workspace",
            str(workspace),
            "--plan",
            str(plan_files[0]),
            "--json",
        ]
    )
    dry = _json_out(capsys)
    assert code == 0
    assert dry["dry_run"] is True
    assert dry["moved"] == 0
    assert not (workspace / "organized" / "项目资料" / "需求说明_v2.md").exists()

    code = main(
        [
            "execute",
            "--workspace",
            str(workspace),
            "--plan",
            str(plan_files[0]),
            "--apply",
            "--yes",
            "--json",
        ]
    )
    applied = _json_out(capsys)
    assert code == 0
    assert applied["status"] == "completed"
    assert applied["moved"] == 7
    assert (workspace / "organized" / "项目资料" / "需求说明_v2.md").is_file()

    code = main(["history", "--workspace", str(workspace), "--json"])
    history = _json_out(capsys)
    assert code == 0
    assert len(history) == 1
    assert history[0]["status"] == "completed"

    code = main(
        [
            "undo",
            "--workspace",
            str(workspace),
            "--apply",
            "--yes",
            "--json",
        ]
    )
    undone = _json_out(capsys)
    assert code == 0
    assert undone["status"] == "undone"
    assert undone["restored"] == 7
    assert (workspace / "项目资料" / "需求说明_v2.md").is_file()


def test_cli_text_outputs(workspace: Path, capsys):
    code = main(["scan", "--workspace", str(workspace)])
    out = capsys.readouterr().out
    assert code == 0
    assert "工作区扫描结果" in out
    assert "未改动文件" in out

    code = main(
        [
            "plan",
            "--workspace",
            str(workspace),
            "--instruction",
            INSTRUCTION,
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "整理计划" in out
    assert "尚未移动任何文件" in out

    plan_file = next((workspace / ".organizer" / "plans").glob("*.json"))
    code = main(
        [
            "execute",
            "--workspace",
            str(workspace),
            "--plan",
            str(plan_file),
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "dry-run" in out
    assert "未移动任何文件" in out


def test_cli_cancel_confirm(workspace: Path, capsys, monkeypatch):
    plan_code = main(
        [
            "plan",
            "--workspace",
            str(workspace),
            "--instruction",
            INSTRUCTION,
            "--json",
        ]
    )
    assert plan_code == 0
    capsys.readouterr()
    plan_file = next((workspace / ".organizer" / "plans").glob("*.json"))
    monkeypatch.setattr("builtins.input", lambda _: "n")
    code = main(
        [
            "execute",
            "--workspace",
            str(workspace),
            "--plan",
            str(plan_file),
            "--apply",
        ]
    )
    assert code == 0
    assert "已取消" in capsys.readouterr().out
    assert not (workspace / "organized" / "项目资料").exists()


def test_cli_errors_and_empty_history(workspace: Path, capsys):
    code = main(["history", "--workspace", str(workspace)])
    assert code == 0
    assert "暂无执行事务" in capsys.readouterr().out

    code = main(["undo", "--workspace", str(workspace)])
    assert code == 1
    assert "没有可撤销" in capsys.readouterr().out

    code = main(["execute", "--workspace", str(workspace), "--plan", "missing.json"])
    assert code == 1
    assert "计划文件不存在" in capsys.readouterr().out

    code = main(
        [
            "plan",
            "--workspace",
            str(workspace),
            "--instruction",
            INSTRUCTION,
            "--config",
            "missing.yaml",
        ]
    )
    assert code == 1
    assert "规则文件不存在" in capsys.readouterr().out


def test_cli_online_without_key_fails(workspace: Path, capsys, monkeypatch):
    monkeypatch.setenv("ZHIPU_API_KEY", "")
    code = main(
        [
            "plan",
            "--workspace",
            str(workspace),
            "--instruction",
            INSTRUCTION,
            "--online",
        ]
    )
    captured = capsys.readouterr()
    assert code == 1
    assert "ZHIPU_API_KEY" in captured.out
    assert not list((workspace / ".organizer").rglob("plan-*.json"))
