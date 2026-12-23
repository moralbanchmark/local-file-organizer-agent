"""工作区扫描：只读取元数据，内容片段需显式开启。"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from src.config import OrganizerConfig
from src.core.errors import ValidationError
from src.core.models import FileInfo, ScanResult
from src.utils.logging_utils import get_logger
from src.utils.paths import is_reserved_windows_name

logger = get_logger("scanner")
_TEXT_SUFFIXES = {
    ".txt",
    ".md",
    ".py",
    ".json",
    ".yaml",
    ".yml",
    ".csv",
    ".toml",
    ".log",
}


def _read_snippet(path: Path, limit: int) -> str | None:
    try:
        with path.open("rb") as handle:
            raw = handle.read(limit * 4)
        if b"\x00" in raw:
            return None
        text = raw.decode("utf-8", errors="replace")
        return " ".join(text.split())[:limit]
    except OSError:
        return None


def _is_protected(name: str, protected_names: tuple[str, ...]) -> bool:
    lowered = name.lower()
    if any(lowered == item.lower() for item in protected_names):
        return True
    # .env、.env.* 均保护，但 .env.example 可被当作普通文件。
    if lowered.startswith(".env.") and lowered != ".env.example":
        return True
    return is_reserved_windows_name(name)


def scan_workspace(
    workspace: Path | str,
    config: OrganizerConfig,
    include_snippets: bool = False,
) -> ScanResult:
    """递归扫描工作区；隐藏项、符号链接与保护目录保持原位。"""

    root = Path(workspace)
    if not root.exists():
        raise ValidationError(f"工作区不存在: {root}")
    if not root.is_dir():
        raise ValidationError(f"工作区不是目录: {root}")
    root = root.resolve()

    ignored_dirs = {name.lower() for name in config.ignore_dirs}
    protected_names = tuple(config.protected_names)
    result = ScanResult()

    for current, dirs, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        kept_dirs: list[str] = []
        for dirname in sorted(dirs):
            candidate = current_path / dirname
            lowered = dirname.lower()
            if lowered.startswith(".") or lowered in ignored_dirs:
                result.skipped_count += 1
                continue
            if candidate.is_symlink():
                result.skipped_count += 1
                result.warnings.append(f"跳过符号链接目录: {candidate.relative_to(root)}")
                continue
            kept_dirs.append(dirname)
        dirs[:] = kept_dirs

        for filename in sorted(filenames):
            candidate = current_path / filename
            if filename.startswith(".") or _is_protected(filename, protected_names):
                result.skipped_count += 1
                continue
            try:
                if candidate.is_symlink() or not candidate.is_file():
                    result.skipped_count += 1
                    continue
                stat = candidate.stat()
            except OSError as exc:
                result.skipped_count += 1
                result.warnings.append(f"无法读取文件信息，已跳过: {filename} ({exc})")
                logger.warning("扫描文件失败: %s", filename)
                continue

            if len(result.files) >= config.max_files:
                raise ValidationError(
                    f"文件数量超过上限 {config.max_files}，请缩小工作区或调整配置"
                )
            relative = candidate.relative_to(root).as_posix()
            snippet = None
            if include_snippets and candidate.suffix.lower() in _TEXT_SUFFIXES:
                snippet = _read_snippet(candidate, config.snippet_chars)
            result.files.append(
                FileInfo(
                    relative_path=relative,
                    size=stat.st_size,
                    suffix=candidate.suffix.lower(),
                    modified_at=datetime.fromtimestamp(stat.st_mtime)
                    .astimezone()
                    .isoformat(timespec="seconds"),
                    snippet=snippet,
                )
            )

    return result
