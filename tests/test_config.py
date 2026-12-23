from __future__ import annotations

from pathlib import Path

import pytest

from src.config import Settings, load_rules
from src.core.errors import ConfigError


def test_load_default_rules():
    config = load_rules()
    assert config.target_root == "organized"
    assert config.fallback_category == "待确认"
    assert "项目资料" in config.categories
    assert "organized" in config.ignore_dirs
    assert "待确认" in config.categories
    assert config.max_files == 500


def test_settings_reads_env_and_hides_key_in_repr():
    settings = Settings.from_env(
        env={
            "ZHIPU_API_KEY": "secret-value",
            "ZHIPU_BASE_URL": "https://example.test/v4/",
            "ZHIPU_MODEL": "demo-model",
            "LLM_TIMEOUT_SECONDS": "12.5",
            "LLM_MAX_RETRIES": "1",
            "LLM_BACKOFF_SECONDS": "0.25",
            "LOG_LEVEL": "debug",
            "ORGANIZER_SHARE_SNIPPETS": "yes",
        }
    )
    assert settings.api_key == "secret-value"
    assert settings.base_url == "https://example.test/v4"
    assert settings.model == "demo-model"
    assert settings.timeout_seconds == 12.5
    assert settings.max_retries == 1
    assert settings.backoff_seconds == 0.25
    assert settings.log_level == "DEBUG"
    assert settings.allow_content_snippets is True
    assert "secret-value" not in repr(settings)
    assert settings.has_api_key is True


def test_settings_loads_dotenv_file(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text("ZHIPU_API_KEY=from-file\nZHIPU_MODEL=file-model\n", encoding="utf-8")
    settings = Settings.from_env(env={}, env_file=env_file)
    assert settings.api_key == "from-file"
    assert settings.model == "file-model"


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"ZHIPU_BASE_URL": "ftp://example.test"}, "ZHIPU_BASE_URL"),
        ({"LOG_LEVEL": "LOUD"}, "LOG_LEVEL"),
        ({"LLM_TIMEOUT_SECONDS": "abc"}, "LLM_TIMEOUT_SECONDS"),
        ({"LLM_TIMEOUT_SECONDS": "0"}, "LLM_TIMEOUT_SECONDS"),
        ({"LLM_MAX_RETRIES": "-1"}, "LLM_MAX_RETRIES"),
        ({"LLM_BACKOFF_SECONDS": "-0.1"}, "LLM_BACKOFF_SECONDS"),
    ],
)
def test_settings_rejects_invalid_env(env, message):
    with pytest.raises(ConfigError, match=message):
        Settings.from_env(env=env)


def test_missing_rules_file_raises(tmp_path: Path):
    with pytest.raises(ConfigError, match="不存在"):
        load_rules(tmp_path / "missing.yaml")


def test_invalid_rules_yaml_raises(tmp_path: Path):
    path = tmp_path / "rules.yaml"
    path.write_text("target_root: [unclosed\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="读取失败"):
        load_rules(path)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("- not-object", "顶层"),
        ("target_root: organized\ncategories: {}\n", "categories"),
        ("categories:\n  图片:\n    extensions: [png]\n", "扩展名"),
        (
            "target_root: organized\ncategories:\n  图片:\n    extensions: [.png]\n    keywords: x\n",
            "字符串数组",
        ),
        (
            "target_root: organized\nmax_files: 0\ncategories:\n  图片:\n    extensions: [.png]\n",
            "max_files",
        ),
        (
            "target_root: organized\nrule_min_confidence: 1.5\ncategories:\n  图片:\n    extensions: [.png]\n",
            "rule_min_confidence",
        ),
        (
            "target_root: organized\nignore_dirs: [a/b]\ncategories:\n  图片:\n    extensions: [.png]\n",
            "单层",
        ),
    ],
)
def test_invalid_rules_content(tmp_path: Path, content: str, message: str):
    path = tmp_path / "rules.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_rules(path)


def test_rules_adds_missing_fallback_category(tmp_path: Path):
    path = tmp_path / "rules.yaml"
    path.write_text(
        "target_root: out\nfallback_category: 其他\ncategories:\n  图片:\n    extensions: [.png]\n",
        encoding="utf-8",
    )
    config = load_rules(path)
    assert config.target_root == "out"
    assert "其他" in config.categories
    assert "out" in config.ignore_dirs
