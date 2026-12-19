"""STT (speech-to-text): nhận file âm thanh -> văn bản.

- Online 1 (mặc định): **Gemini native** `generateContent` + `inline_data`
  (cùng key với LLM — endpoint OpenAI-compat `/audio/transcriptions` của Gemini
  KHÔNG tồn tại, đã test thật 404).
- Online 2: endpoint OpenAI-compatible `/audio/transcriptions`
  (Groq whisper, OpenAI whisper — cấu hình `stt.provider = "openai"`).
- Offline: guard import `faster-whisper` (chưa cài -> báo rõ để UI gõ chữ).
"""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import Any

import requests

from xiaozhi.llm.base import LLMAuthError, LLMError, LLMNetworkError, LLMRateLimitError

log = logging.getLogger(__name__)

# Provider STT (config["stt"]["provider"])
STT_PROVIDER_GEMINI = "gemini"   # native generateContent — dùng chung key Gemini
STT_PROVIDER_OPENAI = "openai"   # /audio/transcriptions (Groq, OpenAI...)

DEFAULT_GEMINI_STT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OPENAI_STT_MODEL = "whisper-1"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_STT_PROMPT = (
    "Transcribe chính xác tiếng Việt (và ngôn ngữ khác) trong đoạn âm thanh này. "
    "Chỉ trả về phần chữ nói, không giải thích, không thêm tiêu đề."
)

# Đuôi file -> MIME (Android ghi .m4a/AAC, PC ghi .wav, có thể có mp3)
MIME_BY_SUFFIX = {
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".mpga": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".webm": "audio/webm",
    ".flac": "audio/flac",
    ".amr": "audio/amr",
}


class STTError(LLMError):
    pass


def mime_of(path: Path | str) -> str:
    """MIME theo đuôi file (mặc định audio/wav)."""
    return MIME_BY_SUFFIX.get(Path(path).suffix.lower(), "audio/wav")


def transcribe(wav_path: Path, stt_config: dict[str, Any], timeout: float = 60.0) -> str:
    """Gửi file âm thanh lên STT, trả văn bản."""
    wav_path = Path(wav_path)
    if not wav_path.exists():
        raise STTError(f"Không thấy file âm thanh: {wav_path}")

    provider = str(stt_config.get("provider") or STT_PROVIDER_OPENAI).lower()
    if provider == STT_PROVIDER_GEMINI:
        return _transcribe_gemini(wav_path, stt_config, timeout)
    return _transcribe_openai(wav_path, stt_config, timeout)


def _transcribe_gemini(path: Path, cfg: dict[str, Any], timeout: float) -> str:
    """STT qua Gemini native: POST models/{model}:generateContent + inline audio."""
    key = str(cfg.get("api_key") or "")
    if not key:
        raise STTError("STT Gemini chưa có API key (Cài đặt → phần STT)")
    model = str(cfg.get("model") or "").strip()
    # config cũ có thể còn model STT của provider khác (vd whisper-1) → bỏ qua
    if not model.lower().startswith("gemini"):
        model = DEFAULT_GEMINI_STT_MODEL
    api_base = str(cfg.get("api_base") or "").rstrip("/") or GEMINI_API_BASE
    url = f"{api_base}/models/{model}:generateContent"

    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "inline_data": {
                            "mime_type": mime_of(path),
                            "data": base64.b64encode(path.read_bytes()).decode(),
                        }
                    },
                    {"text": GEMINI_STT_PROMPT},
                ]
            }
        ]
    }
    try:
        resp = requests.post(url, headers={"x-goog-api-key": key}, json=payload, timeout=timeout)
    except requests.Timeout as exc:
        raise LLMNetworkError(f"STT timeout: {exc}") from exc
    except requests.RequestException as exc:
        raise LLMNetworkError(f"STT không có mạng: {exc}") from exc

    if resp.status_code == 429:
        raise LLMRateLimitError(f"STT 429: {resp.text[:200]}")
    if resp.status_code in (401, 403):
        raise LLMAuthError(f"STT key không hợp lệ: {resp.text[:200]}")
    if resp.status_code == 404:
        raise STTError(f"STT 404 — model không tồn tại ({model}): {resp.text[:200]}")
    if resp.status_code >= 400:
        raise STTError(f"STT HTTP {resp.status_code}: {resp.text[:200]}")

    try:
        data = resp.json()
    except ValueError as exc:
        raise STTError("Phản hồi STT không phải JSON") from exc
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError) as exc:
        raise STTError(f"Thiếu candidates trong phản hồi: {str(data)[:200]}") from exc
    text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
    log.info("STT(gemini): %r", text[:80])
    return text


def _transcribe_openai(wav_path: Path, stt_config: dict[str, Any], timeout: float) -> str:
    """Gửi file lên endpoint OpenAI-compatible `/audio/transcriptions`."""
    base_url = str(stt_config.get("base_url", "")).rstrip("/")
    if not base_url:
        raise STTError("Chưa cấu hình địa chỉ STT (config.stt.base_url)")
    model = str(stt_config.get("model") or DEFAULT_OPENAI_STT_MODEL)
    api_key = str(stt_config.get("api_key") or "")
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    try:
        with open(wav_path, "rb") as fh:
            resp = requests.post(
                f"{base_url}/audio/transcriptions",
                headers=headers,
                files={"file": (wav_path.name, fh, mime_of(wav_path))},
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
