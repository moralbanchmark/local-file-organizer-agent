"""根据真实项目内容生成期末综合设计报告与两页选题报告。"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
REPORT_PATH = DOCS / "AI协同软件开发技术_期末综合设计报告_吴小芸_269092005.docx"
TOPIC_PATH = DOCS / "选题报告_吴小芸_269092005.docx"
HEADER_TEXT = "《AI 协同软件开发技术》期末综合设计报告｜吴小芸 269092005"
DARK = RGBColor(0x1F, 0x3A, 0x5F)
GRAY = RGBColor(0x47, 0x55, 0x69)


def set_run_font(run, size: float = 9, bold: bool = False, color: RGBColor | None = None,
                 font: str = "宋体", code: bool = False) -> None:
    latin = "Consolas" if code else font
    run.font.name = latin
    run.font.size = Pt(size)
    run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), latin)
    rfonts.set(qn("w:hAnsi"), latin)
    rfonts.set(qn("w:eastAsia"), font)


def add_para(doc, text: str = "", *, size: float = 10.5, bold: bool = False,
             color: RGBColor | None = None, align=None, space_after: float = 4,
             space_before: float = 0, line_spacing: float = 1.35,
             first_line_indent: float | None = None, font: str = "宋体",
             keep_with_next: bool = False):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(space_before)
    pf.line_spacing = line_spacing
    pf.keep_with_next = keep_with_next
    if first_line_indent is not None:
        pf.first_line_indent = Cm(first_line_indent)
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color or RGBColor(0x1F, 0x29, 0x37), font=font)
    return p


def add_heading(doc, text: str, level: int = 1):
    sizes = {1: 15, 2: 12.5, 3: 11}
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    set_run_font(run, size=sizes[level], bold=True, color=DARK, font="黑体")
    return p


def add_bullets(doc, items: Iterable[str], size: float = 10):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.25
        run = p.add_run(item)
        set_run_font(run, size=size)


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(cell, top=55, bottom=55, left=75, right=75) -> None:
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = tcPr.first_child_found_in("w:tcMar")
    if tcMar is None:
        tcMar = OxmlElement("w:tcMar")
        tcPr.append(tcMar)
    for tag, value in (("top", top), ("bottom", bottom), ("start", left), ("end", right)):
        node = tcMar.find(qn(f"w:{tag}"))
        if node is None:
            node = OxmlElement(f"w:{tag}")
            tcMar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_text(cell, text: Any, *, size: float = 8.6, bold: bool = False,
                  color: RGBColor | None = None, align=None, code: bool = False,
                  font: str = "宋体") -> None:
    cell.text = ""
    lines = str(text).split("\n")
    first = True
    for line in lines:
        paragraph = cell.paragraphs[0] if first else cell.add_paragraph()
        first = False
        if align is not None:
            paragraph.alignment = align
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.12
        run = paragraph.add_run(line)
        set_run_font(run, size=size, bold=bold, color=color or RGBColor(0x1F, 0x29, 0x37), code=code, font=font)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP


def set_table_fixed(table) -> None:
    table.autofit = False
    table.allow_autofit = False
    tblPr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)


def mark_header_row(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)


def add_table(doc, headers: list[str], rows: list[list[Any]], widths_cm: list[float], *,
              font_size: float = 8.6, header_size: float = 8.8,
              code_cols: set[int] | None = None, center_cols: set[int] | None = None):
    code_cols = code_cols or set()
    center_cols = center_cols or set()
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed(table)
    for i, width in enumerate(widths_cm):
        table.columns[i].width = Cm(width)

    header = table.rows[0]
    mark_header_row(header)
    for i, text in enumerate(headers):
        cell = header.cells[i]
        cell.width = Cm(widths_cm[i])
        shade_cell(cell, "1F4E79")
        set_cell_margins(cell)
        set_cell_text(
            cell,
            text,
            size=header_size,
            bold=True,
            color=RGBColor(0xFF, 0xFF, 0xFF),
            align=WD_ALIGN_PARAGRAPH.CENTER,
        )

    for row_data in rows:
        row = table.add_row()
        for i, value in enumerate(row_data):
            cell = row.cells[i]
            cell.width = Cm(widths_cm[i])
            set_cell_margins(cell)
            set_cell_text(
                cell,
                value,
                size=font_size,
                align=WD_ALIGN_PARAGRAPH.CENTER if i in center_cols else None,
                code=i in code_cols,
            )
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def add_code_block(doc, text: str, *, size: float = 8.0, title: str | None = None) -> None:
    if title:
        add_para(doc, title, size=9.2, bold=True, color=DARK, space_after=2)
    table = doc.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_fixed(table)
    table.columns[0].width = Cm(16.6)
    cell = table.cell(0, 0)
    cell.width = Cm(16.6)
    shade_cell(cell, "F4F6F8")
    set_cell_margins(cell, top=70, bottom=70, left=90, right=90)
    cell.text = ""
    lines = text.replace("\r\n", "\n").split("\n")
    for index, line in enumerate(lines):
        p = cell.paragraphs[0] if index == 0 else cell.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        run = p.add_run(line if line else " ")
        set_run_font(run, size=size, code=True)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def add_image(doc, path: Path, width_cm: float, caption: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    add_para(doc, caption, size=9, color=GRAY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)


def add_page_field(paragraph) -> None:
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)
    set_run_font(run, size=9, color=GRAY)


def new_document(header_text: str = HEADER_TEXT) -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal.font.size = Pt(10.5)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    header_p = sec.header.paragraphs[0]
    header_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = header_p.add_run(header_text)
    set_run_font(run, size=8.5, color=GRAY)
    footer_p = sec.footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer_p.add_run("第 ")
    set_run_font(run, size=9, color=GRAY)
    add_page_field(footer_p)
    run = footer_p.add_run(" 页")
    set_run_font(run, size=9, color=GRAY)
    return doc


def parse_ai_records() -> list[list[str]]:
    lines = (DOCS / "AI_COLLAB.md").read_text(encoding="utf-8").splitlines()
    rows: list[list[str]] = []
    in_table = False
    for line in lines:
        if line.startswith("| # | 日期 |"):
            in_table = True
            continue
        if in_table:
            if not line.strip().startswith("|"):
                break
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
                continue
            if len(cells) == 7:
                rows.append(cells)
    if len(rows) < 10:
        raise RuntimeError("AI 使用记录解析失败")
    return rows


def extract_prompts() -> list[str]:
    text = (DOCS / "AI_COLLAB.md").read_text(encoding="utf-8")
    blocks = re.findall(r"### 模板 [ABC].*?```text\n(.*?)\n```", text, flags=re.S)
    if len(blocks) != 3:
        raise RuntimeError("Prompt 模板解析失败")
    return blocks


def build_main_report() -> None:
    doc = new_document()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    test_output = (DOCS / "test_output.txt").read_text(encoding="utf-8")
    ai_records = parse_ai_records()
    prompts = extract_prompts()

    # 封面
    add_para(doc, "武 汉 商 学 院", size=20, bold=True, color=DARK, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=60, space_after=18, font="黑体")
    add_para(doc, "《AI 协同软件开发技术》", size=18, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12, font="黑体")
    add_para(doc, "期末综合设计报告", size=28, bold=True, color=DARK, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=44, font="黑体")
    add_table(
        doc,
        ["项目", "内容"],
        [
            ["项目名称", "本地文件智能整理 Agent 工具"],
            ["学　　号", "269092005"],
            ["姓　　名", "吴小芸"],
            ["班　　级", "26软工（专升本）"],
            ["仓库链接", "https://github.com/moralbanchmark/local-file-organizer-agent"],
            ["提交日期", "2026-12-23"],
        ],
        [4.0, 10.8],
        font_size=11,
        header_size=11,
        center_cols={0},
    )
    add_para(doc, "课程编码：BD0300146", size=10.5, color=GRAY, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=18)
    doc.add_page_break()

    # 一、选题
    add_heading(doc, "一、选题", 1)
    add_heading(doc, "1.1 项目基本信息", 2)
    add_table(
        doc,
        ["项目", "填写内容"],
        [
            ["项目名称", "本地文件智能整理 Agent 工具"],
            ["一句话价值主张", "给需要在本地整理大量资料的在校学生和小型项目成员，提供一个先预览、再执行、可审计、可撤销的整理助手。"],
            ["真实用户", "在校学生、课程项目成员、需要整理下载目录/课程资料/项目工作区的本地用户"],
            ["典型使用场景", "下载目录、课程资料和项目资料混放；用户用自然语言描述分类要求，系统扫描并生成整理计划，确认后在本地安全移动文件，出错可撤销。"],
            ["数据来源与授权", "全部读取本地工作区文件元数据；在线模型为可选，需显式 --online，默认只发送文件名/扩展名/大小/修改时间/规则提示，文本片段需显式 --include-snippets。演示数据全部为合成数据。"],
            ["技术栈", "Python 3.10+（实测 3.11.9）；标准库 urllib；PyYAML；python-dotenv；Rich；智谱 glm-4-flash（可选）；pytest + pytest-cov"],
            ["预计核心功能数", "5 项：扫描与规则配置；意图解析与混合分类；计划预览与确认；安全执行/冲突/审计；撤销回滚与幂等重跑"],
        ],
        [3.2, 12.8],
        font_size=9.2,
        center_cols={0},
    )
    add_para(
        doc,
        "演示样例说明：demo/sample_workspace 是脚本生成的合成样例，文件名（如“差旅发票”“软件工程课件”）和初始目录自带类别线索，用于回归测试、截图与录屏复现，不代表真实目录的分类准确率。真实目录中的照片、扫描件或无意义文件名（如 IMG_0001.jpg）目前没有 OCR 支持，分类主要依赖文件名、扩展名等元数据与可选文本片段；请先用 plan 预览，必要时调整 config/rules.yaml。",
        size=9,
        color=GRAY,
    )

    add_heading(doc, "1.2 三个必答问题", 2)
    add_table(
        doc,
        ["问题", "你的回答"],
        [
            ["① 谁会用？", "需要整理下载目录、课程资料和项目资料的在校学生与小型项目成员；本人也是目标用户。"],
            ["② 不用会怎样？", "手工移动耗时且容易误放；直接写脚本又缺少预览、冲突处理与恢复，模型直接操作文件还存在误删/越界风险。"],
            ["③ 数据从哪来？", "输入来自用户指定的本地工作区；默认只读文件名/扩展名/大小/时间等元数据。在线规划只发送上述元数据和规则提示，内容片段需显式开启；演示数据由脚本合成，不含真实个人信息，项目也没有遥测上传。"],
        ],
        [3.2, 12.8],
        font_size=9.2,
        center_cols={0},
    )
    add_para(doc, "选题自检结论：一个人可以完成；目标用户明确且愿意使用；5 项核心功能可在三周内交付并完成测试与文档。", size=10, bold=True, color=DARK)

    add_heading(doc, "1.3 课程能力在本项目中的落点", 2)
    add_table(
        doc,
        ["课程能力", "在本项目中的落点", "证据（文件或提交记录）"],
        [
            ["Prompt 工程", "系统提示把文件名/元数据视为不可信数据；规则提示权重与低置信度保守策略；沉淀三套可复用 Prompt。", "src/llm/zhipu.py；docs/AI_COLLAB.md"],
            ["需求分析与问题建模", "五模块、P0–P2 用户故事、Given–When–Then 验收标准、范围与风险表。", "本报告第一、二节；docs/architecture.md"],
            ["工程化与模块拆分", "config/core/tools/llm/utils 分层；Provider 协议隔离模型；执行器不依赖模型。", "src/core、src/tools、src/llm；提交 feat: 实现配置加载… / 实现结构化计划…"],
            ["测试设计", "119 项 pytest 用例，覆盖正常/边界/异常、冲突、重试、撤销与路径安全。", "tests/；docs/test_report.md；提交 test/feat 记录"],
            ["Git 与协作", "按功能分阶段提交；README、AI 记录与提交对应；.gitignore 排除密钥与运行态。", "git log；.gitignore"],
            ["安全与合规", "路径穿越/符号链接/保护文件拦截；不覆盖；默认 dry-run；脱敏；许可证审查。", "src/utils/paths.py、redaction.py；docs/security_review.md"],
            ["API / Function Calling / Agent", "智谱 OpenAI 兼容接口；submit_organization_plan 工具 schema；tool_calls 解析与兜底。", "src/llm/zhipu.py；src/tools/registry.py；tests/test_zhipu.py"],
        ],
        [2.8, 8.2, 5.0],
        font_size=8.5,
        header_size=8.8,
    )

    add_heading(doc, "1.4 范围界定", 2)
    scope_rows = [
        ["1. 工作区扫描与 YAML 规则配置（隐藏/保护/链接过滤）", "1. Web 前端、登录、多用户与云端同步"],
        ["2. 自然语言 + Function Calling 的混合分类与规则兜底", "2. 文件内容全文上传、OCR、语义搜索问答"],
        ["3. 计划 JSON、dry-run 预览、人工确认、路径校验", "3. 文件重命名、内容去重、永久删除、压缩解压、跨盘/远程文件系统管理"],
        ["4. 安全执行、重名冲突、审计日志、撤销与幂等", "4. 模型微调、多人协作权限、移动端应用"],
    ]
    add_table(
        doc,
        ["本期必做（承诺交付）", "明确不做（本期排除）"],
        scope_rows,
        [8.0, 8.0],
        font_size=8.8,
        code_cols=set(),
    )

    add_heading(doc, "1.5 风险与应对", 2)
    add_table(
        doc,
        ["风险", "可能影响", "应对措施", "触发信号"],
        [
            ["模型接口不稳定或返回误分类", "计划生成失败或分类不可靠", "超时/429/5xx 有限重试；失败回退本地规则；唯一扩展名强约束；待确认置信度上限 0.4；计划必须预览", "请求耗时升高、HTTP 错误、模型理由与规则冲突"],
            ["误移动、覆盖或路径越界", "用户文件丢失或被放到工作区外", "默认 dry-run；路径规范化与符号链接拒绝；不覆盖；原路径冲突时撤销失败并可重试；操作日志", "出现同名目标、异常路径、undo conflict"],
            ["范围膨胀与三周时间不足", "核心闭环做不完、报告空洞", "限定 5 个核心功能；P0 优先；不新增 Web/数据库；每阶段测试与提交", "新增需求无法映射到 5 个模块或测试无法覆盖"],
            ["密钥/隐私泄露", "Key 被提交或用户文件名外传风险", ".env 忽略；.env.example 占位；默认只发元数据；片段显式开启；日志脱敏；合成演示数据", "git scan 命中真实 Key、日志出现手机号/令牌"],
        ],
        [2.8, 4.0, 6.3, 3.0],
        font_size=8.4,
    )

    doc.add_page_break()
    add_heading(doc, "1.6 实际用途与适用边界", 2)
    add_para(doc, "本工具的实际用途集中在“文件类型混杂、文件名有一定语义、需要安全批量移动”的本地目录，目标是把手工逐个移动变成可预览、可审计、可撤销的批量操作。", size=9.6)
    add_table(
        doc,
        ["典型场景", "具体做法", "实际作用"],
        [
            ["下载目录整理", "把下载目录中的项目资料、票据、图片、学习资料、表格、压缩包分别归入 organized 下对应分类；先 scan + plan 预览再 apply。", "批量减少目录杂乱；误放可用 undo 恢复，不需要逐个拖拽。"],
            ["课程资料归档", "按课件、复习笔记、作业、课程名等关键词归档；可在 config/rules.yaml 增加自己的课程关键词。", "把不同课程或不同类型的资料快速集中，保留原文件不覆盖。"],
            ["项目交付前整理", "需求、会议纪要、接口文档归项目资料；票据、图片、备份包分开；无法判断的保持原位或待确认。", "减少交付前手工归类遗漏与误操作；事务日志可追溯每次移动。"],
            ["批量票据/照片整理", "按文件名中的发票、报销、照片、板书、截图等关键词分类；同名目标自动加序号。", "批量处理重复类型文件，遇到重名不覆盖，出错可撤销。"],
        ],
        [2.7, 8.0, 5.3],
        font_size=8.3,
        header_size=8.6,
    )
    add_para(doc, "适用边界：文件名有语义或能用规则描述时效果最好；照片、扫描件、无意义文件名（如 IMG_0001.jpg）目前没有 OCR 支持，需先重命名或自行扩展规则。当前版本聚焦“安全移动 + 预览 + 冲突处理 + 审计 + 撤销”，不包含文件重命名、内容去重、全文语义检索、压缩解压与永久删除。", size=9, color=GRAY)

    # 二、需求与设计
    add_heading(doc, "二、需求与设计", 1)
    add_heading(doc, "2.1 用户故事", 2)
    add_table(
        doc,
        ["编号", "用户故事（作为…我希望…以便…）", "优先级"],
        [
            ["US-01", "作为课程项目成员，我希望扫描工作区并得到文件清单，以便在移动前确认范围。", "P0"],
            ["US-02", "作为普通用户，我希望用自然语言生成整理计划并看到理由与置信度，以便判断是否采纳。", "P0"],
            ["US-03", "作为谨慎的用户，我希望默认 dry-run 且同名冲突不覆盖，以便避免丢失文件。", "P0"],
            ["US-04", "作为出错后的用户，我希望撤销最近一次整理并查看事务历史，以便恢复原状。", "P0"],
            ["US-05", "作为离线用户，我希望没有 API Key 时也能用本地规则完成整理。", "P1"],
            ["US-06", "作为高级用户，我希望调整规则与阈值，以便适配自己的资料习惯。", "P2"],
        ],
        [1.6, 12.4, 2.0],
        font_size=8.8,
        center_cols={0, 2},
    )

    add_heading(doc, "2.2 验收标准", 2)
    add_table(
        doc,
        ["故事编号", "验收标准（给定—当—则）", "验证方式"],
        [
            ["US-01", "给定含隐藏文件、.git、.env.local、Thumbs.db 与 organized/ 的工作区，当执行 scan 时，则只返回普通文件清单且未移动任何文件。", "自动测试 test_scan_workspace…"],
            ["US-02", "给定模型将 .zip 误判为项目资料且未知文件置信度高，当生成计划时，则唯一扩展名规则把 zip 修正为压缩包，待确认置信度不超过 0.4。", "自动测试 test_online_merge_rules…"],
            ["US-03", "给定目标路径已有同名文件，当执行 apply 时，则原文件保持、新文件重命名为“名称 (1).扩展名”，不覆盖。", "自动测试 test_existing_destination…"],
            ["US-04", "给定一次 apply 已移动 7 个文件，当执行 undo --apply 时，则文件内容快照完全恢复、目标空目录被清理、事务状态为 undone。", "自动测试 test_apply_then_undo…"],
            ["US-05", "给定未配置 API Key，当使用离线规划时，则按本地规则生成计划并跳过未知文件。", "自动测试 test_offline_plan…"],
        ],
        [1.7, 10.6, 3.7],
        font_size=8.4,
        center_cols={0},
    )

    add_heading(doc, "2.3 架构与模块划分", 2)
    add_para(doc, "系统分三层：用户入口（Python CLI）、核心处理（扫描/规划/校验/执行/撤销）与外部依赖/存储（文件系统、智谱模型、.organizer 计划与事务）。模型只通过 submit_organization_plan 提交计划，所有文件操作均由本地校验后的执行器完成。", size=10)
    add_image(doc, DOCS / "architecture.png", 16.2, "图 2-1 系统架构与数据流（Mermaid 源见 docs/architecture.md）")
    add_table(
        doc,
        ["模块", "职责（一句话）", "对外接口", "依赖"],
        [
            ["config", "读取 .env/YAML，校验阈值、URL 与分类规则，隐藏 Key 的 repr。", "Settings.from_env；load_rules", "python-dotenv、PyYAML"],
            ["scanner", "只读扫描元数据，跳过隐藏/保护/符号链接与目标目录。", "scan_workspace", "config、paths"],
            ["rules", "关键词+扩展名评分，生成规则提示与离线兜底。", "RuleClassifier.classify/hints", "config、models"],
            ["planner", "合并模型与规则结果，执行低置信度与唯一扩展名约束。", "AgentPlanner.create_plan", "rules、llm、plan_validator"],
            ["plan_validator", "计划序列化与路径/动作/分类/文件名约束。", "validate_plan；load/save_plan", "paths、models"],
            ["tools.registry", "Function Calling schema 与参数解析。", "SUBMIT_PLAN_SCHEMA；parse_plan_tool_arguments", "llm.base、errors"],
            ["llm.zhipu", "标准库 HTTP 调智谱，tool_calls 解析、重试与脱敏。", "ZhipuProvider.propose_plan", "urllib、tools"],
            ["executor", "dry-run 预览、重名避让、不覆盖移动与失败记录。", "build_preview；execute_plan", "transaction、paths"],
            ["transaction", "事务 JSON 原子读写与历史排序。", "save/load/list_transactions", "models"],
            ["undo", "按逆序恢复、冲突拒绝、空目录清理与重试。", "prepare_undo；undo_transaction", "executor、transaction"],
            ["main", "CLI 参数、Rich 表格、JSON 输出与错误映射。", "python -m src.main", "全部核心模块"],
        ],
        [2.4, 7.1, 4.0, 2.5],
        font_size=8.0,
        header_size=8.4,
    )

    doc.add_page_break()
    add_heading(doc, "2.4 目录规划", 2)
    tree = """local-file-organizer-agent/
├── README.md / LICENSE / THIRD_PARTY_NOTICES.md / .env.example
├── requirements.txt / requirements-dev.txt / pytest.ini / .gitignore
├── config/rules.yaml
├── src/
│   ├── main.py；config.py
│   ├── core/  errors.py models.py scanner.py rules.py planner.py
│   │          plan_validator.py executor.py transaction.py undo.py
│   ├── tools/registry.py
│   ├── llm/   base.py zhipu.py
│   └── utils/ paths.py redaction.py logging_utils.py
├── tests/     conftest.py test_config.py test_paths_and_redaction.py
│              test_scanner_rules.py test_planner.py test_tools.py
│              test_zhipu.py test_executor.py test_undo_transaction.py test_cli.py
├── docs/      architecture.md/.png, AI_COLLAB.md, security_review.md,
│              test_report.md, test_output.txt, screenshots/, 期末报告/选题报告
├── demo/      sample_workspace/, 演示脚本.md, 演示视频.mp4
└── scripts/   make_demo_workspace.py, make_demo_title_cards.py,
               make_architecture_diagram.py, build_report.py"""
    add_code_block(doc, tree, size=8.6)
    doc.add_page_break()

    # 三、AI 使用记录
    add_heading(doc, "三、AI 使用记录", 1)
    add_para(doc, "记录目的不是证明“用了 AI”，而是证明“在指挥 AI”：每条都写明产出、采纳/修改与验证结论；日期均为 2026-12-23，前 8 条与仓库的功能提交对应，后 6 条对应测试、合规、文档、演示与打包。", size=10)
    add_heading(doc, "3.1 AI 使用记录", 2)
    add_table(
        doc,
        ["#", "日期", "工具 / 模型", "Prompt 摘要（≤20字）", "AI 产出", "采纳与修改", "结论"],
        ai_records,
        [0.7, 1.2, 2.6, 2.7, 3.1, 5.0, 1.0],
        font_size=7.7,
        header_size=8.0,
        center_cols={0, 1, 6},
    )

    add_heading(doc, "3.2 可复用的 Prompt 沉淀", 2)
    add_para(doc, "以下为项目中实际使用并沉淀的三类模板；模板中不保留未实际使用的占位模板。", size=10)
    for label, block in zip(
        ["模板 A：功能实现类", "模板 B：审查类", "模板 C：测试生成类"],
        prompts,
    ):
        add_para(doc, label, size=9.5, bold=True, color=DARK, space_before=4, space_after=2)
        add_code_block(doc, block, size=8.3)
    doc.add_page_break()

    # 四、可信度审查
    add_heading(doc, "四、可信度审查", 1)
    add_heading(doc, "4.1 幻觉核查", 2)
    add_table(
        doc,
        ["#", "AI 给出的说法 / 初稿假设", "核查方式（文档 / 实测）", "结论", "修正做法"],
        [
            ["1", "模型置信度高时分类一定可靠，可直接采纳", "真实调用 glm-4-flash，项目备份 zip 被归入项目资料且置信度 1.0", "错误", "增加扩展名唯一分类+规则≥0.9 的硬约束，实测修正为压缩包"],
            ["2", "调用智谱必须新增 openai SDK", "核对兼容 /chat/completions；urllib 实测 tools/tool_choice 返回 tool_calls", "错误", "使用标准库 urllib，减少依赖"],
            ["3", "当前依赖满足 requirements 的 rich<15", "importlib.metadata 实测 rich=15.0.0，与 <15 冲突", "错误", "约束改为 rich>=13.0,<16.0 并重新安装核对"],
            ["4", "重复执行同一计划会再次搬运或报错", "test_execute_is_idempotent_on_repeat：moved=0、无新事务、already_done", "错误", "确认幂等语义并纳入测试/文档"],
            ["5", "目标重名时直接 rename 覆盖即可", "Windows 实测+设计审查：覆盖会丢失既有文件，跨平台语义不一致", "错误", "改为存在即追加 (n)，不覆盖，执行时二次检查"],
        ],
        [0.6, 3.2, 4.6, 1.0, 7.2],
        font_size=8.0,
        header_size=8.2,
        center_cols={0, 3},
    )
    add_para(doc, "补充：Python 3.11.9 实测支持 Path.is_relative_to（3.9+）与 dataclasses；README 要求 Python 3.10+，与代码一致。", size=9, color=GRAY)

    add_heading(doc, "4.2 密钥与隐私检查", 2)
    add_table(
        doc,
        ["检查项", "结果", "证据（文件与行号，或截图说明）"],
        [
            ["代码中无硬编码密钥与令牌", "✓", "src/config.py 仅从 .env/环境变量读取；.env.example 为占位符；Git 索引扫描无真实 Key"],
            [".env 未入库，仓库有 .env.example", "✓", "git check-ignore -v .env → .gitignore:2:.env；git ls-files 仅见 .env.example"],
            ["日志与报错不打印密钥、手机号、身份证号", "✓", "src/utils/redaction.py；test_redact_sensitive_patterns；test_provider_does_not_retry_401_and_redacts_body；test_failure_midway…"],
            ["只采集完成功能所必需的用户数据", "✓", "默认只读元数据；文本片段需 --include-snippets 或 ORGANIZER_SHARE_SNIPPETS=true，最多 200 字符"],
            ["演示数据已脱敏，不含真实个人信息", "✓", "scripts/make_demo_workspace.py 生成合成文件；票据/成绩标注“示例”"],
            ["调用第三方接口前已告知数据流向", "✓", "src/main.py 在 --online 请求前向 stderr 打印数据流向；README 与 docs/security_review.md 说明"],
        ],
        [4.7, 1.1, 10.8],
        font_size=8.4,
        center_cols={1},
    )

    add_heading(doc, "4.3 依赖许可证与合规", 2)
    add_table(
        doc,
        ["依赖 / 资源", "版本", "许可证", "分发要求", "与本项目是否兼容"],
        [
            ["PyYAML", "6.0.4", "MIT", "保留版权与许可文本", "兼容"],
            ["python-dotenv", "1.2.4", "BSD-3-Clause", "保留版权与许可文本", "兼容"],
            ["rich", "15.0.0", "MIT", "保留版权与许可文本", "兼容"],
            ["markdown-it-py", "4.2.0", "MIT", "保留版权与许可文本", "兼容"],
            ["mdurl", "0.1.2", "MIT", "保留版权与许可文本", "兼容"],
            ["Pygments", "2.21.0", "BSD-2-Clause", "保留版权与许可文本", "兼容"],
            ["colorama", "0.4.6", "BSD-3-Clause", "保留版权与许可文本", "兼容"],
            ["pytest（开发）", "9.2.0", "MIT", "保留版权与许可文本", "兼容"],
            ["pytest-cov（开发）", "7.1.0", "MIT", "保留版权与许可文本", "兼容"],
            ["coverage（开发）", "7.17.4", "Apache-2.0", "保留 NOTICE/许可文本", "兼容（未修改源码）"],
            ["pluggy（开发）", "1.7.0", "MIT", "保留版权与许可文本", "兼容"],
            ["iniconfig（开发）", "2.3.1", "MIT", "保留版权与许可文本", "兼容"],
            ["packaging（开发）", "26.3", "Apache-2.0 OR BSD-2-Clause", "保留版权与许可文本", "兼容"],
            ["Pillow（文档图）", "11.3.0", "MIT-CMU", "保留版权与许可文本", "兼容"],
        ],
        [3.6, 1.6, 3.2, 4.5, 3.7],
        font_size=8.0,
        header_size=8.2,
        center_cols={1, 4},
    )
    add_para(doc, "核查来源：importlib.metadata 包元数据与 PyPI 项目页；未发现 GPL/AGPL 依赖；全部依赖与 MIT 分发兼容。智谱 BigModel 为外部服务，不随项目分发，在线调用受服务条款约束。", size=9, color=GRAY)
    add_para(doc, "审查结论：① 幻觉核查抽查 5 条，5 条初稿说法被实测/审查推翻并修正；② 密钥与隐私 6 项全部通过；③ 许可证核对 14 个依赖（7 个运行时/平台相关 + 7 个开发/文档相关），全部兼容。结论：☑ 可直接交付。", size=9.6, bold=True, color=DARK)
    doc.add_page_break()

    # 五、用户手册
    add_heading(doc, "五、用户手册", 1)
    add_para(doc, "本手册面向不会写代码的用户：按顺序复制命令即可完成从安装到第一次整理；所有截图中的命令与 README 一致。", size=10)

    add_heading(doc, "5.1 环境与安装", 2)
    add_table(
        doc,
        ["步骤", "操作", "预期看到什么"],
        [
            ["1. 检查 Python", "打开 PowerShell，执行 `python --version`；要求 Python 3.10+。", "显示 Python 3.10.x 或更高版本。"],
            ["2. 创建并激活虚拟环境", "`python -m venv .venv`；`.\.venv\Scripts\Activate.ps1`（macOS/Linux 用 source .venv/bin/activate）。", "命令提示符前出现 (.venv)。"],
            ["3. 安装运行依赖", "`python -m pip install -r requirements.txt`。", "显示 Successfully installed 或 Requirement already satisfied。"],
            ["4. 配置可选模型 Key", "`Copy-Item .env.example .env`；编辑 .env 填入 ZHIPU_API_KEY。Key 申请入口：https://open.bigmodel.cn/ 。没有网络或 Key 可跳过，使用离线规则模式。", ".env 存在；仓库内只有 .env.example 占位符。"],
            ["5. （开发/报告用）安装测试依赖", "`python -m pip install -r requirements-dev.txt`。", "pytest、pytest-cov 等安装完成。"],
        ],
        [3.0, 8.3, 5.3],
        font_size=8.5,
    )

    add_heading(doc, "5.2 首次运行", 2)
    add_code_block(
        doc,
        'python -m src.main scan --workspace demo/sample_workspace\n'
        'python -m src.main plan --workspace demo/sample_workspace --instruction "按项目资料、票据、图片、学习资料、表格、压缩包、待确认整理到 organized；无法确认的文件放入待确认并降低置信度。"\n'
        'python -m src.main execute --workspace demo/sample_workspace --plan demo/sample_workspace/.organizer/plans/<plan-id>.json\n'
        'python -m src.main execute --workspace demo/sample_workspace --plan demo/sample_workspace/.organizer/plans/<plan-id>.json --apply\n'
        'python -m src.main undo --workspace demo/sample_workspace --apply',
        size=8.2,
    )
    add_para(doc, "预期看到：第一条命令输出“工作区扫描结果”表格和“未改动文件”；第二条保存 plan-*.json 并显示“尚未移动任何文件”；第三条出现“执行预览（dry-run，不移动文件）”；加 --apply 时会再次预览并要求输入 y 确认（自动化可加 --yes）；undo 显示恢复结果。首次运行截图见 5.5 与 docs/screenshots/。", size=9.6)

    add_heading(doc, "5.3 功能说明", 2)
    add_table(
        doc,
        ["功能", "操作步骤", "预期结果", "出错时怎么办"],
        [
            ["scan 扫描", "执行 `python -m src.main scan --workspace <目录>`。", "列出相对路径、扩展名、大小、修改时间；只读，不改动文件。", "目录不存在/超过 max_files：缩小目录或调整 config/rules.yaml 的 max_files。"],
            ["plan 规划", "离线：`plan --workspace <目录> --instruction \"...\"`；在线加 `--online`；需要内容片段加 `--include-snippets`。", "生成 plan-*.json 和预览表（动作、目标、置信度、理由）；不移动文件。", "无 Key/网络：自动回退本地规则并在 warnings 中提示；需要在线时先检查 .env 与网络。"],
            ["execute 执行", "先不带 --apply 预览；确认后追加 `--apply`，交互输入 y；自动化可用 `--yes`。", "dry-run 无改动；apply 移动文件并写事务，状态 completed 或 completed_with_errors。", "遇到文件占用/缺失：关闭占用程序后重试；已成功部分可执行 undo，失败项记录在事务日志。"],
            ["undo / history", "`undo --workspace <目录>` 预览；`undo --apply` 恢复；`history` 查看事务。", "逆序恢复文件，清理空目标目录；原路径被占用时拒绝覆盖并允许释放后重试。", "undo conflict：先移走/重命名占用原路径的文件，再重跑 undo --apply。"],
            ["配置自定义规则", "编辑 config/rules.yaml 的分类 extensions/keywords、target_root、max_files、置信度阈值。", "下一次 scan/plan 使用新规则；无需改代码。", "YAML 格式错误会在启动时提示 ConfigError；恢复默认规则或按提示修正。"],
        ],
        [2.7, 5.0, 4.5, 4.4],
        font_size=8.2,
    )

    add_heading(doc, "5.4 常见问题", 2)
    add_table(
        doc,
        ["现象", "原因", "处理办法"],
        [
            ["提示未配置 ZHIPU_API_KEY", "没有 .env 或 Key 为空", "复制 .env.example 为 .env 并填入 Key；或去掉 --online 使用离线规则。"],
            ["在线规划回退到本地规则", "超时、429/5xx 或网络不可达", "查看 warnings 中的脱敏错误；稍后重试；离线规则仍可完成整理。"],
            ["模型分类与预期不同", "模型输出不确定或文件名歧义", "看预览表中的理由与置信度；修改指令更明确；必要时手工编辑计划 JSON 后重新预览（校验会拦截非法路径）。"],
            ["移动失败 PermissionError/文件占用", "文件被其他程序打开或权限不足", "关闭占用程序；重新运行 execute；已成功项可先 undo 或按事务记录处理。"],
            ["undo 显示冲突/部分撤销", "原路径被新文件占用", "移走冲突文件后再次执行 undo --apply；程序不会覆盖任何现有文件。"],
            ["样例目录为何看起来很整齐？真实文件效果如何？", "演示目录是脚本生成的合成样例，文件名和初始目录含分类提示，只用于验证流程与复现测试，不代表真实准确率。", "换成自己的目录先 scan + plan 看预览；照片/扫描件和无意义文件名目前没有 OCR，可先调规则或人工重命名后再整理。"],
        ],
        [4.0, 4.8, 7.8],
        font_size=8.5,
    )

    add_heading(doc, "5.5 截图", 2)
    screenshots = [
        ("截图 1　安装", DOCS / "screenshots" / "01_install.png", "按 README 执行 python -m pip install -r requirements.txt，终端显示依赖已满足。"),
        ("截图 2　首次运行", DOCS / "screenshots" / "02_first_run.png", "按 README 执行 scan，输出 13 个待整理文件并提示未改动文件。"),
        ("截图 3　核心功能", DOCS / "screenshots" / "03_core_plan.png", "按 README 执行 plan --online，输出数据流向、整理计划、置信度与理由，提示尚未移动文件。"),
        ("截图 4　测试结果", DOCS / "screenshots" / "04_tests.png", "执行 pytest --cov=src --cov-branch --cov-report=term-missing，显示覆盖率表与 119 passed。"),
    ]
    for label, image_path, caption in screenshots:
        add_para(
            doc,
            label,
            size=9.5,
            bold=True,
            color=DARK,
            space_before=5,
            space_after=2,
            keep_with_next=True,
        )
        add_image(doc, image_path, 16.2, caption)
    doc.add_page_break()

    # 六、README 与仓库文件
    add_heading(doc, "六、README 与仓库文件", 1)
    add_para(doc, "对应提交物：README.md / LICENSE / THIRD_PARTY_NOTICES.md / .env.example。以下为仓库中实际文件全文（与仓库一致）。", size=10)

    add_heading(doc, "6.1 README.md 全文", 2)
    add_code_block(doc, readme, size=7.7)
    doc.add_page_break()
    add_heading(doc, "6.2 LICENSE 全文", 2)
    add_code_block(doc, license_text, size=8.3)
    add_heading(doc, "6.3 THIRD_PARTY_NOTICES.md 全文", 2)
    add_code_block(doc, notices, size=7.7)
    add_heading(doc, "6.4 .env.example 全文", 2)
    add_code_block(doc, env_example, size=8.3)
    add_para(doc, "密钥检查：仓库只保留 .env.example 占位符；.env 被 .gitignore 排除；报告生成前执行过 git check-ignore 与 Git 索引扫描，真实 Key 未进入提交历史。", size=9.4, color=GRAY)
    doc.add_page_break()

    # 七、测试记录
    add_heading(doc, "七、测试记录", 1)
    add_heading(doc, "7.1 测试用例清单", 2)
    add_table(
        doc,
        ["用例编号", "被测功能", "输入", "预期结果", "实际结果", "是否通过"],
        [
            ["TC-01", "扫描过滤", "含隐藏文件、.git、.env.local、Thumbs.db、organized/与普通文件的合成目录", "只返回普通文件；隐藏与保护项不进计划", "8 个文件，跳过计数≥4", "通过"],
            ["TC-02", "混合规划护栏", "模型将 zip 误判为项目资料、将未知文件置为待确认", "唯一扩展名规则修正 zip；待确认置信度≤0.4", "修正生效，置信度 0.40", "通过"],
            ["TC-03", "计划安全校验（异常）", "计划被改为 ../evil.txt、目标越界、重复 source、受保护 .env", "抛出 ValidationError，不进入执行", "全部被拦截", "通过"],
            ["TC-04", "dry-run", "正常计划 apply=False", "文件快照不变，不写事务", "快照一致、无事务", "通过"],
            ["TC-05", "执行与审计", "执行 7 个移动+1 个跳过", "移动成功并写入事务，状态 completed", "7 移动/1 跳过/0 失败", "通过"],
            ["TC-06", "幂等重跑", "同一计划第二次执行", "moved=0，already_done，不新增事务", "符合预期", "通过"],
            ["TC-07", "同名冲突（边界）", "目标位置已有同名文件", "不覆盖，新文件变为“名称 (1).扩展名”", "已有内容保持", "通过"],
            ["TC-08", "接口超时/HTTP 错误（异常）", "首次 HTTP 500 后成功；HTTP 401；网络错误连续失败", "500/网络错误有限重试；401 不重试；错误体手机号脱敏", "重试次数、异常与脱敏符合", "通过"],
            ["TC-09", "缺失源文件（异常）", "计划后删除源文件且目标不存在", "预览 missing；状态 completed_with_errors", "失败计数 1", "通过"],
            ["TC-10", "撤销与冲突重试", "执行后撤销；源路径出现冲突文件", "首次恢复；冲突拒绝覆盖并可重试", "partial→undone 符合", "通过"],
        ],
        [1.3, 2.5, 5.1, 4.0, 2.4, 1.1],
        font_size=7.7,
        header_size=8.0,
        center_cols={0, 5},
    )
    add_para(doc, "完整 13 条节选用例见 docs/test_report.md；全部自动化用例共 119 项，覆盖正常、边界与异常路径。所有用例均使用 tmp_path 或合成数据，验证代码行为与边界条件，不构成真实目录分类准确率指标。", size=9, color=GRAY)

    add_heading(doc, "7.2 覆盖率记录", 2)
    add_table(
        doc,
        ["模块 / 文件", "语句覆盖率", "分支覆盖率", "未覆盖部分及原因"],
        [
            ["src/config.py", "96.6%", "94.2%", "少量非法环境变量组合未穷举"],
            ["src/core/scanner.py", "84.2%", "89.3%", "真实不可读文件/权限异常在 Windows 不易稳定复现"],
            ["src/core/rules.py", "97.9%", "95.0%", "后备分类的一个分支"],
            ["src/core/planner.py", "97.0%", "97.2%", "极端模型备注截断分支"],
            ["src/core/plan_validator.py", "92.8%", "87.1%", "部分手工篡改计划的次级分支"],
            ["src/core/executor.py", "82.4%", "75.0%", "EXDEV 跨卷回退、执行后并发改名等难构造路径"],
            ["src/core/transaction.py", "94.3%", "80.8%", "损坏事务文件的部分字段组合"],
            ["src/core/undo.py", "80.7%", "77.5%", "极端运行期文件类型变化分支"],
            ["src/llm/zhipu.py", "94.5%", "77.8%", "多种 HTTP 状态组合的成功重试分支"],
            ["src/tools/registry.py", "97.8%", "94.4%", "一个非法 item 类型分支"],
            ["src/main.py", "80.2%", "67.3%", "Rich 表格展示与人工确认异常分支"],
            ["src/utils/paths.py", "93.5%", "88.9%", "符号链接与保留名的部分平台分支"],
            ["src/utils/redaction.py", "100.0%", "100.0%", "—"],
            ["合计（TOTAL）", "90.2%", "84.7%", "核心路径已覆盖；未覆盖分支已在风险中说明"],
        ],
        [4.2, 2.3, 2.3, 7.8],
        font_size=8.0,
        header_size=8.2,
        center_cols={1, 2},
    )
    add_para(doc, "覆盖率命令：python -m pytest --cov=src --cov-branch --cov-report=term-missing --cov-report=html；本次运行 119 passed，约 8.8 秒；另在全新 .venv 中按锁定版本复跑 119 passed（6.57 秒）。", size=9, color=GRAY)

    add_heading(doc, "7.3 运行证据", 2)
    add_code_block(doc, test_output, size=7.0)
    add_image(doc, DOCS / "screenshots" / "04_tests.png", 16.2, "图 7-1 pytest 覆盖率与 119 passed 的终端截图")
    doc.add_page_break()

    # 八、演示视频脚本
    add_heading(doc, "八、演示视频脚本", 1)
    add_para(doc, "成片：demo/演示视频.mp4；1920×1132、H.264/yuv420p、15 fps、总时长 2 分 03 秒，共 5 段。视频为无声真实终端录屏，由学生本人按脚本现场讲解/朗读，不使用 AI 配音；每段包含片头卡和真实命令输出。", size=10)
    add_heading(doc, "8.1 五段脚本", 2)
    add_table(
        doc,
        ["段落", "要展示什么", "画面要点", "时长"],
        [
            ["第 1 段（0:00–0:17）", "问题与用户", "片头卡 → scan 命令 → 13 个待整理文件表格 → 提示未改动文件", "17 秒"],
            ["第 2 段（0:17–0:42）", "主流程完整跑一遍", "片头卡 → plan --online（数据流向、计划表）→ execute 预览 → apply 结果（11 移动/2 跳过/0 失败）", "25 秒"],
            ["第 3 段（0:42–1:14）", "异常或边界情况", "片头卡 → 同计划重跑显示已执行/无可执行 → undo 恢复 11 项，状态 undone", "32 秒"],
            ["第 4 段（1:14–1:41）", "AI 参与：真实 Function Calling", "片头卡 → python scripts/demo_ai_trace.py → 真实调用智谱；显示元数据发送、submit_organization_plan 工具调用、13 个分类项、规则校验后的代表性结果与 11 移动/2 跳过", "27 秒"],
            ["第 5 段（1:41–2:03）", "测试与运行结果", "片头卡 → pytest -q 显示 119 passed → 总结屏列出语句覆盖率 90.2%、分支 84.7% 与异常路径清单", "22 秒"],
        ],
        [3.2, 3.8, 7.5, 2.1],
        font_size=8.4,
        center_cols={0, 3},
    )

    add_heading(doc, "8.2 旁白稿（每段三句，每段不超过 50 字，学生本人朗读）", 2)
    add_table(
        doc,
        ["段落", "第 1 句", "第 2 句", "第 3 句"],
        [
            ["第 1 段", "用于安全整理本地文件，先预览再执行。", "真实运行，五段均不超2分钟。", "演示为合成样例，换真实目录即可整理。"],
            ["第 2 段", "生成计划并预览，确认后才执行。", "本次移动11个，跳过2个无法确认文件。", "全程零失败，执行前不移动文件。"],
            ["第 3 段", "同一计划重跑不会重复搬运。", "撤销后11个文件按逆序恢复。", "事务状态变为已撤销，说明操作可逆。"],
            ["第 4 段", "模型只提交分类建议，不直接改文件。", "本地校验参数，并用规则修正误分类。", "计划移动11个、跳过2个。"],
            ["第 5 段", "119项测试全部通过。", "语句覆盖率90.2%，分支84.7%。", "含超时、路径穿越、冲突恢复等异常用例。"],
        ],
        [1.4, 5.2, 5.0, 4.9],
        font_size=8.4,
        center_cols={0},
    )
    add_para(doc, "若答辩时间允许，可在第 1 段画面停留时口头补充：本工具用于把下载目录、课程资料、项目资料等杂乱文件夹按规则和模型建议分类，先预览、再执行、出错可撤销；演示文件是脚本生成的合成样例，文件名带类别提示，把 --workspace 换成真实目录后，整理的就是你指定的工作区文件。", size=8.8, color=GRAY)

    add_heading(doc, "8.3 拍摄前检查与成片信息", 2)
    add_bullets(
        doc,
        [
            "已关闭无关窗口，终端字号清晰，命令与 README 保持一致；五段分别检查画面与时长，每段不超过 2 分钟。",
            "视频仅包含合成演示数据，无 API Key、手机号、身份证号或真实个人信息。",
            "成片分辨率 1920×1132（高于 720p），总时长 2 分 03 秒；视频为无声真实终端录屏，由学生本人按 demo/演示脚本.md 现场讲解/朗读，不使用 AI 配音。",
            "视频允许剪掉等待与报错重试；第 2 段和第 4 段剪去了模型等待时间，未拼接他人项目画面。",
        ],
        size=9.6,
    )
    doc.add_page_break()

    # 九、提交前自查
    add_heading(doc, "九、提交前自查", 1)
    checks = [
        ["1", "压缩包命名符合「学号_姓名_项目名.zip」，仓库链接可访问", "✓ 269092005_吴小芸_本地文件智能整理Agent工具.zip；仓库已推送"],
        ["2", "README 中的安装与运行命令在干净环境可执行", "✓ 按 README 在 Python 3.11.9 环境逐条执行；命令见 5.1/5.2"],
        ["3", "8 项提交物齐全，本模板各节无空缺、无遗留方括号提示", "✓ 压缩包/仓库/README/LICENSE/THIRD_PARTY/.env.example/tests/演示视频/报告齐备"],
        ["4", "选题报告不超过 2 页，三个问题都有具体答案", "✓ 单独提交选题报告，三个问题均为具体回答"],
        ["5", "每个 P0 用户故事至少一条可执行的验收标准", "✓ US-01～US-04 各有自动测试对应"],
        ["6", "测试可一键运行，含至少 3 条异常路径用例", "✓ 119 项；含路径篡改、接口超时/401、缺失源文件、格式错误、权限锁"],
        ["7", "覆盖率已生成，数字与第七节填写的一致", "✓ 90.2% 语句 / 84.7% 分支，与 docs/test_output.txt 一致"],
        ["8", "AI 使用记录不少于 10 条，与提交记录能对上", "✓ 14 条；前 8 条对应连续功能提交，后 6 条对应测试/合规/文档/演示/打包"],
        ["9", "可信度审查三项结论齐全，错误项已修正", "✓ 5 条幻觉核查、6 项隐私检查、14 个依赖许可证全部完成"],
        ["10", "仓库无硬编码密钥，.env 未入库，有 .env.example", "✓ gitignore 与 Git 索引扫描已核对；仓库仅 .env.example 占位符"],
        ["11", "LICENSE 与 THIRD_PARTY_NOTICES.md 已补齐", "✓ 根目录两个文件完整；报告 6.2/6.3 粘贴全文"],
        ["12", "用户手册能让非开发者照做，无需读代码", "✓ 5.1–5.4 给出复制即用命令、预期输出与出错处理"],
        ["13", "演示视频为真实运行，3–5 段，画面无敏感信息", "✓ 5 段、2:03、1920×1132、无声真实终端录屏（学生本人讲解）；仅合成数据"],
        ["14", "答辩材料与视频内容一致，现场可离线演示", "✓ 报告/脚本/视频一致；无 Key 时用离线规则完成 scan/plan/execute/undo"],
        ["15", "文中提到的代码文件路径在仓库中真实存在", "✓ 已逐项核对 src/、tests/、docs/、demo/、scripts/ 路径"],
    ]
    add_table(doc, ["#", "检查项", "核对结果 / 证据"], checks, [0.7, 8.8, 7.1], font_size=8.2, header_size=8.5, center_cols={0})
    add_para(doc, "自查结论：15 项全部通过；报告、仓库、测试、演示视频与压缩包内容一致，可提交。", size=10.5, bold=True, color=DARK, space_before=6)
    doc.save(REPORT_PATH)
    print(f"Report saved: {REPORT_PATH}")


def build_topic_report() -> None:
    """生成不超过 2 页的选题报告：项目基本信息、三个问题和边界。"""
    doc = new_document("《AI协同软件开发技术》期末项目选题报告｜吴小芸 269092005")
    add_para(doc, "武汉商学院《AI协同软件开发技术》", size=12, bold=True, color=GRAY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2, font="黑体")
    add_para(doc, "期末项目选题报告", size=20, bold=True, color=DARK, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=7, font="黑体")
    add_para(doc, "学号：269092005　姓名：吴小芸　班级：26软工（专升本）　日期：2026-12-23", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, color=GRAY, space_after=6)

    add_table(
        doc,
        ["项目", "内容"],
        [
            ["项目名称", "本地文件智能整理 Agent 工具"],
            ["一句话价值", "给需要整理本地资料的在校学生和小型项目成员，提供一个先预览、再执行、可审计、可撤销的助手。"],
            ["真实用户", "需要整理下载目录、课程资料和项目工作区的在校学生与小型项目成员。"],
            ["技术栈", "Python 3.10+；PyYAML；python-dotenv；Rich；urllib；智谱 glm-4-flash（可选）；pytest。"],
            ["核心功能数", "5 项：扫描与规则配置；意图解析与混合分类；计划预览与人工确认；安全执行/冲突/审计；撤销回滚与幂等。"],
        ],
        [2.9, 13.2],
        font_size=8.4,
        center_cols={0},
    )

    add_para(doc, "一、三个必答问题", size=11, bold=True, color=DARK, space_before=2, space_after=2, font="黑体")
    add_table(
        doc,
        ["问题", "具体回答"],
        [
            ["① 谁会用？", "需要整理下载目录、课程资料和项目资料的大学生或小型项目成员；本人也是目标用户。"],
            ["② 不用会怎样？", "手工分类费时且易放错；普通脚本没有预览、冲突处理和回滚，可能覆盖文件；直接让模型操作文件有越界和不可逆风险。"],
            ["③ 数据从哪来？", "输入是用户指定的本地工作区文件，默认只读取文件名、扩展名、大小和修改时间等元数据。在线模式需显式 --online，默认只发元数据与规则提示，文本片段需显式开启；演示数据全部合成，不含真实个人信息，项目没有遥测上传。"],
        ],
        [2.8, 13.3],
        font_size=8.4,
        center_cols={0},
    )

    add_para(doc, "二、选题自检与课程能力落点", size=11, bold=True, color=DARK, space_before=2, space_after=2, font="黑体")
    add_para(doc, "选题自检三问：一个人能做完（5 个模块、三周、已拆成独立单元测试）？真实用户愿意用（整理下载/课程/项目目录的高频需求）？三周内能交付（核心闭环已实现并通过 119 项测试）？三个答案均为“是”。", size=9.2)
    add_table(
        doc,
        ["课程能力", "落点"],
        [
            ["Prompt 工程", "系统提示约束不可信文件名；规则提示+模型决策+唯一扩展名硬约束；三套 Prompt 模板。"],
            ["需求分析与建模", "用户故事 P0–P2、Given–When–Then 验收、范围与风险表；模型只提交计划，不直接操作文件。"],
            ["工程化与配置化", "config/core/tools/llm/utils 分层；Provider 协议；YAML 规则与 .env 配置。"],
            ["测试与异常处理", "119 项 pytest；覆盖路径穿越、缺失源文件、接口超时/401、文件占用、撤销冲突。"],
            ["Git / 安全合规 / API", "分阶段提交；.env 与真实 Key 不入库；路径与符号链接拦截、脱敏；智谱 Function Calling。"],
        ],
        [3.0, 13.1],
        font_size=8.0,
        header_size=8.2,
        center_cols={0},
    )

    add_para(doc, "三、范围界定（本期必做 / 明确不做）", size=11, bold=True, color=DARK, space_before=2, space_after=2, font="黑体")
    add_table(
        doc,
        ["本期必做", "明确不做"],
        [
            ["扫描、隐藏/保护过滤、YAML 规则与置信度阈值", "Web 前端、登录、多用户与云同步"],
            ["离线规则 + 在线 Function Calling 混合规划", "全文上传、OCR、语义搜索问答"],
            ["计划 JSON、dry-run、人工确认、路径安全校验", "永久删除、压缩解压、远程文件系统"],
            ["不覆盖执行、事务日志、撤销与幂等", "模型微调、多人权限与移动端应用"],
        ],
        [8.0, 8.1],
        font_size=8.0,
    )
    add_para(doc, "结论：选题真实、边界清晰、风险可控，满足“一个人、三周、可交付”的选题自检要求。", size=9.2, bold=True, color=DARK, space_before=2)
    doc.save(TOPIC_PATH)
    print(f"Topic report saved: {TOPIC_PATH}")


def main() -> None:
    build_main_report()
    build_topic_report()


if __name__ == "__main__":
    main()
