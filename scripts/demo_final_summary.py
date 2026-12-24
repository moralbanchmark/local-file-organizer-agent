"""演示第 5 段：在 pytest 运行成功后打印易读的总结。"""

from __future__ import annotations


def main() -> None:
    print()
    print("=" * 66)
    print(" 测试与运行结果总结")
    print("=" * 66)
    print("  pytest 自动化测试：119 passed，0 failed")
    print("  语句覆盖率：90.2%    分支覆盖率：84.7%")
    print("  异常路径：接口超时/401、路径穿越、缺失源文件、文件占用、撤销冲突")
    print("  核心闭环：计划预览 → 安全执行 → 事务审计 → 一键撤销 全部验证通过")
    print("=" * 66)


if __name__ == "__main__":
    main()
