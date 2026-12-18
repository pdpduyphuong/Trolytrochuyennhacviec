"""Test tool calling bằng prompt JSON (fallback cho model không hỗ trợ tools)."""

from __future__ import annotations

from xiaozhi.llm.base import BaseLLMClient, ChatReply, Message, ToolSpec
from xiaozhi.llm.prompt_tools import (
    PromptToolsClient,
    build_system_prompt,
    parse_tool_call,
)

TOOLS = [ToolSpec("open_url", "Mở URL", {"type": "object", "properties": {"url": {"type": "string"}}})]


class ScriptedClient(BaseLLMClient):
    name = "scripted"

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen: list[list[Message]] = []

    def chat(self, messages, tools=None):
        self.seen.append(messages)
        return ChatReply(text=self.replies.pop(0))

    def ping(self):
        return True, "OK"


def test_build_system_prompt_contains_tools():
    prompt = build_system_prompt("Bạn là trợ lý.", TOOLS)
    assert "open_url" in prompt and "Mở URL" in prompt
    assert "JSON" in prompt


def test_parse_plain_json():
    call = parse_tool_call('{"tool": "open_url", "args": {"url": "https://x.vn"}}')
    assert call is not None and call.name == "open_url"
    assert call.arguments == {"url": "https://x.vn"}


def test_parse_fenced_json_with_prose():
    text = '''Mình mở ngay nhé:
```json
{"tool": "open_url", "args": {"url": "https://google.com"}}
```
'''
    call = parse_tool_call(text)
    assert call is not None and call.arguments["url"] == "https://google.com"


def test_parse_returns_none_for_normal_text():
    assert parse_tool_call("Xin chào, mình là Xiaozhi.") is None
    assert parse_tool_call("") is None


def test_prompt_client_injects_system_and_converts():
    inner = ScriptedClient(['{"tool": "open_url", "args": {"url": "https://a.com"}}'])
    client = PromptToolsClient(inner, base_prompt="Bạn là trợ lý.")
    reply = client.chat([{"role": "user", "content": "mở a.com"}], TOOLS)
    assert reply.tool_calls[0].name == "open_url"
    # system prompt đã được nhúng danh sách tool
    system = inner.seen[0][0]
    assert system["role"] == "system" and "open_url" in system["content"]


def test_prompt_client_keeps_normal_reply():
    inner = ScriptedClient(["Chào bạn!"])
    client = PromptToolsClient(inner, base_prompt="Bạn là trợ lý.")
    reply = client.chat([{"role": "user", "content": "xin chào"}], TOOLS)
    assert reply.text == "Chào bạn!" and not reply.tool_calls
