from __future__ import annotations

import io
import json
import urllib.error
from typing import Any

import pytest

from src.config import Settings, load_rules
from src.core.errors import LLMError
from src.core.models import FileInfo
from src.llm.zhipu import ZhipuProvider
from src.tools.registry import SUBMIT_PLAN_TOOL_NAME


class FakeResponse:
    def __init__(self, payload: Any):
        self.raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self) -> bytes:
        return self.raw


def _tool_response(items: list[dict[str, Any]], name: str = SUBMIT_PLAN_TOOL_NAME):
    return {
        "model": "glm-4-flash",
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "call-1",
                            "type": "function",
                            "function": {
                                "name": name,
                                "arguments": json.dumps({"items": items}, ensure_ascii=False),
                            },
                        }
                    ],
                }
            }
        ],
    }


def _provider(sequence, *, max_retries: int = 1, key: str | None = "test-key"):
    requests: list[Any] = []
    sleeps: list[float] = []

    def opener(request, timeout):
        requests.append((request, timeout))
        item = sequence.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    settings = Settings(
        api_key=key,
        base_url="https://example.test/v4",
        model="glm-4-flash",
        timeout_seconds=3,
        max_retries=max_retries,
        backoff_seconds=0.25,
    )
    provider = ZhipuProvider(settings, opener=opener, sleeper=sleeps.append)
    return provider, requests, sleeps


def _files():
    return [
        FileInfo("a.txt", 10, ".txt", "now", snippet="snippet-a"),
        FileInfo("b.bin", 2, ".bin", "now"),
    ]


def test_provider_requires_key():
    with pytest.raises(LLMError, match="ZHIPU_API_KEY"):
        ZhipuProvider(Settings(api_key=None))


def test_provider_payload_and_tool_parsing():
    provider, requests, sleeps = _provider(
        [
            FakeResponse(
                _tool_response(
                    [
                        {
                            "source": "a.txt",
                            "action": "move",
                            "category": "文档",
                            "confidence": 0.88,
                            "reason": "文本文件",
                        }
                    ]
                )
            )
        ]
    )
    config = load_rules()
    draft = provider.propose_plan(
        "整理文件",
        _files(),
        config,
        {"a.txt": {"category": "文档", "confidence": 0.7, "reason": "规则"}},
    )
    assert draft.items[0].source == "a.txt"
    assert draft.items[0].category == "文档"
    assert len(requests) == 1
    assert sleeps == []
    request, timeout = requests[0]
    assert request.full_url == "https://example.test/v4/chat/completions"
    assert timeout == 3
    assert request.headers["Authorization"] == "Bearer test-key"
    payload = json.loads(request.data.decode("utf-8"))
    assert payload["model"] == "glm-4-flash"
    assert payload["tools"][0]["function"]["name"] == SUBMIT_PLAN_TOOL_NAME
    assert payload["tool_choice"]["function"]["name"] == SUBMIT_PLAN_TOOL_NAME
    user_content = payload["messages"][1]["content"]
    assert "snippet-a" in user_content
    assert "a.txt" in user_content
    assert "整理文件" in user_content


def test_provider_text_json_fallback():
    content = '```json\n{"items":[{"source":"a.txt","action":"skip","category":"待确认","confidence":0.2,"reason":"不确定"}]}\n```'
    response = {"choices": [{"message": {"role": "assistant", "content": content}}]}
    provider, _, _ = _provider([FakeResponse(response)])
    draft = provider.propose_plan("整理", _files(), load_rules(), {})
    assert draft.items[0].action == "skip"


def test_provider_rejects_wrong_tool_name():
    provider, _, _ = _provider([FakeResponse(_tool_response([], name="delete_everything"))])
    with pytest.raises(LLMError, match="未注册"):
        provider.propose_plan("整理", _files(), load_rules(), {})


@pytest.mark.parametrize(
    ("response", "message"),
    [
        ({"choices": []}, "choices"),
        ({"choices": [{}]}, "message"),
        ({"choices": [{"message": {"content": "not json"}}]}, "JSON"),
        ({"choices": [{"message": {}}]}, "tool_call"),
        ({"unexpected": True}, "choices"),
    ],
)
def test_provider_rejects_bad_responses(response, message: str):
    provider, _, _ = _provider([FakeResponse(response)])
    with pytest.raises(LLMError, match=message):
        provider.propose_plan("整理", _files(), load_rules(), {})


def test_provider_retries_500_then_succeeds():
    error = urllib.error.HTTPError(
        "https://example.test", 500, "server error", hdrs={}, fp=io.BytesIO(b"busy")
    )
    provider, requests, sleeps = _provider(
        [
            error,
            FakeResponse(
                _tool_response(
                    [
                        {
                            "source": "a.txt",
                            "action": "move",
                            "category": "文档",
                            "confidence": 0.8,
                            "reason": "ok",
                        }
                    ]
                )
            ),
        ],
        max_retries=1,
    )
    draft = provider.propose_plan("整理", _files(), load_rules(), {})
    assert draft.items[0].source == "a.txt"
    assert len(requests) == 2
    assert sleeps == [0.25]


def test_provider_does_not_retry_401_and_redacts_body():
    error = urllib.error.HTTPError(
        "https://example.test",
        401,
        "unauthorized",
        hdrs={},
        fp=io.BytesIO(b'{"error":"bad phone 13812345678"}'),
    )
    provider, requests, sleeps = _provider([error], max_retries=3)
    with pytest.raises(LLMError) as exc_info:
        provider.propose_plan("整理", _files(), load_rules(), {})
    assert len(requests) == 1
    assert sleeps == []
    assert "13812345678" not in str(exc_info.value)
    assert "REDACTED_PHONE" in str(exc_info.value)


def test_provider_retries_network_errors_then_fails():
    import urllib.error as ue

    provider, requests, sleeps = _provider(
        [ue.URLError("offline"), ue.URLError("offline")], max_retries=1
    )
    with pytest.raises(LLMError, match="连接失败"):
        provider.propose_plan("整理", _files(), load_rules(), {})
    assert len(requests) == 2
    assert sleeps == [0.25]


def test_provider_invalid_json_response():
    provider, _, _ = _provider([FakeResponse(b"{")])
    with pytest.raises(LLMError, match="合法 JSON"):
        provider.propose_plan("整理", _files(), load_rules(), {})
