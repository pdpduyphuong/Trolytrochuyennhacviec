"""LLM Router: chọn provider theo chế độ và tự động fallback.

3 chế độ (config.mode):
- "auto"   : có mạng -> provider online; lỗi mạng/429/key sai -> provider local
- "online" : chỉ provider online (Gemini...)
- "offline": chỉ provider local (Ollama / llama.cpp)
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from xiaozhi.config import MODE_AUTO, MODE_OFFLINE, MODE_ONLINE, AppConfig
from xiaozhi.llm.base import (
    BaseLLMClient,
    ChatReply,
    LLMAuthError,
    LLMError,
    LLMNetworkError,
    LLMRateLimitError,
    Message,
    ToolSpec,
)
from xiaozhi.llm.presets import build_client

log = logging.getLogger(__name__)

# Lỗi được phép fallback sang provider kế tiếp trong chế độ auto
_FALLBACK_ERRORS = (LLMNetworkError, LLMRateLimitError, LLMAuthError)

ClientFactory = Callable[[str], BaseLLMClient]


class LLMRouter:
    def __init__(self, config: AppConfig, factory: ClientFactory | None = None):
        self.config = config
        self._factory = factory
        self._cache: dict[str, BaseLLMClient] = {}
        self.active_name: str = ""
        self.last_errors: list[str] = []

    # -- Xây dựng client ---------------------------------------------------
    def _make(self, name: str) -> BaseLLMClient:
        if self._factory:
            return self._factory(name)
        if name == "mock":
            return build_client("mock", {})
        cfg = self.config.provider(name)
        return build_client(name, cfg, api_key=self.config.api_key_for(name))

    def client(self, name: str) -> BaseLLMClient:
        if name not in self._cache:
            self._cache[name] = self._make(name)
        return self._cache[name]

    def invalidate(self, name: str | None = None) -> None:
        """Xóa cache client (gọi sau khi người dùng sửa cài đặt)."""
        if name is None:
            self._cache.clear()
        else:
            self._cache.pop(name, None)

    # -- Chuỗi thử -----------------------------------------------------------
    def _chain(self) -> list[str]:
        mode = self.config.mode
        online = self.config.online_provider
        local = self.config.local_provider
        if mode == MODE_OFFLINE:
            return [local]
        if mode == MODE_ONLINE:
            return [online]
        chain = [online]
        if local != online:
            chain.append(local)
        return chain

    def _skippable(self, name: str) -> str | None:
        """Trả lý do bỏ qua provider này (None = dùng được)."""
        if name == "mock":
            return None
        try:
            cfg = self.config.provider(name)
        except KeyError as exc:
            return str(exc)
        if name == "llamacpp":
            # local nhúng: không cần base_url/key — chỉ cần file GGUF
            model = str(cfg.get("model") or "").strip()
            if not model:
                return "chưa có file model local (llama.cpp)"
            if not Path(model).expanduser().is_file():
                return f"không thấy file model: {model}"
            return None
        if not cfg.get("base_url"):
            return "chưa có base_url"
        if name != "ollama" and not self.config.api_key_for(name):
            return "chưa có API key"
        if name == "ollama" and not cfg.get("model"):
            return "chưa chọn model local (Ollama)"
        return None

    # -- Gọi ----------------------------------------------------------------
    def chat(self, messages: list[Message], tools: list[ToolSpec] | None = None) -> ChatReply:
        self.last_errors = []
        chain = self._chain()
        tried: list[str] = []
        for name in chain:
            skip = self._skippable(name)
            if skip:
                self.last_errors.append(f"{name}: bỏ qua ({skip})")
                log.info("Bỏ qua %s: %s", name, skip)
                continue
            client = self.client(name)
            try:
                reply = client.chat(messages, tools)
                self.active_name = name
                return reply
            except _FALLBACK_ERRORS as exc:
                self.last_errors.append(f"{name}: {exc}")
                log.warning("LLM %s lỗi (%s) — thử provider kế tiếp", name, exc)
                self.invalidate(name)
        detail = "; ".join(self.last_errors) or "không có provider nào"
        raise LLMError(f"Không gọi được LLM nào ({self.config.mode}): {detail}")

    # -- Kiểm tra kết nối -----------------------------------------------------
    def check_connection(self) -> dict[str, tuple[bool, str]]:
        """Ping mọi provider đang cấu hình — trả {tên: (ok, lý do)}."""
        results: dict[str, tuple[bool, str]] = {}
        for name in self._chain():
            try:
                results[name] = self.client(name).ping()
            except LLMError as exc:
                results[name] = (False, str(exc))
            except Exception as exc:  # pragma: no cover - phòng hụt dự kiến
                results[name] = (False, f"lỗi không mong đợi: {exc}")
        return results
