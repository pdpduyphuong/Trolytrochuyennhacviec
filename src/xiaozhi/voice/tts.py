"""TTS: sinh giọng nói tiếng Việt bằng edge-tts (miễn phí) và phát ra loa.

- Phát trên PC: `pygame.mixer` (SDL_mixer hỗ trợ mp3).
- Android: dùng **TTS hệ thống** (`android.speech.tts.TextToSpeech` qua jnius)
  — không cần edge-tts/pygame trên điện thoại (đúng thiết kế ở AGENTS.md).
- Offline (PC): thấy ở PLAN GĐ 3 — Piper/faster-whisper cài thêm khi cần;
  ở đây có guard để import không crash khi chưa cài.
"""

from __future__ import annotations

import asyncio
import logging
import sys
import threading
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_VOICE = "vi-VN-HoaiMyNeural"
VOICE_FALLBACK = ["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"]
_AUDIO_READY = False

# TTS hệ thống Android (singleton — khởi tạo chậm nên cache + chờ onInit)
_ANDROID_TTS = None
_ANDROID_LISTENER = None
_ANDROID_READY = threading.Event()


class TTSError(Exception):
    pass


def synthesize(text: str, out_path: Path | None = None, voice: str = DEFAULT_VOICE) -> Path:
    """Sinh file MP3 từ văn bản (cần mạng). Trả về đường dẫn file."""
    if not text.strip():
        raise TTSError("Văn bản rỗng")
    import edge_tts

    if out_path is None:
        import tempfile

        out_path = Path(tempfile.gettempdir()) / "xiaozhi_voice" / "tts_out.mp3"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    async def _run() -> None:
        communicate = edge_tts.Communicate(text, voice)
        with open(out_path, "wb") as fh:
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio":
                    fh.write(chunk["data"])

    try:
        asyncio.run(_run())
    except Exception as exc:
        raise TTSError(f"edge-tts lỗi: {exc}") from exc

    if not out_path.exists() or out_path.stat().st_size < 100:
        raise TTSError("edge-tts không tạo ra file âm thanh")
    log.info("Đã sinh TTS %s (%d byte)", out_path, out_path.stat().st_size)
    return out_path


def play(path: Path, block: bool = True) -> None:
    """Phát file âm thanh (mp3/wav)."""
    if sys.platform == "android":
        _play_android(path, block)
        return
    _play_desktop(path, block)


def _play_desktop(path: Path, block: bool) -> None:
    global _AUDIO_READY
    try:
        import pygame
    except ImportError as exc:
        raise TTSError("Thiếu pygame để phát âm thanh") from exc

    if not _AUDIO_READY:
        pygame.mixer.init()
        _AUDIO_READY = True
    pygame.mixer.music.unload()
    pygame.mixer.music.load(str(path))
    pygame.mixer.music.play()
    if block:
        while pygame.mixer.music.get_busy():
            pygame.time.wait(50)


def _play_android(path: Path, block: bool) -> None:
    try:
        from jnius import autoclass  # type: ignore[import-not-found]
    except ImportError as exc:
        raise TTSError("Android: thiếu jnius") from exc

    MediaPlayer = autoclass("android.media.MediaPlayer")
    player = MediaPlayer()
    player.setDataSource(str(path))
    player.prepare()
    player.start()
    if block:
        while player.isPlaying():
            import time

            time.sleep(0.1)
        player.release()


def _get_android_tts():
    """Khởi tạo (lần đầu) và trả về TextToSpeech hệ thống. Trả về None nếu lỗi."""
    global _ANDROID_TTS, _ANDROID_LISTENER
    if _ANDROID_TTS is not None:
        return _ANDROID_TTS
    try:
        from jnius import PythonJavaClass, autoclass, java_method  # type: ignore[import-not-found]
    except ImportError:
        log.error("Android: thiếu jnius — không nói được bằng TTS hệ thống")
        return None

    class _OnInitListener(PythonJavaClass):
        __javainterfaces__ = ["android.speech.tts.TextToSpeech$OnInitListener"]
        __javacontext__ = "app"

        @java_method("(I)V")
        def onInit(self, status: int) -> None:
            if status == 0:  # TextToSpeech.SUCCESS
                _ANDROID_READY.set()

    try:
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
        listener = _OnInitListener()
        _ANDROID_TTS = TextToSpeech(PythonActivity.mActivity, listener)
        _ANDROID_LISTENER = listener  # giữ ref để JVM không GC listener
        try:
            Locale = autoclass("java.util.Locale")
            _ANDROID_TTS.setLanguage(Locale("vi"))
        except Exception:  # noqa: BLE001 — locale vi có thể không có, vẫn nói được
            log.warning("TTS hệ thống: không đặt được ngôn ngữ vi")
    except Exception as exc:  # noqa: BLE001
        log.error("Android: khởi tạo TTS hệ thống lỗi: %s", exc)
        _ANDROID_TTS = None
        return None
    return _ANDROID_TTS


def _speak_android_text(text: str, block: bool, voice: str = "") -> None:
    """Nói bằng TTS hệ thống Android (chạy thread phụ nếu block=True)."""
    tts = _get_android_tts()
    if tts is None:
        raise TTSError("Android: không khởi tạo được TTS hệ thống (thiếu jnius?)")
    # Engine khởi tạo bất đồng bộ — chờ tối đa 2s rồi vẫn nói (onInit có thể đã chạy)
    _ANDROID_READY.wait(timeout=2.0)
    # Chon giong theo ten da luu trong cai dat (GD 15) - khong khop -> giu mac dinh
    if voice:
        try:
            vs = tts.getVoices()
            try:
                it = vs.iterator()
            except AttributeError:
                it = vs  # fake/test tra ve list
            for v in it:
                if str(v.getName()) == voice:
                    tts.setVoice(v)
                    break
        except Exception as exc:  # noqa: BLE001 — engine cu/khong co getVoices
            log.debug("khong dat duoc giong %s: %s", voice, exc)
    # QUEUE_FLUSH = 0: bỏ chuỗi đang nói, nói câu mới
    try:
        tts.speak(text, 0, None, None)
    except Exception as exc:  # noqa: BLE001
        raise TTSError(f"Android TTS: {exc}") from exc
    if block:
        import time

        for _ in range(600):  # chặn tối đa ~60s
            try:
                if not tts.isSpeaking():
                    break
            except Exception:  # noqa: BLE001 — fake/phiên bản cũ không có isSpeaking
                break
            time.sleep(0.1)
    log.info("Đã nói (TTS hệ thống): %s", text[:60])


def speak(text: str, voice: str = DEFAULT_VOICE, block: bool = True) -> Path | None:
    """Tạo + phát (chặn luồng hiện tại — gọi từ thread phụ nếu ở UI).

    Trả về file MP3 đã phát; trên Android (TTS hệ thống) trả về None.
    """
    if sys.platform == "android":
        _speak_android_text(text, block, voice=voice)
        return None
    audio = synthesize(text, voice=voice)
    play(audio, block=block)
    return audio


def offline_available() -> bool:
    """Piper/faster-whisper đã cài chưa (dùng cho chế độ offline)."""
    try:
        import piper  # noqa: F401

        return True
    except ImportError:
        return False


def list_voices() -> list[str]:
    """Danh sach giong noi dung duoc (loc tieng Viet) — da nen tang (GD 15).

    - PC: edge-tts `list_voices()` (can mang) — loi/offline -> VOICE_FALLBACK.
    - Android: TTS he thong `getVoices()` loc locale vi — loi -> VOICE_FALLBACK.
    """
    if sys.platform == "android":
        tts = _get_android_tts()
        if tts is None:
            return list(VOICE_FALLBACK)
        try:
            vs = tts.getVoices()
            try:
                it = vs.iterator()
            except AttributeError:
                it = vs  # fake/test tra ve list
            names = set()
            for v in it:
                try:
                    loc = str(v.getLocale().toString()).lower()
                    if loc.startswith("vi"):
                        names.add(str(v.getName()))
                except Exception:  # noqa: BLE001 — bo qua voice le
                    continue
            if names:
                return sorted(names)
        except Exception as exc:  # noqa: BLE001
            log.debug("Android getVoices loi: %s", exc)
        return list(VOICE_FALLBACK)

    try:
        import edge_tts

        async def _fetch():
            return await edge_tts.list_voices()

        data = asyncio.run(_fetch())
        names = set()
        for v in data:
            name = v.get("Name") or v.get("name")
            loc = str(v.get("Locale") or v.get("locale") or "")
            if name and loc.lower().startswith("vi"):
                names.add(str(name))
        if names:
            return sorted(names)
    except Exception as exc:  # noqa: BLE001
        log.debug("edge-tts list_voices loi: %s", exc)
    return list(VOICE_FALLBACK)
