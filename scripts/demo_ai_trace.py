"""演示第 4 段：真实调用智谱 Function Calling，并打印可读的 AI 参与过程。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import Settings, load_rules
from src.core.planner import AgentPlanner
from src.core.rules import RuleClassifier
from src.core.scanner import scan_workspace
from src.llm.base import LLMPlanDraft
from src.llm.zhipu import ZhipuProvider

WORKSPACE = ROOT / "demo" / "sample_workspace"
MARKER = WORKSPACE / ".organizer" / "ai_demo_done.txt"
INSTRUCTION = (
    "按项目资料、票据、图片、学习资料、表格、压缩包、待确认整理到 organized；"
    "无法确认的文件放入待确认并降低置信度。"
)


class CachedDraftProvider:
    """把已经拿到的模型草稿交给规划器做本地合并，避免重复请求。"""

    def __init__(self, draft: LLMPlanDraft, provider_name: str, model: str):
        self.draft = draft
        self.provider_name = provider_name
        self.model = model

    def propose_plan(self, instruction, files, config, rule_hints):  # type: ignore[override]
        return self.draft


def main() -> None:
    print("=" * 66)
    print(" AI 参与演示：智谱 Function Calling")
    print("=" * 66, flush=True)
    settings = Settings.from_env(env_file=ROOT / ".env")
    if not settings.has_api_key:
        print("未配置 ZHIPU_API_KEY；请在 .env 中填写后重试。")
        return
    config = load_rules()
    scan_result = scan_workspace(WORKSPACE, config)
    print(f"[1] 本地只读扫描：{len(scan_result.files)} 个文件")
    print("    发送给模型：文件名、扩展名、大小、时间、规则提示；不发送文件内容", flush=True)
    print("[2] 等待智谱模型返回 submit_organization_plan 工具调用 ...", flush=True)

    provider = ZhipuProvider(settings)
    hints = RuleClassifier(config).hints(scan_result.files)
    draft = provider.propose_plan(INSTRUCTION, scan_result.files, config, hints)
    print(f"[3] 模型响应：{len(draft.items)} 个分类项；provider={provider.provider_name}，model={provider.model}")
    print("    工具：submit_organization_plan（JSON 参数先经本地 schema 与路径校验）")

    cached = CachedDraftProvider(draft, provider.provider_name, provider.model)
    plan = AgentPlanner(WORKSPACE, config, client=cached).create_plan(
        INSTRUCTION, scan_result, use_llm=True
    )
    print("[4] 模型建议 + 本地规则校验后的代表性结果：")
    by_source = {item.source: item for item in plan.items}
    for source in [
        "项目备份_2026-11.zip",
        "票据/差旅发票_示例_2026-11.png",
        "学习资料/操作系统复习笔记.txt",
        "待确认/misc_notes.dat",
    ]:
        item = by_source.get(source)
        if item is None:
            continue
        action = "移动" if item.action == "move" else "保持原位"
        print(f"    {source}")
        print(f"      -> {action} / {item.category} | 置信度 {item.confidence:.2f}")
        print(f"      理由：{item.reason}")
    print(f"[5] 计划合计：移动 {plan.move_count} 个，跳过 {plan.skip_count} 个；尚未移动任何文件")
    print("=" * 66, flush=True)
    MARKER.parent.mkdir(parents=True, exist_ok=True)
    MARKER.write_text("done", encoding="utf-8")


if __name__ == "__main__":
    main()
