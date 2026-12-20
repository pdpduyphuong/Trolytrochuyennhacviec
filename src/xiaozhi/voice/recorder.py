"""Ghi âm đa nền tảng (micro).

- Windows/PC: `sounddevice` + `numpy` -> file WAV 16kHz mono.
- Android: `jnius` MediaRecorder (chỉ chạy khi nhúng trong app) — nếu lỗi,
  ném RuntimeError để giao diện chuyển sang chế độ gõ chữ.
"""

from __future__ import annotations

import logging
import wave
from pathlib import Path

from xiaozhi.config import default_data_dir

log = logging.getLogger(__name__)

SAMPLE_RATE = 16_000  # chuẩn cho Whisper/Gemini STT
# Hang so MediaRecorder - pyjnius KHONG expose lop lung qua attribute cua lop cha
# (bug run #11: "type object 'android.media.MediaRecorder' has no attribute
# 'AudioSource'"). Gia tri co dinh tu Android API 1:
#   MediaRecorder.AudioSource.MIC = 1
#   MediaRecorder.OutputFormat.MPEG_4 = 2
#   MediaRecorder.AudioEncoder.AAC = 3
AUDIO_SOURCE_MIC = 1
OUTPUT_FORMAT_MPEG4 = 2
AUDIO_ENCODER_AAC = 3


def _voice_dir() -> Path:
    d = default_data_dir() / "voice"
    d.mkdir(parents=True, exist_ok=True)
    return d


def is_android() -> bool:
    import sys

    return sys.platform == "android"


def is_supported() -> bool:
    """Có ghi âm được trên máy này không (dùng để bật/tắt nút mic)."""
    if is_android():
        return True  # jnius mặc định có trong app Android
    try:
        import sounddevice  # noqa: F401
    except Exception:
        return False
    try:
        import sounddevice as sd

        return bool(sd.query_devices())
    except Exception:
        return False


def record(seconds: float = 3.0, out_path: Path | None = None, samplerate: int = SAMPLE_RATE) -> Path:
    """Quay `seconds` giây, trả về file WAV."""
    if seconds <= 0:
        raise ValueError("seconds phải > 0")
    if out_path is None:
        out_path = _voice_dir() / f"rec_{int(seconds * 1000)}ms.wav"

    if is_android():
        # MediaRecorder ghi AAC/MPEG_4 — PHẢI đặt đuôi .m4a đúng nội dung file
        # (bug cũ: đặt tên .wav rồi gửi mime audio/wav → server STT từ chối)
        if out_path.suffix.lower() != ".m4a":
            out_path = out_path.with_suffix(".m4a")
        return _record_android(seconds, out_path)

    import numpy as np
    import sounddevice as sd

    frames = int(seconds * samplerate)
    log.info("Bắt đầu ghi %.1fs...", seconds)
    audio = sd.rec(frames, samplerate=samplerate, channels=1, dtype="int16")
    sd.wait()

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(np.asarray(audio).tobytes())
    log.info("Đã ghi %s (%d byte)", out_path, out_path.stat().st_size)
    return out_path


def _record_android(seconds: float, out_path: Path) -> Path:
    try:
        from jnius import autoclass  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("Android: thiếu jnius — hãy gõ chữ thay vì nói") from exc

    try:
        MediaRecorder = autoclass("android.media.MediaRecorder")
        recorder = MediaRecorder()
        recorder.setAudioSource(AUDIO_SOURCE_MIC)
        recorder.setOutputFormat(OUTPUT_FORMAT_MPEG4)
        recorder.setAudioEncoder(AUDIO_ENCODER_AAC)
        recorder.setOutputFile(str(out_path))
        recorder.prepare()
        recorder.start()
        import time

        time.sleep(seconds)
        recorder.stop()
        recorder.release()
        if not out_path.exists():
            raise RuntimeError("Ghi âm Android không ra file")
        return out_path
    except RuntimeError:
        raise
    except Exception as exc:  # hết quyền mic / driver
        raise RuntimeError(f"Không ghi âm được trên Android: {exc}") from exc


def record_to_temp(seconds: float = 3.0) -> Path:
    """Ghi vào thư mục dữ liệu app (dùng cho nút mic trong UI) — dùng
    `_voice_dir()` chứ không tempfile: Android không có /tmp."""
    return record(seconds, out_path=_voice_dir() / f"ptt_{int(seconds * 1000)}ms.wav")
