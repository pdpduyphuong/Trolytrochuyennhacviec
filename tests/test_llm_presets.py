"""Test build_client (preset provider) — regression: mọi provider thật từng bị từ chối.

Bug cũ ở `presets.build_client`: `if name not in cfg` kiểm tra tên provider trong
dict CỦA provider đó (base_url/api_key/model...) → luôn "không có" → chỉ mock chạy được.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from xiaozhi.config import DEFAULT_PROVIDERS, AppConfig
from xiaozhi.llm.base import LLMError
from xiaozhi.llm.mock_client import MockLLMClient
from xiaozhi.llm.openai_compat import OpenAICompatClient
from xiaozhi.llm.presets import build_client
from xiaozhi.llm.prompt_tools import PromptToolsClient
from xiaozhi.llm.router import LLMRouter


def test_build_client_gemini_that_khong_nang_nua():
    """Provider thật (dict con của providers) phải build được client — regression."""
    cfg = dict(DEFAULT_PROVIDERS["gemini"])
    client = build_client("gemini", cfg, api_key="AIzaFakeKey")
    assert isinstance(client, OpenAICompatClient)
    assert client.name == "gemini"
    assert client.base_url.startswith("https://generativelanguage.googleapis.com/")
    assert client.model == "gemini-3.5-flash-lite"
    assert client.api_key == "AIzaFakeKey"


def test_build_client_moi_provider_mac_dinh_deu_build_duoc():
    for name, cfg in DEFAULT_PROVIDERS.items():
        if name == "mock":
            continue
        client = build_client(name, dict(cfg), api_key="k")
        if name == "llamacpp":
            # local nhúng: không phải OpenAI-compat — bọc PromptToolsClient (prompt JSON)
            from xiaozhi.llm.llamacpp import LlamaCppClient

            assert isinstance(client, PromptToolsClient) and isinstance(client.inner, LlamaCppClient)
            continue
        assert isinstance(client, OpenAICompatClient), name


def test_build_client_config_rong_bao_loi():
    with pytest.raises(LLMError, match="Chưa có cấu hình"):
        build_client("groq", {})


def test_build_client_thieu_base_url_bao_loi():
    with pytest.raises(LLMError, match="base_url"):
        build_client("gemini", {"model": "gemini-2.5-flash"})


def test_build_client_mock_van_chay_khong_can_config():
    assert isinstance(build_client("mock", {}), MockLLMClient)


def test_router_client_gemini_tao_duoc_client(tmp_path: Path, monkeypatch):
    """LLMRouter phải tạo được client Gemini từ config mặc định (không network)."""
    monkeypatch.delenv("XIAOZHI_API_KEY_GEMINI", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    config = AppConfig.load(tmp_path / "khong-ton-tai.json")
    assert config.online_provider == "gemini"
    router = LLMRouter(config)
    client = router.client("gemini")
    assert isinstance(client, OpenAICompatClient)
    assert config.api_key_for("gemini") == ""
