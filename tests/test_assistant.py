"""Test Assistant: vòng tool-call với mock LLM, lưu lịch sử, đường lỗi."""

from __future__ import annotations

import pytest

from xiaozhi.config import MODE_ONLINE, AppConfig
from xiaozhi.core.assistant import Assistant
from xiaozhi.llm.base import BaseLLMClient, ChatReply, LLMNetworkError, ToolSpec
from xiaozhi.llm.mock_client import MockLLMClient
from xiaozhi.llm.router import LLMRouter
from xiaozhi.storage import db


class FakeRegistry:
    def __init__(self):
        self.executed = []

    def specs(self):
        return [
            ToolSpec("open_url", "Mở URL", {"type": "object", "properties": {"url": {"type": "string"}}}),
            ToolSpec("open_app", "Mở ứng dụng", {"type": "object", "properties": {"name": {"type": "string"}}}),
        ]

    def execute(self, name, args):
        self.executed.append((name, args))
        return f"Đã chạy {name} với {args}"


class BrokenClient(BaseLLMClient):
    name = "broken"

    def chat(self, messages, tools=None):
        raise LLMNetworkError("mất mạng hoàn toàn")

    def ping(self):
        return False, "mất mạng"


@pytest.fixture
def env(tmp_path):
    config = AppConfig.load(tmp_path / "config.json")
    config.mode = MODE_ONLINE
    config.online_provider = "mock"
    conn = db.connect(tmp_path / "history.db")
    return config, conn


def make_assistant(config, conn, registry, factory):
    router = LLMRouter(config, factory=factory)
    return Assistant(config, router, registry, conn)


def test_tool_loop_completes(env):
    config, conn = env
    registry = FakeRegistry()
    asst = make_assistant(config, conn, registry, lambda name: MockLLMClient())

    result = asst.ask("mở google.com giúp mình")

    assert result.error == ""
    assert len(result.tool_events) == 1
    assert result.tool_events[0].name == "open_url"
    assert result.tool_events[0].ok is True
    assert "google.com" in str(result.tool_events[0].arguments)
    assert "Đã chạy" in result.text
    assert registry.executed and registry.executed[0][0] == "open_url"
    assert result.provider == "mock"


def test_plain_chat_saves_history(env):
    config, conn = env
    asst = make_assistant(config, conn, None, lambda name: MockLLMClient())

    result = asst.ask("xin chào")
    assert result.error == "" and result.text

    history = db.load_history(conn)
    assert [m["role"] for m in history] == ["user", "assistant"]
    # phiên mới nạp lại lịch sử từ db
    asst2 = make_assistant(config, conn, None, lambda name: MockLLMClient())
    assert any(m["content"] == "xin chào" for m in asst2.messages)


def test_llm_error_returned_not_raised(env):
    config, conn = env
    asst = make_assistant(config, conn, None, lambda name: BrokenClient())
    result = asst.ask("xin chào")
    assert result.error
    assert result.text == ""


def test_tool_exception_is_captured(env):
    config, conn = env

    class ExplodingRegistry(FakeRegistry):
        def execute(self, name, args):
            raise RuntimeError("boom")

    registry = ExplodingRegistry()
    asst = make_assistant(config, conn, registry, lambda name: MockLLMClient())
    result = asst.ask("mở google.com")
    assert result.tool_events[0].ok is False
    assert "boom" in result.tool_events[0].result
    assert result.text  # vẫn trả lời được sau lỗi tool


def test_max_rounds_stops_infinite_tool_loop(env):
    config, conn = env
    config.assistant["max_tool_rounds"] = 2

    class AlwaysToolClient(BaseLLMClient):
        name = "loop"

        def chat(self, messages, tools=None):
            from xiaozhi.llm.base import ToolCall

            return ChatReply(tool_calls=[ToolCall(id="c", name="open_url", arguments={"url": "https://a.com"})])

        def ping(self):
            return True, "OK"

    asst = make_assistant(config, conn, FakeRegistry(), lambda name: AlwaysToolClient())
    result = asst.ask("mở mãi đi")
    assert "quá nhiều lần" in result.text
    assert len(result.tool_events) == 2  # = max_tool_rounds


def test_assistant_giu_thought_signature_khi_gui_lai(env):
    """Regression Gemini: thought_signature trong extra_content của tool_call/message
    phải được ghép lại vào tin nhắn assistant khi gửi vòng kế tiếp (thiếu = HTTP 400)."""
    from xiaozhi.llm.base import ToolCall

    class GeminiLikeClient(BaseLLMClient):
        name = "gemini-like"

        def __init__(self):
            self.seen: list[list[dict]] = []

        def chat(self, messages, tools=None):
            self.seen.append([dict(m) for m in messages])
            if len(self.seen) == 1:
                return ChatReply(
                    tool_calls=[
                        ToolCall(
                            id="c1",
                            name="open_url",
                            arguments={"url": "https://a.com"},
                            extra_content={"google": {"thought_signature": "SIG_CALL"}},
                        )
                    ]
                )
            return ChatReply(text="xong rồi", extra_content={"google": {"thought_signature": "SIG_MSG"}})

        def ping(self):
            return True, "OK"

    config, conn = env
    client = GeminiLikeClient()
    asst = make_assistant(config, conn, FakeRegistry(), lambda name: client)

    result = asst.ask("mở a.com giúp mình")
    assert result.error == ""

    # vòng 2: tin nhắn assistant chứa tool_calls phải còn nguyên signature
    round2 = client.seen[1]
    assistant_msg = [m for m in round2 if m.get("role") == "assistant" and m.get("tool_calls")][0]
    assert assistant_msg["tool_calls"][0]["extra_content"] == {
        "google": {"thought_signature": "SIG_CALL"}
    }
    # câu trả lời cuối (message-level) cũng phải còn trong lịch sử phiên
    assert asst.messages[-1]["content"] == "xong rồi"
    assert asst.messages[-1]["extra_content"] == {"google": {"thought_signature": "SIG_MSG"}}
