"""Test OpenAICompatClient với HTTP giả lập (không cần mạng)."""

from __future__ import annotations

import json

import requests

import pytest

from xiaozhi.llm.base import (
    LLMAuthError,
    LLMNetworkError,
    LLMRateLimitError,
    ToolSpec,
)
from xiaozhi.llm.openai_compat import OpenAICompatClient


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text or (json.dumps(payload) if payload is not None else "")

    def json(self):
        if self._payload is None:
            raise ValueError("không phải JSON")
        return self._payload


class FakeSession:
    def __init__(self, post_response=None, get_response=None, exc=None):
        self.post_response = post_response
        self.get_response = get_response
        self.exc = exc
        self.post_calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.post_calls.append({"url": url, "json": json, "headers": headers})
        if self.exc:
            raise self.exc
        return self.post_response

    def get(self, url, headers=None, timeout=None):
        if self.exc:
            raise self.exc
        return self.get_response


def make_client(session, **kw):
    return OpenAICompatClient(
        name="test",
        base_url="https://api.example.com/v1",
        api_key="KEY",
        model="m1",
        session=session,
        **kw,
    )


def test_chat_parses_text():
    payload = {"choices": [{"message": {"role": "assistant", "content": "Xin chào!"}}]}
    client = make_client(FakeSession(post_response=FakeResponse(payload=payload)))
    reply = client.chat([{"role": "user", "content": "hi"}])
    assert reply.text == "Xin chào!"
    assert reply.tool_calls == []


def test_chat_parses_tool_calls():
    payload = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "c1",
                            "function": {"name": "open_url", "arguments": '{"url": "https://a.com"}'},
                        }
                    ],
                }
            }
        ]
    }
    client = make_client(FakeSession(post_response=FakeResponse(payload=payload)))
    reply = client.chat([{"role": "user", "content": "mở a.com"}])
    assert reply.tool_calls[0].name == "open_url"
    assert reply.tool_calls[0].arguments == {"url": "https://a.com"}


def test_chat_giu_extra_content_thought_signature():
    """Gemini 3.5 gửi thought_signature trong extra_content (message + tool_call)
    — phải giữ nguyên để gửi lại, nếu không API 400 ở vòng tool kế tiếp."""
    payload = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "extra_content": {"google": {"thought_signature": "SIG_MSG"}},
                    "tool_calls": [
                        {
                            "id": "c1",
                            "function": {"name": "get_date", "arguments": "{}"},
                            "extra_content": {"google": {"thought_signature": "SIG_CALL"}},
                        }
                    ],
                }
            }
        ]
    }
    client = make_client(FakeSession(post_response=FakeResponse(payload=payload)))
    reply = client.chat([{"role": "user", "content": "hôm nay ngày mấy?"}])
    assert reply.extra_content == {"google": {"thought_signature": "SIG_MSG"}}
    assert reply.tool_calls[0].extra_content == {"google": {"thought_signature": "SIG_CALL"}}


def test_chat_tin_nhan_thuong_cung_giu_extra_content():
    payload = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "Xin chào!",
                    "extra_content": {"google": {"thought_signature": "SIG"}},
                }
            }
        ]
    }
    client = make_client(FakeSession(post_response=FakeResponse(payload=payload)))
    reply = client.chat([{"role": "user", "content": "hi"}])
    assert reply.text == "Xin chào!"
    assert reply.extra_content == {"google": {"thought_signature": "SIG"}}


def test_chat_khong_co_extra_content_van_binh_thuong():
    payload = {"choices": [{"message": {"role": "assistant", "content": "ok"}}]}
    client = make_client(FakeSession(post_response=FakeResponse(payload=payload)))
    reply = client.chat([{"role": "user", "content": "hi"}])
    assert reply.extra_content is None
    assert reply.tool_calls == []


def test_chat_sends_tools_when_supported():
    payload = {"choices": [{"message": {"content": "ok"}}]}
    session = FakeSession(post_response=FakeResponse(payload=payload))
    client = make_client(session)
    spec = ToolSpec("t1", "mô tả", {"type": "object", "properties": {}})
    client.chat([{"role": "user", "content": "x"}], [spec])
    sent = session.post_calls[0]["json"]
    assert sent["tools"][0]["function"]["name"] == "t1"
    assert session.post_calls[0]["headers"]["Authorization"] == "Bearer KEY"


def test_429_maps_to_rate_limit():
    client = make_client(FakeSession(post_response=FakeResponse(status_code=429, text="hết hạn")))
    with pytest.raises(LLMRateLimitError):
        client.chat([{"role": "user", "content": "x"}])


def test_401_maps_to_auth():
    client = make_client(FakeSession(post_response=FakeResponse(status_code=401, text="sai key")))
    with pytest.raises(LLMAuthError):
        client.chat([{"role": "user", "content": "x"}])


def test_connection_error_maps_to_network():
    client = make_client(FakeSession(exc=requests.ConnectionError("mất mạng")))
    with pytest.raises(LLMNetworkError):
        client.chat([{"role": "user", "content": "x"}])


def test_timeout_maps_to_network():
    client = make_client(FakeSession(exc=requests.Timeout("chậm")))
    with pytest.raises(LLMNetworkError):
        client.chat([{"role": "user", "content": "x"}])


def test_ping_ok_and_fail():
    ok = make_client(FakeSession(get_response=FakeResponse(payload={"data": []})))
    assert ok.ping()[0] is True
    bad = make_client(FakeSession(get_response=FakeResponse(status_code=401, text="sai")))
    ok2, reason = bad.ping()
    assert ok2 is False and "401" in reason
    offline = make_client(FakeSession(exc=requests.ConnectionError("x")))
    ok3, reason3 = offline.ping()
    assert ok3 is False and "không kết nối" in reason3
