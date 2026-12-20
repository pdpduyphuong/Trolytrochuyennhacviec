"""Preset nhà cung cấp LLM + tiện ích kiểm tra kết nối / liệt kê model.

Danh sách model lấy trực tiếp từ endpoint /models của provider để màn hình
Cài đặt luôn hiển thị model đang có hiệu lực với tài khoản của người dùng.
"""

from __future__ import annotations

import logging
from pathlib import Path

import requests

from xiaozhi.llm.base import BaseLLMClient, LLMError
from xiaozhi.llm.mock_client import MockLLMClient
from xiaozhi.llm.openai_compat import OpenAICompatClient
from xiaozhi.llm.prompt_tools import PromptToolsClient

log = logging.getLogger(__name__)

# Nhãn hiển thị trong Cài đặt (không dùng để gọi API — base_url nằm trong config)
PRESETS: dict[str, dict[str, str]] = {
    "gemini": {
        "label": "Google Gemini (AI Studio)",
        "site": "https://aistudio.google.com/app/apikey",
    },
    "groq": {"label": "Groq (free tier)", "site": "https://console.groq.com/keys"},
    "openrouter": {"label": "OpenRouter", "site": "https://openrouter.ai/keys"},
    "ollama": {"label": "Ollama (local, máy tính)", "site": "https://ollama.com"},
    "openai": {"label": "OpenAI", "site": "https://platform.openai.com/api-keys"},
    "mock": {"label": "Mô phỏng (offline, không cần key)", "site": ""},
}


def build_client(
    name: str,
    cfg: dict,
    api_key: str = "",
    force_prompt_tools: bool = False,
) -> BaseLLMClient:
    """Tạo client từ dict cấu hình trong config.providers[name]."""
    if name == "mock":
        return MockLLMClient()
    if name == "llamacpp":
        # Local nhúng: không có base_url/api_key — tool calling nhờ prompt JSON
        from xiaozhi.llm.llamacpp import LlamaCppClient

        return PromptToolsClient(LlamaCppClient(cfg))
    # cfg là dict CỦA provider (base_url/api_key/model...) — không kiểm tra
    # `name in cfg` (sai: tên provider không bao giờ là khoá của dict con →
    # mọi provider thật từng bị từ chối). Chỉ báo lỗi khi cfg rỗng/thiếu URL.
    if not isinstance(cfg, dict) or not cfg:
        raise LLMError(f"Chưa có cấu hình cho nhà cung cấp: {name}")
    if not str(cfg.get("base_url", "")).strip():
        raise LLMError(f"Chưa có base_url cho nhà cung cấp: {name}")
    client: BaseLLMClient = OpenAICompatClient(
        name=name,
        base_url=str(cfg.get("base_url", "")),
        api_key=api_key,
        model=str(cfg.get("model", "")),
        supports_tools=bool(cfg.get("supports_tools", True)) and not force_prompt_tools,
    )
    if force_prompt_tools or not cfg.get("supports_tools", True):
        client = PromptToolsClient(client)
    return client


def list_models(name: str, cfg: dict, api_key: str) -> list[str]:
    """GET /models của provider — dùng cho nút 'Kiểm tra kết nối' trong Cài đặt."""
    if name == "llamacpp":
        # local: không có endpoint — liệt kê tên file GGUF đang cấu hình
        model = str(cfg.get("model") or "")
        return [Path(model).name] if model else []
    base_url = str(cfg.get("base_url", "")).rstrip("/") + "/"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        resp = requests.get(base_url + "models", headers=headers, timeout=15)
    except requests.RequestException as exc:
        raise LLMError(f"[{name}] không kết nối được: {exc}") from exc
    if resp.status_code >= 400:
        raise LLMError(f"[{name}] HTTP {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    items = data.get("data") if isinstance(data, dict) else data
    ids: list[str] = []
    for item in items or []:
        if isinstance(item, dict) and item.get("id"):
            ids.append(str(item["id"]))
        elif isinstance(item, str):
            ids.append(item)
    return sorted(ids)
