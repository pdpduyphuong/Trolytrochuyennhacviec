"""Test llama.cpp nhúng (GĐ 13): hàm thuần + tích hợp THẬT (tự skip nếu thiếu file).

Integration test nạp llama.dll + GGUF thật nếu có (máy dev:
%TEMP%\\llamacpp_dev\\win\\llama.dll + qwen3-0.6b-q4_k_m.gguf, hoặc env
XIAOZHI_LLAMACPP_DEV trỏ thư mục chứa chúng) — máy thường sẽ skip.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from xiaozhi.config import AppConfig, CONFIG_FILE_NAME
from xiaozhi.llm.base import ToolSpec
from xiaozhi.llm.llamacpp import (
    LlamaCppClient,
    _normalize,
    _strip_think,
    find_lib_dir,
)
from xiaozhi.llm.prompt_tools import PromptToolsClient
from xiaozhi.llm.router import LLMRouter

DEV = Path(os.environ.get("XIAOZHI_LLAMACPP_DEV") or Path(os.environ.get("TEMP", ".")) / "llamacpp_dev")
HAS_DEV = (DEV / "win" / "llama.dll").is_file() and (DEV / "qwen3-0.6b-q4_k_m.gguf").is_file()
requires_dev = pytest.mark.skipif(not HAS_DEV, reason="thiếu llama.dll/GGUF dev (XIAOZHI_LLAMACPP_DEV)")


def _cfg(**over) -> dict:
    cfg = {
        "model": str(DEV / "qwen3-0.6b-q4_k_m.gguf"),
        "lib_dir": str(DEV / "win"),
    }
    cfg.update(over)
    return cfg


# -- Hàm thuần ---------------------------------------------------------------
def test_normalize_chuan_hoa_messages():
    msgs = _normalize([
        {"role": "system", "content": "bạn là Xiaozhi"},
        {"role": "user", "content": [{"type": "text", "text": "xin"}, {"type": "text", "text": "chào"}]},
        {"role": "assistant", "content": "hi"},          # giữ
        {"role": "assistant", "content": "", "tool_calls": []},  # rỗng -> bỏ
        {"role": "tool", "content": "14:30", "name": "get_time"},
        {"role": "weird", "content": "x"},               # role lạ -> bỏ
    ])
    assert msgs[0] == ("system", "bạn là Xiaozhi")
    assert msgs[1] == ("user", "xin\nchào")   # content list gộp text
    assert msgs[2] == ("assistant", "hi")
    assert msgs[3][0] == "user" and "get_time" in msgs[3][1] and "14:30" in msgs[3][1]
    assert len(msgs) == 4


def test_normalize_text_thong_thuong_khong_list():
    assert _normalize([{"role": "user", "content": "a"}]) == [("user", "a")]
    assert _normalize([]) == []


def test_strip_think_cat_phan_suy_nghi():
    assert _strip_think("_intro <think>suy nghĩ quá nhiều </think>đáp án cuối") == "đáp án cuối"
    assert _strip_think("không có marker") == "không có marker"
    assert _strip_think("<think>chỉ marker mở") == "chỉ marker mở"


def test_find_lib_dir_thu_muc_khong_co_file(tmp_path):
    # không ném lỗi; nếu trả về thì file phải tồn tại thật
    out = find_lib_dir({"lib_dir": str(tmp_path / "khong-ton-tai")})
    assert out is None or (out / ("llama.dll" if os.name == "nt" else "libllama.so")).is_file()


def test_ping_bao_ro_khi_thieu(monkeypatch):
    monkeypatch.setattr(LlamaCppClient, "__init__", lambda self, cfg: None)
    c = LlamaCppClient({})
    c.cfg = {}
    c.model_path = ""
    ok, msg = c.ping()
    assert not ok and "chưa cấu hình" in msg

    c.model_path = str(Path(os.environ.get("TEMP", ".")) / "khong-co.gguf")
    ok, msg = c.ping()
    assert not ok and "không thấy file model" in msg


# -- Tích hợp config / presets / router ---------------------------------------
def test_config_co_provider_llamacpp():
    from xiaozhi.config import DEFAULT_PROVIDERS

    p = DEFAULT_PROVIDERS["llamacpp"]
    assert p["supports_tools"] is False   # -> router bọc PromptToolsClient
    assert p["base_url"] == ""            # không phải HTTP


def test_config_migration_android_chon_llamacpp(tmp_path, monkeypatch):
    """Config cũ trên Android có local_provider=ollama -> tự chuyển sang llamacpp."""
    path = tmp_path / CONFIG_FILE_NAME
    path.write_text('{"local_provider": "ollama"}', encoding="utf-8")
    monkeypatch.setattr(sys, "platform", "android")
    cfg = AppConfig.load(path)
    assert cfg.local_provider == "llamacpp"


def test_build_client_llamacpp_boc_prompt_tools():
    from xiaozhi.llm.presets import build_client

    # KHÔNG cần base_url (khác mọi provider HTTP)
    client = build_client("llamacpp", _cfg())
    assert isinstance(client, PromptToolsClient)
    assert isinstance(client.inner, LlamaCppClient)


def test_list_models_llamacpp():
    from xiaozhi.llm.presets import list_models

    assert list_models("llamacpp", {"model": "/data/x/qwen.gguf"}, "") == ["qwen.gguf"]
    assert list_models("llamacpp", {"model": ""}, "") == []


def test_router_bo_qua_llamacpp_khi_thieu_model(tmp_path):
    cfg = AppConfig.load(tmp_path / CONFIG_FILE_NAME)
    cfg.mode = "offline"
    cfg.local_provider = "llamacpp"
    router = LLMRouter(cfg)
    assert "chưa có file model" in (router._skippable("llamacpp") or "")

    cfg.set_provider_field("llamacpp", model=str(tmp_path / "khong.gguf"))
    assert "không thấy file model" in (router._skippable("llamacpp") or "")

    # file model giả lập tồn tại -> dùng được (lib sẽ kiểm tra lúc chat/ping)
    fake = tmp_path / "mo.gguf"
    fake.write_bytes(b"GGUF")
    cfg.set_provider_field("llamacpp", model=str(fake))
    assert router._skippable("llamacpp") is None


def test_prompt_tools_json_cho_local():
    """Local không có function calling thật -> PromptToolsClient parse JSON."""
    from xiaozhi.llm.base import ChatReply
    from xiaozhi.llm.mock_client import MockLLMClient

    class FakeJSON(MockLLMClient):
        def chat(self, messages, tools=None):
            return ChatReply(text='{"tool": "get_time", "args": {}}')

    pc = PromptToolsClient(FakeJSON())
    out = pc.chat([{"role": "user", "content": "mấy giờ"}],
                  tools=[ToolSpec("get_time", "lấy giờ", {"type": "object", "properties": {}})])
    assert [t.name for t in out.tool_calls] == ["get_time"]


# -- Tích hợp THẬT (cần llama.dll + GGUF) -------------------------------------
@requires_dev
def test_llamacpp_chat_thattai_windows():
    c = LlamaCppClient(_cfg(max_tokens=200))
    ok, msg = c.ping()
    assert ok, msg

    r1 = c.chat([{"role": "user", "content": "Xin chào, bạn là ai? Trả lời 1 câu ngắn."}])
    assert isinstance(r1.text, str) and len(r1.text) > 3
    assert "Okay" not in r1.text[:20]  # /no_think: không lộ reasoning

    # lượt 2: tái sử dụng KV cache (prefix match)
    r2 = c.chat([
        {"role": "user", "content": "Xin chào, bạn là ai? Trả lời 1 câu ngắn."},
        {"role": "assistant", "content": r1.text},
        {"role": "user", "content": "1 + 1 = ? Trả lời số."},
    ])
    assert len(r2.text) > 0
    c.close()


@requires_dev
def test_llamacpp_tool_call_qua_prompt_json():
    from xiaozhi.llm.presets import build_client

    client = build_client("llamacpp", _cfg(max_tokens=300))
    tools = [ToolSpec("get_time", "Lấy giờ hiện tại", {"type": "object", "properties": {}})]
    out = client.chat(
        [{"role": "user", "content": "Hãy dùng công cụ lấy giờ hiện tại giúp tôi."}],
        tools=tools,
    )
    # model tuân theo prompt JSON -> có tool_calls; không thì text rỗng cũng là lỗi
    assert [t.name for t in out.tool_calls] == ["get_time"], f"không gọi tool: {out.text!r}"


# -- Fix backend Android (GD 17) -------------------------------------------------
class _FakeFn:
    """Giả hàm ctypes: cho gán argtypes/restype và gọi được."""

    def __init__(self, calls: list):
        self.argtypes = None
        self.restype = None
        self._calls = calls

    def __call__(self):
        self._calls.append("load_all")


def _obj_with_sym(calls: list):
    o = type("O", (), {})()
    o.ggml_backend_load_all = _FakeFn(calls)
    return o


def test_load_backends_android_dung_libggml_co_symbol(monkeypatch):
    """Symbol o libggml.so (run14 hardcode libggml-base.so -> undefined symbol)."""
    import xiaozhi.llm.llamacpp as lc

    monkeypatch.setattr(sys, "platform", "android")
    monkeypatch.setattr(lc, "_backends_loaded", False)
    loaded: list = []
    called: list = []

    def fake_cdll(name, mode=0):
        loaded.append(name)
        if name == "libggml.so":
            return _obj_with_sym(called)
        return object()  # libggml-base: khong co symbol

    monkeypatch.setattr(lc.ctypes, "CDLL", fake_cdll)
    lc._load_backends({})
    assert loaded == ["libggml.so"]
    assert called == ["load_all"]


def test_load_backends_android_fallback_sau_libggml_loi(monkeypatch):
    """libggml.so loi tai -> van thu tiep libggml-base.so."""
    import xiaozhi.llm.llamacpp as lc

    monkeypatch.setattr(sys, "platform", "android")
    monkeypatch.setattr(lc, "_backends_loaded", False)
    called: list = []

    def fake_cdll(name, mode=0):
        if name == "libggml.so":
            raise OSError("khong tai duoc")
        return _obj_with_sym(called)

    monkeypatch.setattr(lc.ctypes, "CDLL", fake_cdll)
    lc._load_backends({})
    assert called == ["load_all"]


def test_load_backends_android_thieu_symbol_bao_loi_ro(monkeypatch):
    import xiaozhi.llm.llamacpp as lc

    monkeypatch.setattr(sys, "platform", "android")
    monkeypatch.setattr(lc, "_backends_loaded", False)
    monkeypatch.setattr(lc.ctypes, "CDLL", lambda name, mode=0: object())
    with pytest.raises(lc.LLMError, match="backend CPU"):
        lc._load_backends({})
