"""路径安全校验与文件名处理。"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

from src.core.errors import ValidationError

_WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_ILLEGAL_CHARS = set('<>:"/\\|?*')
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def is_reserved_windows_name(name: str) -> bool:
    """判断名称是否为 Windows 保留设备名。"""

    stem = name.split(".", 1)[0].upper()
    return stem in _WINDOWS_RESERVED


def validate_relative_path(value: str, label: str = "path") -> PurePosixPath:
    """校验计划中的相对 POSIX 路径，阻止绝对路径与路径穿越。"""

    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{label} 必须是非空字符串")
    if value != value.strip():
        raise ValidationError(f"{label} 首尾不能带空白字符")
    if "\\" in value:
        raise ValidationError(f"{label} 必须使用 '/' 作为分隔符")
    if _CONTROL_RE.search(value):
        raise ValidationError(f"{label} 包含控制字符")
    if value.startswith("/") or _DRIVE_RE.match(value):
        raise ValidationError(f"{label} 必须是相对路径")
    if any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValidationError(f"{label} 不允许包含空路径段、'.' 或 '..'")
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts:
        raise ValidationError(f"{label} 必须是相对路径")
    for part in path.parts:
        if part in {"", ".", ".."}:
            raise ValidationError(f"{label} 不允许包含 '.' 或 '..' 路径段")
        if any(ch in _ILLEGAL_CHARS for ch in part):
            raise ValidationError(f"{label} 包含非法字符")
        if part.endswith((" ", ".")):
            raise ValidationError(f"{label} 的路径段不能以空格或点结尾")
        if is_reserved_windows_name(part):
            raise ValidationError(f"{label} 使用了 Windows 保留名称: {part}")
        if len(part) > 120:
            raise ValidationError(f"{label} 的单个路径段过长")
    return path


def safe_join(base: Path, relative: str, label: str = "path") -> Path:
    """把受校验的相对路径拼到工作区内，并验证解析结果没有逃逸。"""

    rel = validate_relative_path(relative, label)
    base_resolved = base.resolve()
    candidate = base_resolved.joinpath(*rel.parts)

    # 既有路径段若为符号链接，直接拒绝，避免中间目录把操作引向工作区外。
    cursor = base_resolved
    for part in rel.parts:
        cursor = cursor / part
        if cursor.exists() and cursor.is_symlink():
            raise ValidationError(f"{label} 不允许经过符号链接: {relative}")

    resolved = candidate.resolve(strict=False)
    if not resolved.is_relative_to(base_resolved):
        raise ValidationError(f"{label} 解析后超出工作区: {relative}")
    return candidate


def sanitize_category(value: str) -> str:
    """把模型给出的分类名约束为安全、单层的目录名。"""

    if not isinstance(value, str):
        raise ValidationError("分类名必须是字符串")
    cleaned = re.sub(r"\s+", " ", value).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise ValidationError("分类名不能为空")
    if len(cleaned) > 50:
        raise ValidationError("分类名不能超过 50 个字符")
    if any(ch in _ILLEGAL_CHARS for ch in cleaned):
        raise ValidationError("分类名包含非法字符")
    if _CONTROL_RE.search(cleaned) or cleaned.endswith((" ", ".")):
        raise ValidationError("分类名格式非法")
    if is_reserved_windows_name(cleaned):
        raise ValidationError("分类名使用了系统保留名称")
    return cleaned


def unique_destination(
    destination: Path,
    max_attempts: int = 10_000,
    reserved: set[Path] | None = None,
) -> Path:
    """为重名目标生成带序号的新路径，绝不覆盖已有文件或本批次预留路径。"""

    reserved = reserved or set()

    def available(candidate: Path) -> bool:
        return not candidate.exists() and candidate not in reserved

    if available(destination):
        return destination
    stem = destination.stem
    suffix = destination.suffix
    parent = destination.parent
    for index in range(1, max_attempts + 1):
        candidate = parent / f"{stem} ({index}){suffix}"
        if available(candidate):
            return candidate
    raise ValidationError(f"无法为目标文件找到可用名称: {destination.name}")


def remove_empty_dirs(start: Path, stop: Path) -> None:
    """自底向上删除空目录，不越过 stop。"""

    stop_resolved = stop.resolve()
    current = start.resolve(strict=False)
    while current != stop_resolved and current.is_relative_to(stop_resolved):
        if not current.exists() or not current.is_dir():
            break
        try:
            current.rmdir()
        except OSError:
            break
        current = current.parent
