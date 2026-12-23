"""生成演示视频 5 个段落的片头卡片。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "demo" / "segments"
W, H = 1920, 1132
FONT = r"C:\Windows\Fonts\msyh.ttc"
BOLD = r"C:\Windows\Fonts\msyhbd.ttc"

SEGMENTS = [
    ("第 1 段｜问题与用户", "工作区混放 13 个待整理文件：先只读扫描，不移动任何东西"),
    ("第 2 段｜主流程", "在线 Function Calling 生成计划 → dry-run 预览 → 确认执行"),
    ("第 3 段｜异常与边界", "重复执行保持幂等；撤销恢复 11 个文件，冲突不覆盖"),
    ("第 4 段｜AI 参与", "受约束工具调用、参数解析、超时重试与脱敏"),
    ("第 5 段｜测试与结果", "119 项自动化测试通过；语句覆盖率 90.2%，分支覆盖率 84.7%"),
]


def gradient() -> Image.Image:
    image = Image.new("RGB", (W, H))
    pixels = image.load()
    for y in range(H):
        for x in range(W):
            t = (x / W * 0.55 + y / H * 0.45)
            pixels[x, y] = (
                int(9 + 10 * t),
                int(20 + 28 * t),
                int(38 + 48 * t),
            )
    return image


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for index, (title, subtitle) in enumerate(SEGMENTS, start=1):
        image = gradient()
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((90, 90, 1830, 1043), radius=32, outline=(56, 189, 248), width=4)
        draw.text((140, 210), "AI 协同软件开发技术 · 期末项目演示", font=ImageFont.truetype(FONT, 38), fill=(148, 197, 255))
        draw.text((140, 380), title, font=ImageFont.truetype(BOLD, 92), fill=(248, 250, 252))
        draw.text((144, 545), subtitle, font=ImageFont.truetype(FONT, 42), fill=(203, 213, 225))
        draw.line((144, 680, 1100, 680), fill=(56, 189, 248), width=4)
        draw.text((144, 720), "Python 3.10+ · 本地文件智能整理 Agent 工具 · 吴小芸 269092005", font=ImageFont.truetype(FONT, 32), fill=(148, 163, 184))
        path = OUT_DIR / f"title{index}.png"
        image.save(path)
        print(f"Title card saved: {path}")


if __name__ == "__main__":
    main()
