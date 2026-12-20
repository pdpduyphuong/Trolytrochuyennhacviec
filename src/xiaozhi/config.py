"""Nạp và lưu cấu hình trợ lý (JSON trong thư mục dữ liệu người dùng).

- Không bao giờ hardcode API key ở đây: key do người dùng nhập, lưu trong file
  cấu hình cục bộ (đã có trong .gitignore) hoặc biến môi trường XIAOZHI_API_KEY.
- XIAOZHI_DATA_DIR cho phép đổi thư mục dữ liệu (dùng cho test và portable app).
"""

from __future__ import annotations

import json
import logging
import os
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

CONFIG_FILE_NAME = "config.json"

# Các chế độ của LLM Router (xem llm/router.py)
MODE_AUTO = "auto"       # có mạng -> provider online, lỗi/tắt mạng -> local
MODE_ONLINE = "online"   # chỉ provider online (Gemini...)
MODE_OFFLINE = "offline"  # chỉ local (Ollama / llama.cpp)

DEFAULT_PROVIDERS: dict[str, dict[str, Any]] = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "api_key": "",
        # Google chặn gemini-2.5-flash cho user mới (404 thật); gemini-3.5-flash
        # treo >40s khi thử (19/12) → lite ổn định (0.8s) và được Google khuyến nghị
        "model": "gemini-3.5-flash-lite",
        "supports_tools": True,
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key": "",
        "model": "llama-3.3-70b-versatile",
        "supports_tools": True,
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "model": "",
        "supports_tools": True,
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "api_key": "ollama",
        "model": "",
        "supports_tools": True,
    },
    # llama.cpp nhúng (local, không cần mạng) — model = đường dẫn file GGUF;
    # lib_dir rỗng = tự tìm (cạnh exe / cạnh model). tools không gọi trực tiếp,
    # router bọc PromptToolsClient (prompt JSON).
    "llamacpp": {
        "base_url": "",
        "api_key": "",
        "model": "",
        "lib_dir": "",
        "n_ctx": 4096,
        "max_tokens": 512,
        "temperature": 0.7,
        "supports_tools": False,
    },
    "mock": {
        "base_url": "",
        "api_key": "",
        "model": "mock",
        "supports_tools": True,
    },
}


def default_data_dir() -> Path:
    """Thư mục dữ liệu: %APPDATA%/Xiaozhi (Windows), app private dir (Android), ~/.xiaozhi (khác)."""
    env = os.environ.get("XIAOZHI_DATA_DIR")
    if env:
        return Path(env)
    if sys.platform == "android":
        # p4a đặt ANDROID_PRIVATE = /data/data/<gói>/files; fallback về thư mục app/ cwd
        private = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_ARGUMENT")
        if private:
            return Path(private) / "xiaozhi"
        return Path.cwd() / "xiaozhi"
    if os.name == "nt":
        root = os.environ.get("APPDATA") or str(Path.home())
        return Path(root) / "Xiaozhi"
    return Path.home() / ".xiaozhi"


def local_models_dir() -> Path:
    """Thu muc chua file model GGUF tai ve (dung cho llama.cpp nhung)."""
    d = default_data_dir() / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _deep_merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    """Gộp extra vào base (ghi đè theo khoá, giữ khoá mặc định còn thiếu)."""
    out = deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


class AppConfig:
    """Cấu hình ứng dụng: nhà cung cấp LLM, chế độ mạng, STT/TTS."""

    def __init__(self, data: dict[str, Any], path: Path):
        self._data = data
        self.path = path

    # -- Nạp / lưu ---------------------------------------------------------
    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        path = path or (default_data_dir() / CONFIG_FILE_NAME)
        data: dict[str, Any] = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("config không phải object JSON")
            except (OSError, ValueError) as exc:
                log.warning("Không đọc được %s (%s) — dùng cấu hình mặc định", path, exc)
                data = {}
        merged = _deep_merge(cls._defaults(), data)
        # migration: config cũ trên Android chọn Ollama (không chạy được) → llama.cpp
        if sys.platform == "android" and merged.get("local_provider") == "ollama":
            merged["local_provider"] = "llamacpp"
        return cls(merged, path)

    @classmethod
    def _defaults(cls) -> dict[str, Any]:
        # Android không có Ollama → local mặc định = llama.cpp nhúng
        local = "llamacpp" if sys.platform == "android" else "ollama"
        return {
            "mode": MODE_AUTO,
            "online_provider": "gemini",
            "local_provider": local,
            "providers": deepcopy(DEFAULT_PROVIDERS),
            "stt": {
                # "gemini" = native generateContent (dùng chung key LLM);
                # "openai" = /audio/transcriptions (Groq/OpenAI)
                "provider": "gemini",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key": "",
                "model": "",  # rỗng = mặc định theo provider (gemini/whisper-1)
            },
            "tts": {
                "voice": "vi-VN-HoaiMyNeural",
                "enabled": True,
            },
            "assistant": {
                "max_tool_rounds": 5,
                "system_prompt": (
                    "Bạn là Xiaozhi, trợ lý AI tiếng Việt. Trả lời ngắn gọn, thân thiện. "
                    "Dùng công cụ được cung cấp khi phù hợp (mở web, mở ứng dụng, nhắc việc)."
                ),
            },
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        tmp.replace(self.path)
        log.debug("Đã lưu cấu hình %s", self.path)

    # -- Truy cập ----------------------------------------------------------
    @property
    def mode(self) -> str:
        return self._data.get("mode", MODE_AUTO)

    @mode.setter
    def mode(self, value: str) -> None:
        if value not in (MODE_AUTO, MODE_ONLINE, MODE_OFFLINE):
            raise ValueError(f"Chế độ không hợp lệ: {value}")
        self._data["mode"] = value

    @property
    def online_provider(self) -> str:
        return self._data.get("online_provider", "gemini")

    @online_provider.setter
    def online_provider(self, value: str) -> None:
        self._data["online_provider"] = value

    @property
    def local_provider(self) -> str:
        return self._data.get("local_provider", "ollama")

    @local_provider.setter
    def local_provider(self, value: str) -> None:
        self._data["local_provider"] = value

    @property
    def providers(self) -> dict[str, dict[str, Any]]:
        return self._data["providers"]

    def provider(self, name: str) -> dict[str, Any]:
        if name not in self._data["providers"]:
            raise KeyError(f"Nhà cung cấp chưa biết: {name}")
        return self._data["providers"][name]

    def set_provider_field(self, name: str, **fields: Any) -> None:
        cfg = self.provider(name)
        unknown = set(fields) - {"base_url", "api_key", "model", "supports_tools"}
        if unknown:
            raise KeyError(f"Trường không hợp lệ: {unknown}")
        cfg.update(fields)

    @property
    def stt(self) -> dict[str, Any]:
        return self._data["stt"]

    def effective_stt(self) -> dict[str, Any]:
        """Cấu hình STT đã resolve key: nếu STT dùng Gemini mà chưa có key
        riêng thì dùng chung key LLM Gemini (user chỉ dán một key duy nhất)."""
        stt = deepcopy(self._data["stt"])
        if (
            str(stt.get("provider") or "").lower() == "gemini"
            and not str(stt.get("api_key") or "").strip()
        ):
            stt["api_key"] = self.api_key_for("gemini")
        return stt

    @property
    def tts(self) -> dict[str, Any]:
        return self._data["tts"]

    @property
    def assistant(self) -> dict[str, Any]:
        return self._data["assistant"]

    # -- Key từ môi trường (ưu tiên hơn file) -----------------------------
    def api_key_for(self, provider_name: str) -> str:
        env = os.environ.get(f"XIAOZHI_API_KEY_{provider_name.upper()}")
        if env:
            return env
        if provider_name == "gemini" and os.environ.get("GEMINI_API_KEY"):
            return os.environ["GEMINI_API_KEY"]
        return str(self.provider(provider_name).get("api_key") or "")

    def as_dict(self) -> dict[str, Any]:
        return deepcopy(self._data)
