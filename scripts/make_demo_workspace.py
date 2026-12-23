"""生成完全合成、可重复创建的演示工作区。"""

from __future__ import annotations

import shutil
import struct
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo" / "sample_workspace"


def _png(width: int, height: int, start: tuple[int, int, int], end: tuple[int, int, int]) -> bytes:
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            t = x / max(1, width - 1)
            rows.extend(int(start[i] * (1 - t) + end[i] * t) for i in range(3))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(
            ">I", zlib.crc32(tag + data) & 0xFFFFFFFF
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )


def build() -> None:
    if DEMO.exists():
        shutil.rmtree(DEMO)
    (DEMO / "项目资料").mkdir(parents=True)
    (DEMO / "票据").mkdir()
    (DEMO / "图片").mkdir()
    (DEMO / "学习资料").mkdir()
    (DEMO / "待确认").mkdir()

    (DEMO / "项目资料" / "需求说明_v2.md").write_text(
        "# 本地文件整理 Agent 需求说明\n\n- 目标：先预览、再执行、可撤销。\n",
        encoding="utf-8",
    )
    (DEMO / "项目资料" / "项目例会纪要_2026-11-18.txt").write_text(
        "会议主题：项目里程碑评审\n结论：补充回滚测试与异常路径测试。\n",
        encoding="utf-8",
    )
    (DEMO / "项目资料" / "api接口草案.md").write_text(
        "# API 接口草案\n\nPOST /plan 生成计划；POST /execute 执行计划。\n",
        encoding="utf-8",
    )
    (DEMO / "票据" / "报销单_示例_2026-11.txt").write_text(
        "报销单（合成演示数据）\n金额：128.00 元\n用途：交通费\n",
        encoding="utf-8",
    )
    (DEMO / "票据" / "差旅发票_示例_2026-11.png").write_bytes(
        _png(480, 270, (250, 240, 210), (220, 230, 245))
    )
    (DEMO / "图片" / "校园秋景照片.png").write_bytes(
        _png(480, 270, (245, 180, 90), (120, 160, 210))
    )
    (DEMO / "图片" / "软件工程课堂板书.png").write_bytes(
        _png(480, 270, (40, 80, 70), (200, 230, 200))
    )
    (DEMO / "学习资料" / "软件工程第3章课件.md").write_text(
        "# 软件工程第 3 章课件\n\n需求分析与用例建模。\n",
        encoding="utf-8",
    )
    (DEMO / "学习资料" / "操作系统复习笔记.txt").write_text(
        "操作系统复习笔记\n进程调度：先来先服务、时间片轮转。\n",
        encoding="utf-8",
    )
    (DEMO / "学习资料" / "数据库作业统计_示例.csv").write_text(
        "学号,成绩\n示例001,88\n示例002,92\n",
        encoding="utf-8",
    )
    (DEMO / "待确认" / "misc_notes.dat").write_bytes(
        b"\x00\x01SYNTHETIC-UNKNOWN-DATA\x02\x03" * 8
    )
    (DEMO / "待确认" / "scan_2026_1123.bin").write_bytes(
        bytes(range(64)) * 4
    )
    with zipfile.ZipFile(DEMO / "项目备份_2026-11.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("readme.txt", "synthetic backup fixture")
    (DEMO / ".隐藏说明.txt").write_text(
        "隐藏文件示例：扫描器应跳过它。\n", encoding="utf-8"
    )
    print(f"Demo workspace created: {DEMO}")


if __name__ == "__main__":
    build()
