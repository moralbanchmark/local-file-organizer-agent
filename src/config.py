"""环境变量与规则配置加载。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse

import yaml
from dotenv import dotenv_values

from src.core.errors import ConfigError
from src.utils.paths import sanitize_category

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RULES_PATH = PROJECT_ROOT / "config" / "rules.yaml"
DEFAULT_BASE_URL = "https://open.bigmodel.cn/api/paas/v4"
DEFAULT_MODEL = "glm-4-flash"


def _env_value(values: Mapping[str, Any], key: str, default: str) -> str:
    raw = values.get(key)
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip()


def _parse_bool(value: Any, default: bool = False) -> bool:
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _parse_float(value: Any, key: str, default: float, minimum: float = 0.0) -> float:
    if value is None or str(value).strip() == "":
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"环境变量 {key} 必须是数字") from exc
    if parsed < minimum:
        raise ConfigError(f"环境变量 {key} 不能小于 {minimum}")
    return parsed


def _parse_int(value: Any, key: str, default: int, minimum: int = 0) -> int:
    if value is None or str(value).strip() == "":
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"环境变量 {key} 必须是整数") from exc
    if parsed < minimum:
        raise ConfigError(f"环境变量 {key} 不能小于 {minimum}")
    return parsed


@dataclass(frozen=True)
class Settings:
    """运行设置。api_key 使用 repr=False，避免打印对象时泄露。"""

    api_key: str | None = field(default=None, repr=False)
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    timeout_seconds: float = 45.0
    max_retries: int = 2
    backoff_seconds: float = 1.0
    log_level: str = "INFO"
    allow_content_snippets: bool = False

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, Any] | None = None,
        env_file: Path | None = None,
    ) -> "Settings":
        """读取 .env 与进程环境变量；显式 env 优先于 .env。"""

        values: dict[str, Any] = {}
        if env_file is not None and Path(env_file).is_file():
            values.update(
                {k: v for k, v in dotenv_values(env_file).items() if v is not None}
            )
        if env is None:
            values.update(os.environ)
        else:
            values.update(env)

        base_url = _env_value(values, "ZHIPU_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
        if urlparse(base_url).scheme not in {"http", "https"}:
            raise ConfigError("ZHIPU_BASE_URL 必须是 http(s) 地址")
        api_key = _env_value(values, "ZHIPU_API_KEY", "")
        log_level = _env_value(values, "LOG_LEVEL", "INFO").upper()
        if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ConfigError("LOG_LEVEL 取值非法")
        return cls(
            api_key=api_key or None,
            base_url=base_url,
            model=_env_value(values, "ZHIPU_MODEL", DEFAULT_MODEL),
            timeout_seconds=_parse_float(
                values.get("LLM_TIMEOUT_SECONDS"), "LLM_TIMEOUT_SECONDS", 45.0, 1.0
            ),
            max_retries=_parse_int(
                values.get("LLM_MAX_RETRIES"), "LLM_MAX_RETRIES", 2, 0
            ),
            backoff_seconds=_parse_float(
                values.get("LLM_BACKOFF_SECONDS"), "LLM_BACKOFF_SECONDS", 1.0, 0.0
            ),
            log_level=log_level,
            allow_content_snippets=_parse_bool(
                values.get("ORGANIZER_SHARE_SNIPPETS"), False
            ),
        )


@dataclass(frozen=True)
class CategoryRule:
    name: str
    extensions: tuple[str, ...]
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class OrganizerConfig:
    target_root: str = "organized"
    ignore_dirs: tuple[str, ...] = (
        ".git",
        ".organizer",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".pytest_cache",
        "htmlcov",
        "organized",
    )
    protected_names: tuple[str, ...] = (".env", ".env.local", "Thumbs.db", "desktop.ini")
    max_files: int = 500
    fallback_category: str = "待确认"
    rule_min_confidence: float = 0.4
    llm_min_confidence: float = 0.35
    snippet_chars: int = 200
    categories: dict[str, CategoryRule] = field(default_factory=dict)


def _string_list(value: Any, field_name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"配置项 {field_name} 必须是字符串数组")
    return tuple(item.strip() for item in value if item.strip())


def _parse_category(name: str, raw: Any) -> CategoryRule:
    safe_name = sanitize_category(name)
    if not isinstance(raw, dict):
        raise ConfigError(f"分类 {name} 的配置必须是对象")
    extensions = _string_list(raw.get("extensions"), f"categories.{name}.extensions")
    keywords = _string_list(raw.get("keywords"), f"categories.{name}.keywords")
    normalized_exts: list[str] = []
    for ext in extensions:
        ext = ext.lower()
        if not ext.startswith(".") or any(ch in ext for ch in "/\\"):
            raise ConfigError(f"分类 {name} 的扩展名格式非法: {ext}")
        normalized_exts.append(ext)
    normalized_keywords = [keyword.lower() for keyword in keywords]
    return CategoryRule(safe_name, tuple(normalized_exts), tuple(normalized_keywords))


def load_rules(path: Path | str = DEFAULT_RULES_PATH) -> OrganizerConfig:
    """加载并校验 YAML 规则。"""

    rules_path = Path(path)
    if not rules_path.is_file():
        raise ConfigError(f"规则文件不存在: {rules_path}")
    try:
        raw = yaml.safe_load(rules_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"规则文件读取失败: {rules_path}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("规则文件顶层必须是对象")

    target_root = sanitize_category(str(raw.get("target_root", "organized")))
    fallback = sanitize_category(str(raw.get("fallback_category", "待确认")))
    ignore_dirs = _string_list(raw.get("ignore_dirs"), "ignore_dirs")
    for name in ignore_dirs:
        if "/" in name or "\\" in name or name in {".", ".."}:
            raise ConfigError("ignore_dirs 只能填写单层目录名")
    protected_names = _string_list(raw.get("protected_names"), "protected_names")
    if target_root in protected_names:
        raise ConfigError("target_root 与 protected_names 冲突")

    categories_raw = raw.get("categories")
    if not isinstance(categories_raw, dict) or not categories_raw:
        raise ConfigError("categories 至少需要一个分类")
    categories = {
        sanitize_category(str(name)): _parse_category(str(name), value)
        for name, value in categories_raw.items()
    }
    if fallback not in categories:
        categories[fallback] = CategoryRule(fallback, (), ())

    max_files = raw.get("max_files", 500)
    if not isinstance(max_files, int) or max_files < 1:
        raise ConfigError("max_files 必须是正整数")
    rule_min = raw.get("rule_min_confidence", 0.4)
    llm_min = raw.get("llm_min_confidence", 0.35)
    snippet_chars = raw.get("snippet_chars", 200)
    for field_name, limit in (
        ("rule_min_confidence", rule_min),
        ("llm_min_confidence", llm_min),
    ):
        if not isinstance(limit, (int, float)) or not 0 <= float(limit) <= 1:
            raise ConfigError(f"{field_name} 必须在 0 到 1 之间")
    if not isinstance(snippet_chars, int) or not 1 <= snippet_chars <= 2000:
        raise ConfigError("snippet_chars 必须在 1 到 2000 之间")
    return OrganizerConfig(
        target_root=target_root,
        ignore_dirs=tuple(dict.fromkeys((*ignore_dirs, target_root))),
        protected_names=protected_names,
        max_files=max_files,
        fallback_category=fallback,
        rule_min_confidence=float(rule_min),
        llm_min_confidence=float(llm_min),
        snippet_chars=snippet_chars,
        categories=categories,
    )
