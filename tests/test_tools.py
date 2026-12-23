from __future__ import annotations

import json

import pytest

from src.core.errors import LLMError
from src.tools.registry import (
    LLM_TOOLS,
    SUBMIT_PLAN_SCHEMA,
    SUBMIT_PLAN_TOOL_NAME,
    parse_plan_tool_arguments,
)


def test_tool_schema_contract():
    assert LLM_TOOLS == [SUBMIT_PLAN_SCHEMA]
    function = SUBMIT_PLAN_SCHEMA["function"]
    assert function["name"] == SUBMIT_PLAN_TOOL_NAME
    required = function["parameters"]["required"]
    assert required == ["items"]


def test_parse_valid_arguments_clamps_and_strips():
    draft = parse_plan_tool_arguments(
        json.dumps(
            {
                "items": [
                    {
                        "source": " a.txt ",
                        "action": "move",
                        "category": "文档",
                        "confidence": 1.6,
                        "reason": " 说明 ",
                    },
                    {
                        "source": "b.bin",
                        "action": "skip",
                        "category": "待确认",
                        "confidence": -1,
                        "reason": "不确定",
                    },
                ],
                "notes": ["测试备注"],
            }
        )
    )
    assert [item.source for item in draft.items] == ["a.txt", "b.bin"]
    assert draft.items[0].confidence == 1.0
    assert draft.items[1].confidence == 0.0
    assert draft.notes == ["测试备注"]


def test_parse_bad_items_are_isolated():
    draft = parse_plan_tool_arguments(
        {
            "items": [
                "bad",
                {"source": "x", "action": "move", "category": "", "confidence": 0.5, "reason": "r"},
                {"source": "y", "action": "delete", "category": "a", "confidence": 0.5, "reason": "r"},
                {"source": "z", "action": "move", "category": "a", "confidence": True, "reason": "r"},
                {"source": "ok.txt", "action": "move", "category": "a", "confidence": 0.5, "reason": "r"},
            ]
        }
    )
    assert [item.source for item in draft.items] == ["ok.txt"]
    assert "忽略 4 条" in draft.notes[-1]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ("not json", "合法 JSON"),
        ([], "类型非法"),
        ({}, "items"),
        ({"items": "bad"}, "items"),
    ],
)
def test_parse_arguments_errors(arguments, message):
    with pytest.raises(LLMError, match=message):
        parse_plan_tool_arguments(arguments)
