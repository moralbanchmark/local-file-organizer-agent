# 测试记录

## 1. 测试环境与执行方式

- 系统：Windows（win32）
- Python：3.11.9
- pytest：9.2.0，pytest-cov：7.1.0，coverage：7.17.4
- 命令：

```bash
python -m pytest --cov=src --cov-branch --cov-report=term-missing --cov-report=html
```

- 结果：**119 passed，0 failed，耗时约 8.8 秒；语句覆盖率 90.2%，分支覆盖率 84.7%**。
- 原始输出见 `docs/test_output.txt`；覆盖率 HTML 见测试后生成的 `htmlcov/index.html`（不入库）。
- 另在全新 `.venv` 中按锁定版本安装 `requirements-dev.txt` 后复跑：`119 passed in 6.57s`，确认 README 安装流程在干净环境可执行。

> 说明：所有自动化测试均使用 `tmp_path` 或合成数据，验证的是代码行为与边界条件，不构成真实目录分类准确率指标。真实目录的效果需单独用 `scan`/`plan` 预览评估。

## 2. 测试用例清单（节选 13 条，覆盖正常/边界/异常）

| 用例编号 | 被测功能 | 输入 / 场景 | 预期结果 | 实际结果 | 是否通过 |
|---|---|---|---|---|---:|
| TC-01 | 扫描过滤 | 含隐藏文件、`.git`、`.env.local`、`Thumbs.db`、`organized/`、普通文件的合成目录 | 只返回 8 个普通文件；隐藏与保护项不进计划 | 8 个文件；跳过计数 ≥4 | 通过 |
| TC-02 | 规则分类 | `差旅发票_示例.png`、`misc_notes.dat` | 发票→票据且置信度 ≥0.9；未知文件→待确认/保守跳过 | 符合预期 | 通过 |
| TC-03 | 混合规划 | 模型将 `.zip` 误判为项目资料、将未知文件置为待确认 | 唯一扩展名规则把 zip 修正为压缩包；待确认置信度被压到 ≤0.4 | 修正生效；置信度 0.40 | 通过 |
| TC-04 | 计划安全校验 | 计划被手工改成 `../evil.txt`、目标越出 organized、重复 source、受保护 `.env` | 抛出 `ValidationError`，计划不能进入执行 | 全部被拦截 | 通过 |
| TC-05 | dry-run | 正常计划执行 `apply=False` | 文件内容快照完全不变，不写事务，不创建目标目录 | 快照一致、无事务 | 通过 |
| TC-06 | 实际执行与审计 | 执行 7 个移动 + 1 个跳过 | 7 个文件移动成功；写入事务记录；状态 completed | 7 移动/1 跳过/0 失败 | 通过 |
| TC-07 | 幂等重跑 | 同一计划第二次执行 | moved=0；7 个 already_done；不新增事务 | 符合预期 | 通过 |
| TC-08 | 同名冲突 | 目标位置已有同名文件 | 不覆盖；新文件变成 `报销单_示例 (1).txt`；已有内容保持 | 符合预期 | 通过 |
| TC-09 | 异常：缺失源文件 | 计划后删掉一个源文件，目标也不存在 | 预览标记 missing；执行返回失败计数 1、事务状态 completed_with_errors | 符合预期 | 通过 |
| TC-10 | 异常：接口超时/HTTP 错误 | 首次 HTTP 500 后成功；HTTP 401；网络错误连续失败 | 500/网络错误按次数重试；401 立即失败；错误体中的手机号被脱敏 | 重试次数、异常与脱敏均符合 | 通过 |
| TC-11 | 异常：格式错误 | `load_plan` 读取 `{`；不支持的 schema_version；tool arguments 非法 JSON | 统一转换为 `ValidationError` / `LLMError`，错误信息可读 | 符合预期 | 通过 |
| TC-12 | 撤销与冲突重试 | 执行后撤销；在源路径新建冲突文件后再次撤销 | 首次恢复 7 个；冲突时拒绝覆盖且 partially_undone；移除冲突后重试成功 | 状态与文件内容符合 | 通过 |
| TC-13 | 失败恢复 | 执行第 2 个移动时模拟权限锁异常 | 记录 failed，其他 6 个成功；事务 completed_with_errors；undo 恢复 6 个 | 符合预期，错误中手机号脱敏 | 通过 |

此外，`test_paths_and_redaction.py` 对空值、绝对路径、`..`、`\`、Windows 保留名、非法分类名逐一做了参数化测试；`test_config.py` 覆盖缺失/非法 YAML、非法 URL、非法数字/日志级别等 19 个配置用例。

## 3. 覆盖率记录

命令：`coverage json -o coverage.json`（基于上面的 pytest-cov 数据）。

| 模块 / 文件 | 语句覆盖率 | 分支覆盖率 | 未覆盖部分及原因 |
|---|---:|---:|---|
| `src/config.py` | 96.6% | 94.2% | 少量非法环境变量分支未穷举 |
| `src/core/scanner.py` | 84.2% | 89.3% | 真实的不可读文件/权限异常在 Windows 测试环境不易稳定复现 |
| `src/core/rules.py` | 97.9% | 95.0% | 后备分类的一个分支 |
| `src/core/planner.py` | 97.0% | 97.2% | 极端模型备注截断分支 |
| `src/core/plan_validator.py` | 92.8% | 87.1% | 部分手动篡改 plan 的次级分支 |
| `src/core/executor.py` | 82.4% | 75.0% | 跨卷 `EXDEV` 回退、执行后并发改名等 Windows 下难以构造的路径 |
| `src/core/transaction.py` | 94.3% | 80.8% | 损坏事务文件的部分字段组合 |
| `src/core/undo.py` | 80.7% | 77.5% | 极端的运行期文件类型变化分支 |
| `src/llm/zhipu.py` | 94.5% | 77.8% | 多种 HTTP 状态组合的成功重试分支 |
| `src/tools/registry.py` | 97.8% | 94.4% | 一个非法 item 类型分支 |
| `src/main.py` | 80.2% | 67.3% | Rich 表格的展示性分支与人工确认异常分支 |
| `src/utils/paths.py` | 93.5% | 88.9% | 符号链接与保留名的部分平台分支 |
| `src/utils/redaction.py` | 100.0% | 100.0% | — |
| **合计** | **90.2%** | **84.7%** | 核心路径已覆盖；未覆盖分支已在风险中说明 |

## 4. 运行证据

摘自 `docs/test_output.txt`（与终端截图命令一致）：

```text
platform win32 -- Python 3.11.9, pytest-9.2.0, pluggy-1.7.0
rootdir: ...\local-file-organizer-agent
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.10.0, platformdirs-4.13.5, cov-7.1.0
collected 119 items
...
tests\test_zhipu.py .............                                        [100%]

=============== 119 passed in 8.79s ===============
```

最终交付前会再运行一次完整回归，并更新本文件数字。
