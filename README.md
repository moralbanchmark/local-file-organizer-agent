# 本地文件智能整理 Agent 工具

> 给需要整理大量本地资料的在校学生和小型项目成员，提供一个**先预览、再执行、可审计、可撤销**的整理助手。

- 学号：269092005
- 姓名：吴小芸
- 班级：26软工（专升本）
- 课程：《AI协同软件开发技术》
- 仓库：<https://github.com/moralbanchmark/local-file-organizer-agent>

## 它解决什么问题

下载目录、课程资料目录和项目工作区往往混放着文档、图片、发票、备份包和临时文件。手动整理耗时，按扩展名写脚本又容易误移动重要文件，出错后难以恢复。

本项目把整理拆成**扫描 → 规划 → 预览 → 确认 → 执行 → 审计 → 撤销**的闭环：模型只通过受约束的 Function Calling 提交计划，真正移动文件的是经过路径校验的本地执行器；默认 dry-run，任何移动都会记入事务日志，可以一键恢复。

## 实际用途

它面向“文件类型混杂、文件名有一定含义、需要安全批量移动”的本地目录，典型场景：

1. **下载目录整理**：把散落在下载目录中的项目资料、发票/报销单、图片、学习资料、表格和压缩包分类到 `organized/分类/`，先预览再执行，误放后可以撤销。
2. **课程资料归档**：把课件、复习笔记、课程作业归入“学习资料”，把数据表、压缩包分别归类；可以在 `config/rules.yaml` 中增加自己的课程名和关键词。
3. **项目交付前整理**：把需求说明、会议纪要、接口文档归到“项目资料”，把票据、图片、备份包分开，减少交作业或交付前手工移动的遗漏和误操作。
4. **批量票据/照片整理**：按文件名中的“发票、报销、照片、板书、截图”等关键词归类；目标重名时自动加序号，不覆盖已有文件。

与手工移动或普通脚本相比，它的实际作用是把整理变成**批量操作 + 计划预览 + 人工确认 + 不覆盖 + 事务日志 + 一键撤销**；模型只负责给分类建议，文件移动由本地程序执行。

适用边界：文件名有语义或可以用规则描述时效果最好；照片、扫描件和无意义文件名（如 `IMG_0001.jpg`）目前没有 OCR，需要先重命名或自行扩展规则。它不处理文件重命名、内容去重、全文语义检索和永久删除。

## 演示样例与真实效果的边界

`demo/sample_workspace/` 是 `scripts/make_demo_workspace.py` 生成的**合成样例**：文件数量固定，文件名和初始目录特意带有类别线索（如“差旅发票”“软件工程课件”“项目例会纪要”），用于回归测试、截图和录屏的可复现性。**它不代表真实目录的分类准确率。**

真实使用时，请把 `--workspace` 指向自己的目录，并先执行 `scan` 和 `plan` 查看预览。`IMG_20261223.jpg`、`scan001.pdf` 这类无语义文件名，以及图片/扫描件的内容，目前没有 OCR 支持，模型主要依据文件名、扩展名等元数据和可选的文本片段判断；名称含糊的文件可能被跳过或归入“待确认”。如果需要更贴合自己的分类，可编辑 `config/rules.yaml` 中的关键词与扩展名规则。

当前实现聚焦“安全移动 + 预览 + 冲突处理 + 审计 + 撤销”，暂未包含文件重命名、内容去重、OCR、全文语义检索、压缩解压与永久删除。

## 功能清单

- [x] 工作区扫描与规则配置：递归扫描元数据，跳过隐藏文件、保护目录、符号链接和 `organized` 目标目录。
- [x] 自然语言意图解析与智能分类：支持智谱 `glm-4-flash` 的 Prompt + Function Calling；模型不可用时自动回退到本地规则。
- [x] 整理计划预览与人工确认：输出目标路径、理由与置信度；默认 dry-run，不确定文件保持原位或进入“待确认”。
- [x] 安全执行、冲突处理与审计日志：路径穿越拦截、不会覆盖同名文件、追加序号、移动失败可追踪、事务日志持久化。
- [x] 撤销回滚与幂等重跑：按逆序恢复文件、清理空的目标目录、冲突时拒绝覆盖并允许重试；重复执行不会重复搬运。

## 环境要求

- Python **3.10+**（本项目在 Python 3.11.9 上测试）
- 离线规则模式：无需网络或 API Key
- 在线模式：可选的智谱 BigModel API Key（申请入口：<https://open.bigmodel.cn/>）

## 安装

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

macOS / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

编辑 `.env`，把 `ZHIPU_API_KEY` 换成自己的真实 Key。`.env` 已加入 `.gitignore`，不会进入仓库。`requirements.txt` 锁定了实测通过的依赖版本；测试依赖见 `requirements-dev.txt`：

```bash
python -m pip install -r requirements-dev.txt
```

## 运行

### 1. 扫描

```bash
python -m src.main scan --workspace demo/sample_workspace
```

### 2. 生成计划

离线规则模式（不发网络请求）：

```bash
python -m src.main plan --workspace demo/sample_workspace --instruction "按项目资料、票据、图片、学习资料、表格、压缩包、待确认整理到 organized；无法确认的文件放入待确认并降低置信度。"
```

在线模型模式（显式允许调用智谱）：

```bash
python -m src.main plan --workspace demo/sample_workspace --online --instruction "按项目资料、票据、图片、学习资料、表格、压缩包、待确认整理到 organized；无法确认的文件放入待确认并降低置信度。"
```

> 在线模式默认只发送文件名、扩展名、大小、修改时间与本地规则提示，不发送文件内容。需要内容片段时显式追加 `--include-snippets`（或在 `.env` 中设 `ORGANIZER_SHARE_SNIPPETS=true`）；命令会在请求前打印数据流向。

计划保存在 `demo/sample_workspace/.organizer/plans/<plan-id>.json`，此时**尚未移动任何文件**。

### 3. 预览与执行

```bash
# 默认就是 dry-run 预览
python -m src.main execute --workspace demo/sample_workspace --plan demo/sample_workspace/.organizer/plans/<plan-id>.json

# 实际执行：先打印预览并交互确认；自动化场景可用 --yes
python -m src.main execute --workspace demo/sample_workspace --plan demo/sample_workspace/.organizer/plans/<plan-id>.json --apply
```

### 4. 撤销与历史

```bash
python -m src.main undo --workspace demo/sample_workspace            # 撤销预览
python -m src.main undo --workspace demo/sample_workspace --apply    # 交互确认后恢复
python -m src.main history --workspace demo/sample_workspace
```

所有命令都支持 `--json`，便于自动化读取；`scan --include-snippets` 只读取本地片段，不联网。

## 测试

```bash
python -m pytest -q
python -m pytest --cov=src --cov-branch --cov-report=term-missing --cov-report=html
```

当前基线：**119 项自动化测试全部通过，语句覆盖率 90.2%，分支覆盖率 84.7%**；覆盖正常路径、边界路径与至少 3 条异常路径（输入缺失、计划格式错误、接口超时/HTTP 错误、权限锁、原路径冲突、路径穿越等）。详细结果见 `docs/test_report.md` 与 `htmlcov/index.html`（测试后生成，不入库）。

## 演示材料

- 合成演示工作区：`demo/sample_workspace/`
- 演示视频：`demo/演示视频.mp4`（5 段，约 2 分 03 秒，1920×1132，无声真实终端录屏，由学生本人按 `demo/演示脚本.md` 现场讲解；第 4 段展示真实 Function Calling 过程，第 5 段展示 119 项测试与覆盖率总结）
- 旁白脚本：`demo/演示脚本.md`
- 截图与报告：`docs/screenshots/`、`docs/`

离线演示（无需 Key 或网络）：

```bash
python -m src.main scan --workspace demo/sample_workspace
python -m src.main plan --workspace demo/sample_workspace --instruction "按项目资料、票据、图片、学习资料、表格、压缩包、待确认整理到 organized；无法确认的文件放入待确认并降低置信度。"
```

## 安全与隐私设计

- 默认 dry-run；`--apply` 才移动，并需交互确认（自动化才显式 `--yes`）。
- 所有来源与目标必须是工作区内的相对路径；拒绝 `..`、绝对路径、Windows 保留名、符号链接与受保护项。
- 不永久删除文件；同名冲突自动生成 `名称 (1).扩展名`。
- 隐藏文件/目录（如 `.env`、`.git`）与受保护目录不扫描、不移动。
- 模型仅返回计划，不直接操作文件；模型输出经 JSON schema 与本地校验后才生效。
- 失败/重名/缺失都会写入 `.organizer/transactions/<id>.json`；日志不记录 API Key、手机号或身份证号样式内容。
- 日志与错误消息经过脱敏；演示数据均为合成数据。

更完整的设计见 [docs/architecture.md](docs/architecture.md)，AI 协作记录见 [docs/AI_COLLAB.md](docs/AI_COLLAB.md)，可信度审查见 [docs/security_review.md](docs/security_review.md)。

## 已知问题

1. 在线分类结果受模型随机性与网络影响；发生错误时会回退本地规则，项目演示以“计划预览 + 人工确认”为准。
2. Windows 上被其他程序占用的文件会移动失败，失败记录会保存在事务日志；关闭占用程序后可重试，已成功的移动仍可撤销。
3. 执行阶段只移动文件，不删除来源空目录；撤销时会清理目标侧产生的空目录，保留原有目录结构。
4. 跨卷移动会退回 `shutil.move`；同卷优先使用原子改名。
5. 合成样例的文件名带有分类提示，真实目录（尤其照片/扫描件）的分类准确率需要在目标目录上单独验证；请以 `plan` 预览和人工确认为准。

## 目录说明

```text
.
├── README.md
├── LICENSE
├── THIRD_PARTY_NOTICES.md
├── .env.example
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
├── config/rules.yaml              # 分类规则、忽略项与阈值
├── src/
│   ├── main.py                    # CLI 入口与参数装配
│   ├── config.py                  # .env / YAML 配置
│   ├── core/                      # 扫描、规则、规划、校验、执行、事务、撤销
│   ├── tools/registry.py          # Function Calling schema 与参数解析
│   ├── llm/                       # 智谱适配器与通用协议
│   └── utils/                     # 路径安全、脱敏、日志
├── tests/                         # pytest 自动化测试
├── demo/                          # 合成演示工作区、演示脚本、演示视频
├── docs/                          # 报告、架构、测试记录、截图
└── scripts/make_demo_workspace.py # 重建演示数据
```

## 许可证

MIT License，版权归吴小芸（2026）所有。第三方依赖与模型服务说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
