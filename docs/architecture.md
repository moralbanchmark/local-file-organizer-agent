# 架构与模块设计

## 1. 总体思路

系统将“理解和决策”与“文件操作”隔离：

- **模型只负责生成计划**：通过 `submit_organization_plan` 工具提交 JSON，不接触文件 API。
- **本地编排器负责安全边界**：扫描、规则提示、合并、校验、预览、确认、执行、审计、撤销全部在本地完成。
- **所有副作用可逆**：实际移动写入 `.organizer/transactions/<txn-id>.json`，undo 按逆序恢复。

```mermaid
flowchart TB
    U[用户 / PowerShell] --> CLI[src/main.py CLI]
    CLI --> SCAN[scan_workspace<br/>本地元数据扫描]
    SCAN --> RULES[RuleClassifier<br/>本地规则提示]
    RULES --> PLANNER[AgentPlanner<br/>合并与约束]
    PLANNER -->|在线且显式 --online| LLM[智谱 BigModel API<br/>/chat/completions]
    LLM -->|tool_calls: submit_organization_plan| TOOL[tools/registry.py<br/>schema 与参数解析]
    TOOL --> PLANNER
    PLANNER --> VALID[plan_validator.py<br/>路径、动作、分类校验]
    VALID --> PLANFILE[(.organizer/plans/*.json)]
    PLANFILE --> EXEC[execute_plan<br/>默认 dry-run]
    EXEC --> MOVE[安全移动<br/>os.rename / 不覆盖]
    MOVE --> TX[(.organizer/transactions/*.json)]
    EXEC --> PREVIEW[预览/人工确认]
    CLI --> UNDO[undo_transaction<br/>逆序恢复]
    UNDO --> TX
    TX --> FS[(工作区文件系统)]
    MOVE --> FS
    UNDO --> FS
```

数据流向：

| 环节 | 读取 | 写出/发送 |
|---|---|---|
| 扫描 | 工作区文件元数据；可选文本片段 | 内存 `ScanResult` |
| 在线规划 | 文件名、扩展名、大小、修改时间、规则提示 | 向智谱发送上述元数据；仅在开启片段开关时附加截断片段 |
| 计划保存 | `Plan` 对象 | `.organizer/plans/<plan-id>.json` |
| dry-run | 计划、文件系统状态 | 仅终端预览 |
| 执行 | 计划、确认结果 | 移动文件；`.organizer/transactions/<txn-id>.json` |
| 撤销 | 事务日志、当前文件状态 | 恢复文件；更新事务状态 |

## 2. 模块划分

| 模块 | 文件 | 职责 | 对外接口 |
|---|---|---|---|
| 配置 | `src/config.py` | 读取 `.env` 与 YAML，校验阈值与 URL；隐藏 Key 的 repr | `Settings.from_env`, `load_rules` |
| 扫描 | `src/core/scanner.py` | 递归扫描元数据，跳过隐藏项、符号链接、保护目录 | `scan_workspace` |
| 规则分类 | `src/core/rules.py` | 关键词+扩展名评分，提供模型参考提示与离线兜底 | `RuleClassifier.classify/hints` |
| 规划 | `src/core/planner.py` | 合并模型/规则结果，低置信度保守处理，唯一扩展名约束 | `AgentPlanner.create_plan` |
| 计划校验 | `src/core/plan_validator.py` | JSON 读写与路径/动作/分类/文件名约束 | `validate_plan`, `load_plan`, `save_plan` |
| 工具协议 | `src/tools/registry.py` | Function Calling schema 与 tool_call 参数解析 | `SUBMIT_PLAN_SCHEMA`, `parse_plan_tool_arguments` |
| 模型适配 | `src/llm/zhipu.py` | 标准库 HTTP、超时/429/5xx 重试、工具调用解析 | `ZhipuProvider.propose_plan` |
| 执行 | `src/core/executor.py` | dry-run 预览、冲突避让、不覆盖移动、失败记录 | `build_preview`, `execute_plan` |
| 事务 | `src/core/transaction.py` | 事务 JSON 原子读写、历史排序、损坏跳读 | `save/load/list_transactions` |
| 撤销 | `src/core/undo.py` | 逆序恢复、冲突拒绝、空目录清理、可重试 | `prepare_undo`, `undo_transaction` |
| 工具函数 | `src/utils/` | 相对路径校验、保留名、脱敏、日志 | `safe_join`, `redact`, `configure_logging` |
| 入口 | `src/main.py` | CLI 参数、Rich 表格、JSON 输出、错误映射 | `python -m src.main` |

## 3. 关键设计决策

### 3.1 为什么不用开放式 Agent 自主循环

本地文件操作的风险高于一般查询：模型若拥有任意工具权限，可能生成删除、覆盖或越界路径。因此本项目采用**受约束 Agent**：模型只能调用唯一的 `submit_organization_plan`，不暴露文件写入工具；执行器只接受经过 `validate_plan` 的计划。这样既能体现 Agentic Engineering 的“规划—执行—验证—回滚”，又把不可逆风险控制在本地代码中。

### 3.2 模型与规则混合策略

1. 先对每个文件运行 `RuleClassifier`，得到可解释的规则提示。
2. 在线模式下，模型在工具调用中给出分类、置信度和理由。
3. 合并策略：
   - 模型置信度 ≥ 0.35 且分类合法 → 采用；若分类是“待确认”，置信度上限压到 0.4。
   - 模型低置信度 → 使用高置信度规则；规则也不足 → 保持原位（skip）。
   - 扩展名只对应唯一分类且规则置信度 ≥ 0.9 时，作为硬约束修正明显误分类（实测修复了 `.zip` 备份包被归入项目资料的问题）。
   - 模型与高置信度规则一致时，保留规则的可核验理由。

### 3.3 为什么模型不返回 destination

模型只给 `category`，目标路径由本地根据 `target_root/category/原文件名` 计算。这样模型无法指定任意路径，也保证不重命名原文件。

### 3.4 失败恢复与幂等

- 每移动一个文件前记录 `pending`，成功后改为 `done`；异常记 `failed` 并继续处理其余项。
- 再次执行同一计划时，源文件不存在且目标存在 → `already_done`，不重复搬动，也不产生新事务。
- 撤销时若原路径被占用 → `undo_failed`，不覆盖；释放冲突后可重试，事务状态从 `partially_undone` 变为 `undone`。
- 撤销后清理目标侧空目录，保留工作区原有目录结构。

### 3.5 数据最小化

- 本地扫描只读元数据；在线模式默认只发送文件名、扩展名、大小、修改时间、规则提示。
- 只有显式 `--include-snippets` 或 `ORGANIZER_SHARE_SNIPPETS=true` 才读取文本前 200 字符并发送。
- `.env`、`.git`、`.organizer`、隐藏文件、隐藏目录、受保护文件名、符号链接全部跳过。
- 没有遥测、没有上传全文、没有自动删除。

## 4. 适用范围与演示数据说明

- `demo/sample_workspace/` 是 `scripts/make_demo_workspace.py` 生成的合成样例，文件名和初始目录带有类别提示，用于回归测试、截图和录屏复现；它不是真实目录准确率的评测集。
- 真实目录中的照片、扫描件、无意义文件名（如 `IMG_0001.jpg`）缺少语义线索；当前实现没有 OCR、全文索引或内容去重，分类主要依赖文件名、扩展名、大小、修改时间与可选文本片段（最多 200 字）。
- 当前范围聚焦安全移动、预览、冲突处理、审计与撤销；文件重命名、内容去重、OCR、全文语义检索、压缩解压和永久删除均不在本期范围。
- 真实使用前先执行 `scan` 和 `plan`，确认预览后再 `--apply`；默认在线只发送元数据，片段发送需显式开启。
- 典型实际用途：下载目录整理、课程资料归档、项目交付前归类、批量票据/照片整理。价值在于把手工逐个移动变成可预览、可审计、可撤销的批量操作，而不是自动理解所有文件内容。
