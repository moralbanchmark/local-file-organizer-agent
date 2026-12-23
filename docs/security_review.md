# 可信度审查与合规记录

> 对应模板第四节。审查原则：AI 给出的版本号、参数名、行为描述和许可证结论都按“待验证假设”处理，至少用文档、实测或包元数据核对一次。

## 1. 幻觉核查

| # | AI 给出的说法 / 初稿假设 | 核查方式（文档 / 实测） | 结论 | 修正做法 |
|---:|---|---|---|---|
| 1 | 模型返回置信度高时分类一定可靠，可以直接采纳 | 真实调用智谱 `glm-4-flash`，对 `项目备份_2026-11.zip` 返回 `项目资料`、confidence=1.0 | **错误** | 增加“扩展名唯一归属 + 规则置信度 ≥0.9”的硬约束；实测修正为 `压缩包` |
| 2 | 调用智谱必须新增 `openai` SDK | 核对智谱 OpenAI 兼容接口 `/chat/completions`；用标准库 `urllib` 实测 `tools` / `tool_choice` 成功返回 `tool_calls` | **错误** | 不新增 `openai` 依赖；`src/llm/zhipu.py` 使用 `urllib`，减少依赖面 |
| 3 | 当前依赖满足 `requirements.txt` 的 `rich<15` 约束 | `importlib.metadata.version('rich')` 实测为 `15.0.0`，与 `<15` 冲突 | **错误** | 将约束改为 `rich>=13.0,<16.0`，重新运行 `pip install -r requirements.txt` 核对（依赖均为 already satisfied） |
| 4 | 重复执行同一计划会再次搬动文件或报错 | 自动测试 `test_execute_is_idempotent_on_repeat`：第二次执行 `moved=0`、事务不新增，源文件缺失且目标存在记为 `already_done` | **错误** | 保留该语义并纳入测试与文档，确保幂等重跑 |
| 5 | 目标重名时直接用 `Path.rename` 覆盖即可 | Windows 实测 + 设计审查：覆盖会丢失已有文件；跨平台覆盖语义不一致 | **错误** | 改为“存在即追加 ` (n)` + `os.rename` 不覆盖 + 执行时二次检查”；纳入 `test_existing_destination_is_renamed_not_overwritten` |

补充核对：Python 3.11.9 实测支持 `Path.is_relative_to`（3.9+）与 `dataclasses`；README 要求 Python 3.10+，与代码一致。

## 2. 密钥与隐私检查

| 检查项 | 结果 | 证据 |
|---|---|---|
| 代码中无硬编码密钥与令牌 | ✓ | `src/config.py` 只从 `.env`/环境变量读取；`.env.example` 为 `your_api_key_here`；Git 索引扫描未发现真实 Key |
| `.env` 未入库，仓库有 `.env.example` | ✓ | `git check-ignore -v .env` 输出 `.gitignore:2:.env`；`git ls-files` 仅有 `.env.example` |
| 日志与报错不打印密钥、手机号、身份证号 | ✓ | `src/utils/redaction.py` 脱敏；`tests/test_paths_and_redaction.py::test_redact_sensitive_patterns`、`tests/test_zhipu.py::test_provider_does_not_retry_401_and_redacts_body`、`tests/test_executor.py::test_failure_midway_is_recorded_and_undo_recovers` |
| 只采集完成功能所必需的数据 | ✓ | 默认只读文件名、扩展名、大小、修改时间；文本片段仅在 `--include-snippets` 或 `ORGANIZER_SHARE_SNIPPETS=true` 时读取，最多 200 字符 |
| 演示数据已脱敏，不含真实个人信息 | ✓ | `scripts/make_demo_workspace.py` 生成合成文件；票据、报销单、成绩均为“示例”数据；不含真实手机号/身份证号 |
| 调用第三方接口前已告知数据流向 | ✓ | `src/main.py` 在 `--online` 请求前向 stderr 打印数据流向；README 与本节均有说明；模型仅收到元数据/规则提示（除非显式启用片段） |

补充说明：

- 模型没有文件写入工具，只返回 `submit_organization_plan` 参数；实际移动由本地执行器完成。
- 本地日志 `.organizer/logs/agent.log` 只保存时间、级别、文件名/路径与操作结果；不保存 API Key 或文件内容。
- 演示完成后可将 `.env` 中的 Key 在智谱控制台轮换；仓库仅保留 `.env.example`。

## 3. 依赖许可证与合规

| 依赖 / 资源 | 实测版本 | 许可证 | 分发要求 | 与本项目是否兼容 |
|---|---:|---|---|---|
| PyYAML | 6.0.4 | MIT | 保留版权与许可文本 | 兼容 |
| python-dotenv | 1.2.4 | BSD-3-Clause | 保留版权与许可文本 | 兼容 |
| rich | 15.0.0 | MIT | 保留版权与许可文本 | 兼容 |
| markdown-it-py | 4.2.0 | MIT | 保留版权与许可文本 | 兼容 |
| mdurl | 0.1.2 | MIT | 保留版权与许可文本 | 兼容 |
| Pygments | 2.21.0 | BSD-2-Clause | 保留版权与许可文本 | 兼容 |
| colorama | 0.4.6 | BSD-3-Clause | 保留版权与许可文本 | 兼容 |
| pytest（仅开发） | 9.2.0 | MIT | 保留版权与许可文本 | 兼容 |
| pytest-cov（仅开发） | 7.1.0 | MIT | 保留版权与许可文本 | 兼容 |
| coverage（仅开发） | 7.17.4 | Apache-2.0 | 保留 NOTICE/许可文本 | 兼容（未修改源码） |
| pluggy（仅开发） | 1.7.0 | MIT | 保留版权与许可文本 | 兼容 |
| iniconfig（仅开发） | 2.3.1 | MIT | 保留版权与许可文本 | 兼容 |
| packaging（仅开发） | 26.3 | Apache-2.0 OR BSD-2-Clause | 保留版权与许可文本 | 兼容 |
| Pillow（仅开发/文档图） | 11.3.0 | MIT-CMU | 保留版权与许可文本 | 兼容 |

- 核查方式：`importlib.metadata` 读取包元数据；PyPI 项目页交叉核对；未发现 GPL/AGPL 依赖。
- 本项目采用 MIT License，允许修改、再分发与商用，保留版权与许可声明即可。
- 智谱 BigModel 是外部服务而非随项目分发的代码；在线调用需遵守服务方条款，项目默认不上传文件内容，片段上传需显式开启。

## 4. 审查结论

1. **幻觉核查**：共抽查 5 条，其中 5 条原说法/初稿假设被实测或审查推翻，均已修正或补充测试。
2. **密钥与隐私**：6 项检查全部通过；`.env` 不入库、真实 Key 未进入 Git 索引；演示数据为合成数据。
3. **许可证**：共核对 14 个依赖（7 个运行时/平台相关，7 个开发测试/文档相关），全部与 MIT 分发兼容，无需替换或隔离。

结论：**☑ 可直接交付**（提交前再次执行密钥扫描与测试回归）。
