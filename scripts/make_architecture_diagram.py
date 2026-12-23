"""生成用于报告与答辩的架构图 PNG（1600x1050）。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "architecture.png"
FONT_PATH = r"C:\Windows\Fonts\msyh.ttc"
BOLD_PATH = r"C:\Windows\Fonts\msyhbd.ttc"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(BOLD_PATH if bold else FONT_PATH, size)


def box(draw, xy, title, subtitle, fill, outline):
    draw.rounded_rectangle(xy, radius=16, fill=fill, outline=outline, width=3)
    x1, y1, x2, y2 = xy
    cx = (x1 + x2) / 2
    draw.text((cx, y1 + 22), title, font=font(25, True), fill="#10233f", anchor="ma")
    if subtitle:
        draw.multiline_text(
            (cx, y1 + 65),
            subtitle,
            font=font(18),
            fill="#334155",
            anchor="ma",
            align="center",
            spacing=6,
        )


def arrow(draw, points, color="#2563eb", dashed=False, label=None, label_pos=None):
    *path, end = points
    all_points = [*path, end]
    for start, finish in zip(all_points, all_points[1:]):
        sx, sy = start
        ex, ey = finish
        if dashed:
            segments = 22
            for i in range(0, segments, 2):
                x1 = sx + (ex - sx) * i / segments
                y1 = sy + (ey - sy) * i / segments
                x2 = sx + (ex - sx) * (i + 1) / segments
                y2 = sy + (ey - sy) * (i + 1) / segments
                draw.line((x1, y1, x2, y2), fill=color, width=4)
        else:
            draw.line((sx, sy, ex, ey), fill=color, width=4)
    sx, sy = path[-1]
    ex, ey = end
    # 箭头头部画在最后一段线的终点。
    head = 14
    if abs(ex - sx) >= abs(ey - sy):
        direction = 1 if ex > sx else -1
        draw.polygon(
            [(ex, ey), (ex - direction * head, ey - head * 0.55), (ex - direction * head, ey + head * 0.55)],
            fill=color,
        )
    else:
        direction = 1 if ey > sy else -1
        draw.polygon(
            [(ex, ey), (ex - head * 0.55, ey - direction * head), (ex + head * 0.55, ey - direction * head)],
            fill=color,
        )
    if label and label_pos:
        lx, ly = label_pos
        bbox = draw.textbbox((lx, ly), label, font=font(17), anchor="mm")
        draw.rounded_rectangle((bbox[0] - 8, bbox[1] - 4, bbox[2] + 8, bbox[3] + 4), radius=6, fill="#ffffff")
        draw.text((lx, ly), label, font=font(17), fill=color, anchor="mm")


def main() -> None:
    width, height = 1600, 1050
    image = Image.new("RGB", (width, height), "#f8fafc")
    draw = ImageDraw.Draw(image)

    draw.text((width / 2, 30), "本地文件智能整理 Agent 架构", font=font(42, True), fill="#0f172a", anchor="ma")
    draw.text(
        (width / 2, 88),
        "模型只生成计划，本地校验与执行文件操作；默认 dry-run，全程可审计、可撤销",
        font=font(22),
        fill="#475569",
        anchor="ma",
    )

    # 三层背景
    draw.rounded_rectangle((50, 140, 1550, 300), radius=24, fill="#eef4ff", outline="#bfdbfe", width=2)
    draw.rounded_rectangle((50, 360, 1550, 690), radius=24, fill="#effaf4", outline="#bbf7d0", width=2)
    draw.rounded_rectangle((50, 790, 1550, 995), radius=24, fill="#fff7ed", outline="#fed7aa", width=2)
    draw.text((75, 154), "① 用户入口（Python CLI）", font=font(24, True), fill="#1d4ed8")
    draw.text((75, 374), "② 核心处理（本地、可单测）", font=font(24, True), fill="#047857")
    draw.text((75, 803), "③ 外部依赖与存储", font=font(24, True), fill="#c2410c")

    # 顶层
    box(draw, (110, 195, 540, 285), "CLI 入口", "scan / plan / execute / undo / history", "#dbeafe", "#60a5fa")
    box(draw, (660, 195, 1110, 285), "Agent 编排器", "参数校验 → 预览 → 人工确认 → 本地工具", "#dbeafe", "#60a5fa")
    box(draw, (1220, 195, 1500, 285), "输出与提示", "Rich 表格 / JSON\n数据流向说明（stderr）", "#dbeafe", "#60a5fa")

    # 核心层
    box(draw, (70, 430, 330, 635), "Scanner + Rules", "元数据扫描\n隐藏/保护/链接过滤\n关键词+扩展名评分", "#dcfce7", "#34d399")
    box(draw, (400, 430, 710, 635), "AgentPlanner", "Prompt + Function Calling\n模型/规则混合与兜底\n唯一扩展名硬约束", "#dcfce7", "#34d399")
    box(draw, (780, 430, 1090, 635), "PlanValidator", "JSON 结构校验\n路径穿越与目标结构拦截\n不覆盖/重名序号", "#dcfce7", "#34d399")
    box(draw, (1160, 430, 1530, 635), "Executor + Undo", "dry-run / apply\n每步事务日志\n逆序恢复与冲突重试", "#dcfce7", "#34d399")

    # 外部层
    box(draw, (70, 845, 330, 970), "工作区文件系统", "只读元数据；执行时移动\n撤销时恢复；不永久删除", "#ffedd5", "#fb923c")
    box(draw, (400, 845, 710, 970), "智谱 BigModel", "仅在线且显式 --online\n默认只发元数据；片段需显式开启", "#ffedd5", "#fb923c")
    box(draw, (780, 845, 1530, 970), ".organizer 运行状态", "plans/<plan-id>.json：可审查、可重放的计划\n"
        "transactions/<txn-id>.json：pending / done / failed / undone 状态持久化", "#ffedd5", "#fb923c")

    # 顶层到核心层
    arrow(
        draw,
        [(300, 285), (300, 328), (1330, 328), (1330, 360)],
        color="#2563eb",
        label="命令分发（本地调用）",
        label_pos=(820, 316),
    )
    # 核心横向主流程
    arrow(draw, [(330, 535), (400, 535)], color="#059669", label="文件清单", label_pos=(365, 505))
    arrow(draw, [(710, 535), (780, 535)], color="#059669", label="计划草稿", label_pos=(745, 505))
    arrow(draw, [(1090, 535), (1160, 535)], color="#059669", label="校验通过", label_pos=(1125, 505))

    # 核心到外部
    arrow(draw, [(160, 635), (160, 792)], color="#c2410c", label="读取元数据", label_pos=(160, 750))
    arrow(
        draw,
        [(555, 635), (555, 792)],
        color="#dc2626",
        dashed=True,
        label="可选 tool_call",
        label_pos=(555, 760),
    )
    arrow(draw, [(935, 635), (935, 792)], color="#c2410c", label="保存计划", label_pos=(935, 745))
    arrow(draw, [(1435, 635), (1435, 792)], color="#c2410c", label="写事务日志", label_pos=(1435, 745))
    arrow(
        draw,
        [(1235, 635), (1235, 720), (250, 720), (250, 792)],
        color="#c2410c",
        label="移动 / 撤销恢复",
        label_pos=(730, 720),
    )

    draw.text(
        (width / 2, 1016),
        "安全边界：模型没有文件写入工具；所有路径必须位于工作区内；默认 dry-run，实际执行需 --apply 确认。",
        font=font(20),
        fill="#475569",
        anchor="ma",
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUT)
    print(f"Architecture diagram saved: {OUT}")


if __name__ == "__main__":
    main()
