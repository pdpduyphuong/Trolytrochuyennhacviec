"""STT (speech-to-text): nhận file WAV -> văn bản.

- Online: endpoint OpenAI-compatible `/audio/transcriptions`
  (Groq whisper, OpenAI whisper — cấu hình trong config["stt"]).
- Offline: guard import `faster-whisper` (chưa cài -> báo rõ để UI gõ chữ).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import requests

from xiaozhi.llm.base import LLMAuthError, LLMError, LLMNetworkError, LLMRateLimitError

log = logging.getLogger(__name__)


class STTError(LLMError):
    pass


def transcribe(wav_path: Path, stt_config: dict[str, Any], timeout: float = 60.0) -> str:
    """Gửi file lên endpoint STT, trả văn bản."""
    wav_path = Path(wav_path)
    if not wav_path.exists():
        raise STTError(f"Không thấy file âm thanh: {wav_path}")

    base_url = str(stt_config.get("base_url", "")).rstrip("/")
    if not base_url:
        raise STTError("Chưa cấu hình địa chỉ STT (config.stt.base_url)")
    model = str(stt_config.get("model") or "whisper-1")
    api_key = str(stt_config.get("api_key") or "")
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    try:
        with open(wav_path, "rb") as fh:
            resp = requests.post(
                f"{base_url}/audio/transcriptions",
                headers=headers,
                files={"file": (wav_path.name, fh, "audio/wav")},
                data={"model": model},
                timeout=timeout,
            )
    except requests.Timeout as exc:
        raise LLMNetworkError(f"STT timeout: {exc}") from exc
    except requests.RequestException as exc:
        raise LLMNetworkError(f"STT không có mạng: {exc}") from exc

    if resp.status_code == 429:
        raise LLMRateLimitError(f"STT 429: {resp.text[:200]}")
    if resp.status_code in (401, 403):
        raise LLMAuthError(f"STT key không hợp lệ: {resp.text[:200]}")
    if resp.status_code >= 400:
        raise STTError(f"STT HTTP {resp.status_code}: {resp.text[:200]}")

    try:
        data = resp.json()
    except ValueError as exc:
        raise STTError("Phản hồi STT không phải JSON") from exc
    text = data.get("text") if isinstance(data, dict) else None
    if text is None:
        raise STTError(f"Thiếu trường 'text': {data}")
    log.info("STT: %r", str(text)[:80])
    return str(text).strip()


def transcribe_offline(wav_path: Path, model_size: str = "small") -> str:
    """STT cục bộ bằng faster-whisper (chưa cài trong môi trường mặc định)."""
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
    except ImportError as exc:
        raise STTError(
            "STT offline cần cài faster-whisper: pip install faster-whisper "
            "(hoặc dùng STT online qua Groq/Gemini)"
        ) from exc
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(wav_path), language="vi")
    return "".join(seg.text for seg in segments).strip()
