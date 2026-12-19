"""Client HTTP thuần gọi endpoint OpenAI-compatible (/chat/completions).

Dùng `requests` (không phụ thuộc SDK) nên hoạt động với Gemini, Groq,
OpenRouter, OpenAI, DeepSeek, Ollama... chỉ bằng cách đổi base_url.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import requests

from xiaozhi.llm.base import (
    BaseLLMClient,
    ChatReply,
    LLMAuthError,
    LLMError,
    LLMNetworkError,
    LLMRateLimitError,
    Message,
    ToolCall,
    ToolSpec,
)

log = logging.getLogger(__name__)


def _map_http_error(resp: requests.Response) -> LLMError:
    body = resp.text[:300]
    if resp.status_code == 429:
        return LLMRateLimitError(f"429 hết hạn mức: {body}")
    if resp.status_code in (401, 403):
        return LLMAuthError(f"{resp.status_code} key không hợp lệ: {body}")
    return LLMNetworkError(f"HTTP {resp.status_code}: {body}")


class OpenAICompatClient(BaseLLMClient):
    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        supports_tools: bool = True,
        timeout: float = 60.0,
        session: requests.Session | None = None,
    ):
        if not base_url:
            raise LLMError(f"[{name}] thiếu base_url")
        self.name = name
        self.base_url = base_url.rstrip("/") + "/"
        self.api_key = api_key
        self.model = model
        self.supports_tools = supports_tools
        self.timeout = timeout
        self._session = session or requests.Session()

    # -- HTTP ---------------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = self.base_url + path
        try:
            resp = self._session.post(
                url, json=payload, headers=self._headers(), timeout=self.timeout
            )
        except requests.Timeout as exc:
            raise LLMNetworkError(f"[{self.name}] timeout: {exc}") from exc
        except requests.RequestException as exc:
            raise LLMNetworkError(f"[{self.name}] không có mạng/lỗi kết nối: {exc}") from exc
        if resp.status_code >= 400:
            raise _map_http_error(resp)
        try:
            return resp.json()
        except ValueError as exc:
            raise LLMNetworkError(f"[{self.name}] phản hồi không phải JSON") from exc

    # -- API ----------------------------------------------------------------
    def chat(self, messages: list[Message], tools: list[ToolSpec] | None = None) -> ChatReply:
        if not self.model:
            raise LLMError(f"[{self.name}] chưa chọn model")
        payload: dict[str, Any] = {"model": self.model, "messages": messages}
        if tools and self.supports_tools:
            payload["tools"] = [t.to_openai() for t in tools]
            payload["tool_choice"] = "auto"

        data = self._post("chat/completions", payload)
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMNetworkError(f"[{self.name}] thiếu choices trong phản hồi") from exc

        text = message.get("content") or ""
        if isinstance(text, list):  # một số provider trả mảng segment
            text = "".join(
                seg.get("text", "") if isinstance(seg, dict) else str(seg) for seg in text
            )

        calls: list[ToolCall] = []
        for raw in message.get("tool_calls") or []:
            fn = raw.get("function", {})
            args_raw = fn.get("arguments") or "{}"
            try:
                args = json.loads(args_raw) if isinstance(args_raw, str) else dict(args_raw)
            except ValueError:
                args = {"_raw": args_raw}
            calls.append(
                ToolCall(
                    id=raw.get("id", ""),
                    name=fn.get("name", ""),
                    arguments=args,
                    # Gemini gắn thought_signature vào extra_content của tool_call
                    extra_content=raw.get("extra_content") or None,
                )
            )
        return ChatReply(
            text=str(text),
            tool_calls=calls,
            extra_content=message.get("extra_content") or None,
        )

    def ping(self) -> tuple[bool, str]:
        try:
            resp = self._session.get(
                self.base_url + "models", headers=self._headers(), timeout=15
            )
        except requests.RequestException as exc:
            return False, f"không kết nối được: {exc}"
        if resp.status_code == 404:
            # một số endpoint không có /models — vẫn coi là OK nếu có key/model
            return True, "OK (endpoint không có /models)"
        if resp.status_code >= 400:
            err = _map_http_error(resp)
            return False, str(err)
        return True, "OK"
