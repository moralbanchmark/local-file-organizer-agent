"""命令行入口：scan / plan / execute / undo / history。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from src import __version__
from src.config import DEFAULT_RULES_PATH, PROJECT_ROOT, OrganizerConfig, Settings, load_rules
from src.core.errors import LLMError, OrganizerError
from src.core.executor import execute_plan
from src.core.models import ExecutionResult, Plan, PreviewItem, UndoResult
from src.core.plan_validator import load_plan, save_plan
from src.core.planner import AgentPlanner
from src.core.scanner import scan_workspace
from src.core.transaction import (
    list_transactions,
    logs_dir,
    plans_dir,
)
from src.core.undo import undo_transaction
from src.llm.zhipu import ZhipuProvider
from src.utils.logging_utils import configure_logging, get_logger
from src.utils.redaction import redact

def _make_console() -> Console:
    return Console(
        file=sys.stdout,
        width=None if sys.stdout.isatty() else 140,
        highlight=False,
    )


console = _make_console()
logger = get_logger("cli")
_ACTION_LABELS = {"move": "移动", "skip": "跳过", "undo": "撤销"}
_STATUS_LABELS = {
    "move": "待移动",
    "skip": "跳过",
    "missing": "源文件缺失",
    "invalid": "路径失效",
    "already_done": "已执行",
    "moved": "已移动",
    "failed": "失败",
    "restore": "待恢复",
    "already_undone": "已恢复",
    "restored": "已恢复",
    "conflict": "路径冲突",
    "undo_failed": "撤销失败",
}


def _settings() -> Settings:
    return Settings.from_env(env_file=PROJECT_ROOT / ".env")


def _config(path: str | Path | None) -> OrganizerConfig:
    return load_rules(path or DEFAULT_RULES_PATH)


def _preview_to_dict(item: PreviewItem) -> dict[str, Any]:
    return {
        "source": item.source,
        "destination": item.destination,
        "action": item.action,
        "status": item.status,
        "message": item.message,
    }


def _execution_to_dict(result: ExecutionResult) -> dict[str, Any]:
    return {
        "dry_run": result.dry_run,
        "status": result.status,
        "moved": result.moved,
        "skipped": result.skipped,
        "failed": result.failed,
        "transaction_id": result.transaction.transaction_id if result.transaction else None,
        "preview": [_preview_to_dict(item) for item in result.preview],
    }


def _undo_to_dict(result: UndoResult) -> dict[str, Any]:
    return {
        "dry_run": result.dry_run,
        "status": result.status,
        "restored": result.restored,
        "failed": result.failed,
        "transaction_id": result.transaction.transaction_id if result.transaction else None,
        "preview": [_preview_to_dict(item) for item in result.preview],
    }


def _emit_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _print_plan(plan: Plan) -> None:
    table = Table(title=f"整理计划 {plan.plan_id}", show_lines=False, expand=True)
    table.add_column("#", justify="right", width=3, no_wrap=True)
    table.add_column("源文件", ratio=3, overflow="fold")
    table.add_column("动作", width=5, no_wrap=True)
    table.add_column("目标路径", ratio=4, overflow="fold")
    table.add_column("置信度", justify="right", width=6, no_wrap=True)
    table.add_column("理由", ratio=5, overflow="fold")
    for index, item in enumerate(plan.items, start=1):
        action = escape(_ACTION_LABELS.get(item.action, item.action))
        destination = escape(item.destination) if item.destination else "（保持原位）"
        table.add_row(
            str(index),
            escape(item.source),
            action,
            destination,
            f"{item.confidence:.2f}",
            escape(item.reason),
        )
    console.print(table)


def _print_preview(preview: list[PreviewItem], title: str) -> None:
    table = Table(title=title, show_lines=False, expand=True)
    table.add_column("#", justify="right", width=3, no_wrap=True)
    table.add_column("源路径 / 原路径", ratio=4, overflow="fold")
    table.add_column("目标路径 / 当前路径", ratio=4, overflow="fold")
    table.add_column("状态", width=10, no_wrap=True)
    table.add_column("说明", ratio=3, overflow="fold")
    for index, item in enumerate(preview, start=1):
        table.add_row(
            str(index),
            escape(item.source),
            escape(item.destination) if item.destination else "（保持原位）",
            escape(_STATUS_LABELS.get(item.status, item.status)),
            escape(item.message),
        )
    console.print(table)


def _print_warnings(warnings: list[str]) -> None:
    for warning in warnings:
        console.print(f"[yellow]提示：[/yellow]{escape(redact(warning))}")


def cmd_scan(args: argparse.Namespace, settings: Settings) -> int:
    config = _config(args.config)
    result = scan_workspace(
        args.workspace,
        config,
        include_snippets=bool(args.include_snippets),
    )
    if args.json:
        _emit_json(
            {
                "workspace": str(Path(args.workspace).resolve()),
                "files": [item.to_dict(include_snippet=True) for item in result.files],
                "skipped_count": result.skipped_count,
                "warnings": result.warnings,
            }
        )
        return 0
    table = Table(title="工作区扫描结果", show_lines=False, expand=True)
    table.add_column("#", justify="right", width=3, no_wrap=True)
    table.add_column("相对路径", ratio=5, overflow="fold")
    table.add_column("扩展名", width=8, no_wrap=True)
    table.add_column("大小(B)", justify="right", width=10, no_wrap=True)
    table.add_column("修改时间", width=25, no_wrap=True)
    for index, item in enumerate(result.files, start=1):
        table.add_row(
            str(index),
            escape(item.relative_path),
            escape(item.suffix or "-"),
            str(item.size),
            item.modified_at,
        )
    console.print(table)
    console.print(
        f"待整理文件 [bold]{len(result.files)}[/bold] 个，跳过隐藏项/保护项/链接 "
        f"[bold]{result.skipped_count}[/bold] 个。本次只扫描，未改动文件。"
    )
    _print_warnings(result.warnings)
    return 0


def cmd_plan(args: argparse.Namespace, settings: Settings) -> int:
    config = _config(args.config)
    include_snippets = bool(
        args.online and (args.include_snippets or settings.allow_content_snippets)
    )
    scan_result = scan_workspace(
        args.workspace, config, include_snippets=include_snippets
    )

    provider: ZhipuProvider | None = None
    if args.online:
        if not settings.has_api_key:
            console.print("[red]错误：[/red]未配置 ZHIPU_API_KEY，无法使用 --online。")
            return 1
        notice = (
            f"数据流向：将向 {settings.base_url} 发送 "
            f"{len(scan_result.files)} 个文件的名称、大小、类型、修改时间与本地规则提示"
            + (
                f"，以及每文件最多 {config.snippet_chars} 字符的文本片段。"
                if include_snippets
                else "；默认不发送文件内容。"
            )
        )
        print(notice, file=sys.stderr)
        try:
            provider = ZhipuProvider(settings)
        except LLMError as exc:
            console.print(f"[red]错误：[/red]{escape(redact(str(exc)))}")
            return 1

    planner = AgentPlanner(
        args.workspace,
        config,
        client=provider,
        include_snippets=include_snippets,
    )
    plan = planner.create_plan(args.instruction, scan_result, use_llm=bool(args.online))
    path = save_plan(plan, plans_dir(args.workspace) / f"{plan.plan_id}.json")

    if args.json:
        _emit_json(plan.to_dict())
        return 0

    _print_plan(plan)
    _print_warnings(plan.warnings)
    console.print(
        f"共 [bold]{len(plan.items)}[/bold] 个文件：计划移动 [bold]{plan.move_count}[/bold] 个，"
        f"跳过 [bold]{plan.skip_count}[/bold] 个；[bold]尚未移动任何文件[/bold]。"
    )
    console.print(f"计划已保存：{escape(str(path))}")
    console.print(f"执行预览：python -m src.main execute --workspace {escape(str(args.workspace))} --plan {escape(str(path))}")
    return 0


def _confirm(prompt: str, *, to_stderr: bool = False) -> bool:
    try:
        if to_stderr:
            print(prompt, end="", file=sys.stderr, flush=True)
            answer = input()
        else:
            answer = input(prompt)
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def cmd_execute(args: argparse.Namespace, settings: Settings) -> int:
    config = _config(args.config)
    plan = load_plan(args.plan)
    root = Path(args.workspace).resolve()

    preview_result = execute_plan(plan, root, config, apply=False)
    if args.json and not args.apply:
        _emit_json(_execution_to_dict(preview_result))
        return 0
    if not args.json:
        _print_preview(
            preview_result.preview,
            "执行前确认" if args.apply else "执行预览（dry-run，不移动文件）",
        )
    if not args.apply:
        console.print("这是 dry-run 预览，未移动任何文件。确认后追加 [bold]--apply[/bold]。")
        return 0
    if not args.yes and not _confirm(
        "确认执行以上移动？输入 y 继续：", to_stderr=bool(args.json)
    ):
        if args.json:
            _emit_json({"status": "cancelled", "message": "未移动任何文件"})
        else:
            console.print("已取消，未移动任何文件。")
        return 0

    result = execute_plan(plan, root, config, apply=True)
    if args.json:
        _emit_json(_execution_to_dict(result))
        return 1 if result.failed else 0
    _print_preview(result.preview, "执行结果")
    if result.transaction is not None:
        console.print(
            f"事务 {escape(result.transaction.transaction_id)} 状态：{escape(result.status)}；"
            f"已移动 [bold]{result.moved}[/bold] 个，跳过 {result.skipped} 个，失败 {result.failed} 个。"
        )
        console.print(f"撤销命令：python -m src.main undo --workspace {escape(str(root))} --apply")
    else:
        console.print(
            f"没有需要执行的新移动；跳过 {result.skipped} 个，失败 {result.failed} 个。"
        )
    return 1 if result.failed else 0


def cmd_undo(args: argparse.Namespace, settings: Settings) -> int:
    config = _config(args.config)
    preview_result = undo_transaction(
        args.workspace, config, args.transaction, apply=False
    )
    if args.json and not args.apply:
        _emit_json(_undo_to_dict(preview_result))
        return 0
    tx = preview_result.transaction
    transaction_label = tx.transaction_id if tx else "-"
    if not args.json:
        _print_preview(preview_result.preview, f"撤销预览（事务 {transaction_label}）")
    if not args.apply:
        console.print("这是撤销预览，未改动任何文件。确认后追加 [bold]--apply[/bold]。")
        return 0
    if not args.yes and not _confirm(
        "确认按以上顺序恢复文件？输入 y 继续：", to_stderr=bool(args.json)
    ):
        if args.json:
            _emit_json({"status": "cancelled", "message": "未改动任何文件"})
        else:
            console.print("已取消，未改动任何文件。")
        return 0
    result = undo_transaction(args.workspace, config, args.transaction, apply=True)
    if args.json:
        _emit_json(_undo_to_dict(result))
        return 1 if result.failed else 0
    _print_preview(result.preview, "撤销结果")
    console.print(
        f"事务 {escape(result.transaction.transaction_id if result.transaction else '-')} 状态：{escape(result.status)}；"
        f"已恢复 [bold]{result.restored}[/bold] 个，失败 {result.failed} 个。"
    )
    return 1 if result.failed else 0


def cmd_history(args: argparse.Namespace, settings: Settings) -> int:
    transactions = list_transactions(args.workspace)
    if args.json:
        _emit_json([tx.to_dict() for tx in transactions])
        return 0
    if not transactions:
        console.print("暂无执行事务。")
        return 0
    table = Table(title="执行历史（最新优先）", expand=True)
    table.add_column("#", justify="right", width=3, no_wrap=True)
    table.add_column("事务 ID", ratio=3, overflow="fold")
    table.add_column("状态", width=22, no_wrap=True)
    table.add_column("移动数", justify="right", width=6, no_wrap=True)
    table.add_column("创建时间", width=26, no_wrap=True)
    table.add_column("计划 ID", ratio=3, overflow="fold")
    for index, tx in enumerate(transactions[: args.limit], start=1):
        table.add_row(
            str(index),
            escape(tx.transaction_id),
            escape(tx.status),
            str(sum(move.status == "done" for move in tx.moves)),
            tx.created_at,
            escape(tx.plan_id),
        )
    console.print(table)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description="本地文件智能整理 Agent：先预览、再执行、可审计、可撤销。",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan = subparsers.add_parser("scan", help="扫描工作区并列出待整理文件")
    scan.add_argument("--workspace", default=".", help="工作区目录，默认当前目录")
    scan.add_argument("--config", default=str(DEFAULT_RULES_PATH), help="规则 YAML 路径")
    scan.add_argument("--include-snippets", action="store_true", help="读取可读文本片段")
    scan.add_argument("--json", action="store_true", help="输出 JSON")
    scan.set_defaults(func=cmd_scan)

    plan = subparsers.add_parser("plan", help="生成整理计划（默认离线规则，--online 用模型）")
    plan.add_argument("--workspace", default=".", help="工作区目录，默认当前目录")
    plan.add_argument("--instruction", required=True, help="自然语言整理要求")
    plan.add_argument("--config", default=str(DEFAULT_RULES_PATH), help="规则 YAML 路径")
    plan.add_argument("--online", action="store_true", help="显式允许调用智谱模型")
    plan.add_argument(
        "--include-snippets",
        action="store_true",
        help="允许向模型发送少量文本片段（需配合 --online）",
    )
    plan.add_argument("--json", action="store_true", help="输出 JSON")
    plan.set_defaults(func=cmd_plan)

    execute = subparsers.add_parser("execute", help="执行指定计划（默认 dry-run）")
    execute.add_argument("--workspace", default=".", help="工作区目录，默认当前目录")
    execute.add_argument("--plan", required=True, help="计划 JSON 路径")
    execute.add_argument("--config", default=str(DEFAULT_RULES_PATH), help="规则 YAML 路径")
    execute.add_argument("--apply", action="store_true", help="实际移动文件")
    execute.add_argument("--yes", action="store_true", help="跳过交互确认（自动化场景）")
    execute.add_argument("--json", action="store_true", help="输出 JSON")
    execute.set_defaults(func=cmd_execute)

    undo = subparsers.add_parser("undo", help="预览或执行最近一次整理的撤销")
    undo.add_argument("--workspace", default=".", help="工作区目录，默认当前目录")
    undo.add_argument("--transaction", default=None, help="指定事务 ID，默认最近一次可撤销事务")
    undo.add_argument("--config", default=str(DEFAULT_RULES_PATH), help="规则 YAML 路径")
    undo.add_argument("--apply", action="store_true", help="实际恢复文件")
    undo.add_argument("--yes", action="store_true", help="跳过交互确认（自动化场景）")
    undo.add_argument("--json", action="store_true", help="输出 JSON")
    undo.set_defaults(func=cmd_undo)

    history = subparsers.add_parser("history", help="查看执行事务历史")
    history.add_argument("--workspace", default=".", help="工作区目录，默认当前目录")
    history.add_argument("--limit", type=int, default=10, help="最多显示条数")
    history.add_argument("--json", action="store_true", help="输出 JSON")
    history.set_defaults(func=cmd_history)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    global console
    parser = build_parser()
    args = parser.parse_args(argv)
    console = _make_console()
    try:
        settings = _settings()
    except OrganizerError as exc:
        console.print(f"[red]配置错误：[/red]{escape(redact(str(exc)))}")
        return 1

    log_file = None
    workspace_path = getattr(args, "workspace", None)
    if (
        workspace_path
        and args.command in {"plan", "execute", "undo"}
        and Path(workspace_path).is_dir()
    ):
        log_file = logs_dir(workspace_path) / "agent.log"
    configure_logging(settings.log_level, log_file)

    try:
        return int(args.func(args, settings))
    except KeyboardInterrupt:
        console.print("\n已中断，未完成本次操作。")
        return 130
    except OrganizerError as exc:
        message = redact(str(exc))
        logger.error("命令 %s 失败: %s", args.command, message)
        console.print(f"[red]错误：[/red]{escape(message)}")
        return 1
    except Exception as exc:  # 最后一道用户友好保护，详细栈写入日志
        message = redact(str(exc))
        logger.exception("命令 %s 出现未预期错误: %s", args.command, message)
        console.print(f"[red]内部错误：[/red]{escape(message)}（详情见日志）")
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
