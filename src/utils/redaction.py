"""日志与错误信息中的敏感内容脱敏。"""

from __future__ import annotations

import re

_CREDENTIAL_RE = re.compile(
    r"(?i)\b((?:api[_-]?)?key|(?:access[_-]?)?token|secret|authorization|bearer)"
    r"\b\s*[:=]?\s*(?:bearer\s+)?([^\s,;\"']+)"
)
_KEY_LIKE_RE = re.compile(r"\b[0-9a-fA-F]{32}\.[A-Za-z0-9_-]{8,}\b")
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_ID_CARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")


def redact(text: str) -> str:
    """隐藏密钥、手机号与身份证号样式的内容。"""

    if not text:
        return text
    result = _CREDENTIAL_RE.sub(lambda m: f"{m.group(1)}: [REDACTED]", text)
    result = _KEY_LIKE_RE.sub("[REDACTED_KEY]", result)
    result = _PHONE_RE.sub("[REDACTED_PHONE]", result)
    result = _ID_CARD_RE.sub("[REDACTED_ID]", result)
    return result
