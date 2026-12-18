"""Test LLM Router: 3 chế độ, skip khi thiếu key, fallback khi lỗi."""

from __future__ import annotations

import pytest

from xiaozhi.config import MODE_OFFLINE, MODE_ONLINE, AppConfig
from xiaozhi.llm.base import (
    BaseLLMClient,
    ChatReply,
    LLMError,
    LLMNetworkError,
    LLMRateLimitError,
    ToolSpec,
)
from xiaozhi.llm.router import LLMRouter


class FakeClient(BaseLLMClient):
    def __init__(self, name, reply_text="ok", fail=None):
        self.name = name
        self.reply_text = reply_text
        self.fail = fail
        self.chat_calls = 0

    def chat(self, messages, tools=None):
        self.chat_calls += 1
        if self.fail:
            raise self.fail
        return ChatReply(text=f"{self.name}: {self.reply_text}")

    def ping(self):
        if self.fail:
            return False, str(self.fail)
        return True, "OK"


@pytest.fixture
def config(tmp_path):
    cfg = AppConfig.load(tmp_path / "config.json")
    cfg.set_provider_field("gemini", api_key="k1", model="gemini-x")
    cfg.set_provider_field("ollama", model="qwen3:4b")
    cfg.mode = "auto"
    cfg.online_provider = "gemini"
    cfg.local_provider = "ollama"
    return cfg


def make_router(config, fakes):
    return LLMRouter(config, factory=lambda name: fakes[name])


def test_auto_uses_online_when_ok(config):
    fakes = {"gemini": FakeClient("gemini"), "ollama": FakeClient("ollama")}
    router = make_router(config, fakes)
    reply = router.chat([{"role": "user", "content": "hi"}])
    assert reply.text.startswith("gemini")
    assert router.active_name == "gemini"
    assert fakes["ollama"].chat_calls == 0


def test_auto_falls_back_to_local_on_network_error(config):
    fakes = {
        "gemini": FakeClient("gemini", fail=LLMNetworkError("mất mạng")),
        "ollama": FakeClient("ollama"),
    }
    router = make_router(config, fakes)
    reply = router.chat([{"role": "user", "content": "hi"}])
    assert reply.text.startswith("ollama")
    assert router.active_name == "ollama"
    assert any("mất mạng" in e for e in router.last_errors)


def test_auto_falls_back_on_429(config):
    fakes = {
        "gemini": FakeClient("gemini", fail=LLMRateLimitError("429")),
        "ollama": FakeClient("ollama"),
    }
    router = make_router(config, fakes)
    assert router.chat([{"role": "user", "content": "hi"}]).text.startswith("ollama")


def test_offline_mode_never_touches_online(config):
    config.mode = MODE_OFFLINE
    fakes = {"gemini": FakeClient("gemini"), "ollama": FakeClient("ollama")}
    router = make_router(config, fakes)
    reply = router.chat([{"role": "user", "content": "hi"}])
    assert reply.text.startswith("ollama")
    assert fakes["gemini"].chat_calls == 0


def test_online_mode_does_not_fall_back(config):
    config.mode = MODE_ONLINE
    fakes = {"gemini": FakeClient("gemini", fail=LLMNetworkError("chết")),
             "ollama": FakeClient("ollama")}
    router = make_router(config, fakes)
    with pytest.raises(LLMError):
        router.chat([{"role": "user", "content": "hi"}])
    assert fakes["ollama"].chat_calls == 0


def test_auto_skips_online_when_no_api_key(config):
    config.set_provider_field("gemini", api_key="")
    fakes = {"gemini": FakeClient("gemini"), "ollama": FakeClient("ollama")}
    router = make_router(config, fakes)
    reply = router.chat([{"role": "user", "content": "hi"}])
    assert reply.text.startswith("ollama")
    assert fakes["gemini"].chat_calls == 0
    assert any("API key" in e for e in router.last_errors)


def test_all_fail_raises_llm_error(config):
    fakes = {
        "gemini": FakeClient("gemini", fail=LLMNetworkError("x")),
        "ollama": FakeClient("ollama", fail=LLMNetworkError("y")),
    }
    router = make_router(config, fakes)
    with pytest.raises(LLMError) as exc:
        router.chat([{"role": "user", "content": "hi"}])
    assert "gemini" in str(exc.value) and "ollama" in str(exc.value)


def test_tools_are_passed_through(config):
    captured = {}

    class Capturing(FakeClient):
        def chat(self, messages, tools=None):
            captured["tools"] = tools
            return super().chat(messages, tools)

    fakes = {"gemini": Capturing("gemini"), "ollama": FakeClient("ollama")}
    router = make_router(config, fakes)
    spec = ToolSpec("t", "d", {"type": "object"})
    router.chat([{"role": "user", "content": "hi"}], [spec])
    assert captured["tools"][0].name == "t"


def test_check_connection(config):
    fakes = {"gemini": FakeClient("gemini", fail=LLMNetworkError("offline")),
             "ollama": FakeClient("ollama")}
    router = make_router(config, fakes)
    results = router.check_connection()
    assert results["gemini"][0] is False
    assert results["ollama"][0] is True
