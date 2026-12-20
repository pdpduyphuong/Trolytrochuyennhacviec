"""Test giọng nói: ghi âm, TTS edge-tts (mạng thật), STT (HTTP giả lập)."""

from __future__ import annotations

import wave

import pytest

from xiaozhi.config import MODE_ONLINE, AppConfig
from xiaozhi.core.assistant import Assistant
from xiaozhi.llm.base import LLMAuthError, LLMNetworkError, LLMRateLimitError
from xiaozhi.llm.mock_client import MockLLMClient
from xiaozhi.llm.router import LLMRouter
from xiaozhi.voice import recorder, stt, tts


# -- Ghi âm -------------------------------------------------------------------
def test_record_produces_valid_wav(tmp_path):
    if not recorder.is_supported():
        pytest.skip("máy không có micro/PortAudio")
    out = recorder.record(0.4, out_path=tmp_path / "a.wav")
    assert out.exists() and out.stat().st_size > 1000
    with wave.open(str(out)) as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == recorder.SAMPLE_RATE
        assert wf.getnframes() >= int(0.3 * recorder.SAMPLE_RATE)


def test_record_rejects_bad_duration(tmp_path):
    with pytest.raises(ValueError):
        recorder.record(0, out_path=tmp_path / "a.wav")


def test_record_android_guard(monkeypatch, tmp_path):
    monkeypatch.setattr(recorder, "is_android", lambda: True)
    with pytest.raises(RuntimeError) as exc:
        recorder.record(1.0, out_path=tmp_path / "a.wav")
    assert "Android" in str(exc.value)


# -- TTS (cần mạng thật) -------------------------------------------------------
def test_tts_synthesize_real(tmp_path):
    try:
        out = tts.synthesize("Xin chào, mình là Xiaozhi.", tmp_path / "vi.mp3")
    except tts.TTSError as exc:
        pytest.skip(f"edge-tts không chạy được (mạng?): {exc}")
    assert out.exists()
    assert out.stat().st_size > 1000


def test_tts_empty_text_rejected():
    with pytest.raises(tts.TTSError):
        tts.synthesize("   ")


def test_tts_play_real(tmp_path):
    try:
        out = tts.synthesize("Kiểm thử âm thanh.", tmp_path / "p.mp3")
    except tts.TTSError as exc:
        pytest.skip(f"edge-tts không chạy được: {exc}")
    try:
        tts.play(out, block=True)
    except tts.TTSError as exc:
        pytest.skip(f"máy không phát được âm thanh: {exc}")
    assert True


def test_offline_tts_flag_is_bool():
    assert isinstance(tts.offline_available(), bool)


# -- STT (HTTP giả lập) ----------------------------------------------------------
class FakeResp:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text or str(payload)

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


def _fake_post(monkeypatch, response=None, exc=None):
    def post(url, **kwargs):
        assert url.endswith("/audio/transcriptions")
        if exc:
            raise exc
        return response

    monkeypatch.setattr(stt.requests, "post", post)


def _wav(tmp_path):
    p = tmp_path / "x.wav"
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 1600)
    return p


def test_stt_success(monkeypatch, tmp_path):
    _fake_post(monkeypatch, response=FakeResp(payload={"text": "xin chào"}))
    out = stt.transcribe(_wav(tmp_path), {"base_url": "https://x/v1", "api_key": "k", "model": "whisper-1"})
    assert out == "xin chào"


def test_stt_rate_limit(monkeypatch, tmp_path):
    _fake_post(monkeypatch, response=FakeResp(status_code=429, text="full"))
    with pytest.raises(LLMRateLimitError):
        stt.transcribe(_wav(tmp_path), {"base_url": "https://x/v1"})


def test_stt_network_error(monkeypatch, tmp_path):
    import requests

    _fake_post(monkeypatch, exc=requests.ConnectionError("offline"))
    with pytest.raises(LLMNetworkError):
        stt.transcribe(_wav(tmp_path), {"base_url": "https://x/v1"})


def test_stt_missing_file(tmp_path):
    with pytest.raises(stt.STTError):
        stt.transcribe(tmp_path / "khong-ton-tai.wav", {"base_url": "https://x/v1"})


def test_stt_offline_guard(tmp_path):
    with pytest.raises(stt.STTError) as exc:
        stt.transcribe_offline(_wav(tmp_path))
    assert "faster-whisper" in str(exc.value)


# -- Push-to-talk trong Assistant ------------------------------------------------
def test_ask_from_audio_with_fake_stt(tmp_path):
    config = AppConfig.load(tmp_path / "c.json")
    config.mode = MODE_ONLINE
    config.online_provider = "mock"
    router = LLMRouter(config, factory=lambda n: MockLLMClient())
    asst = Assistant(config, router, None, None)

    result = asst.ask_from_audio(_wav(tmp_path), stt_fn=lambda p: "xin chào")
    assert result.error == "" and result.text

    empty = asst.ask_from_audio(_wav(tmp_path), stt_fn=lambda p: "")
    assert "Không nghe rõ" in empty.error


def test_ask_from_audio_stt_failure(tmp_path):
    config = AppConfig.load(tmp_path / "c.json")
    config.mode = MODE_ONLINE
    config.online_provider = "mock"
    router = LLMRouter(config, factory=lambda n: MockLLMClient())
    asst = Assistant(config, router, None, None)

    def broken(p):
        raise LLMNetworkError("STT mất mạng")

    result = asst.ask_from_audio(_wav(tmp_path), stt_fn=broken)
    assert "Không nghe được" in result.error


# -- GĐ 12: STT Gemini native + mime + định dạng file Android -------------------
def _fake_post_gemini(monkeypatch, response=None, exc=None, seen=None):
    def post(url, **kwargs):
        assert ":generateContent" in url, url
        if seen is not None:
            seen["url"] = url
            seen["headers"] = kwargs.get("headers")
            seen["json"] = kwargs.get("json")
        if exc:
            raise exc
        return response

    monkeypatch.setattr(stt.requests, "post", post)


def test_stt_gemini_native_thanh_cong(monkeypatch, tmp_path):
    resp = FakeResp(payload={"candidates": [{"content": {"parts": [{"text": "xin chào"}]}}]})
    seen = {}
    _fake_post_gemini(monkeypatch, response=resp, seen=seen)
    cfg = {"provider": "gemini", "api_key": "KEY_GEMINI", "model": ""}
    out = stt.transcribe(_wav(tmp_path), cfg)
    assert out == "xin chào"
    assert seen["headers"]["x-goog-api-key"] == "KEY_GEMINI"
    assert "gemini-3.5-flash-lite" in seen["url"]  # model mặc định
    # audio gửi kèm đúng mime theo đuôi file
    part = seen["json"]["contents"][0]["parts"][0]["inline_data"]
    assert part["mime_type"] == "audio/wav"
    assert len(part["data"]) > 100  # base64 thật


def test_stt_gemini_config_cu_conoi_whisper_1(monkeypatch, tmp_path):
    """Config cũ còn model='whisper-1' → vẫn phải gọi model Gemini (không 404)."""
    resp = FakeResp(payload={"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})
    seen = {}
    _fake_post_gemini(monkeypatch, response=resp, seen=seen)
    cfg = {"provider": "gemini", "api_key": "K", "model": "whisper-1"}
    assert stt.transcribe(_wav(tmp_path), cfg) == "ok"
    assert "gemini-3.5-flash-lite" in seen["url"]


def test_stt_gemini_404_model(monkeypatch, tmp_path):
    _fake_post_gemini(monkeypatch, response=FakeResp(status_code=404, text="no model"))
    with pytest.raises(stt.STTError, match="404"):
        stt.transcribe(_wav(tmp_path), {"provider": "gemini", "api_key": "K"})


def test_stt_gemini_429_va_401(monkeypatch, tmp_path):
    _fake_post_gemini(monkeypatch, response=FakeResp(status_code=429, text="full"))
    with pytest.raises(LLMRateLimitError):
        stt.transcribe(_wav(tmp_path), {"provider": "gemini", "api_key": "K"})
    _fake_post_gemini(monkeypatch, response=FakeResp(status_code=401, text="sai key"))
    with pytest.raises(LLMAuthError):
        stt.transcribe(_wav(tmp_path), {"provider": "gemini", "api_key": "K"})


def test_stt_gemini_thieu_key_bao_ro(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(stt.requests, "post", lambda *a, **k: called.append(1))
    with pytest.raises(stt.STTError, match="API key"):
        stt.transcribe(_wav(tmp_path), {"provider": "gemini", "api_key": ""})
    assert not called  # không gửi request khi thiếu key


def test_mime_of_theo_duoi_file(tmp_path):
    assert stt.mime_of("a.wav") == "audio/wav"
    assert stt.mime_of("a.m4a") == "audio/mp4"
    assert stt.mime_of("a.M4A") == "audio/mp4"
    assert stt.mime_of("a.mp3") == "audio/mpeg"
    assert stt.mime_of("a.xyz") == "audio/wav"


def test_record_android_dung_duoi_m4a(monkeypatch, tmp_path):
    """Android ghi AAC/MPEG_4 → file PHẢI là .m4a (bug cũ: tên .wav, mime sai)."""
    monkeypatch.setattr(recorder, "is_android", lambda: True)
    seen = {}

    def fake_record_android(seconds, out_path):
        seen["path"] = out_path
        return out_path

    monkeypatch.setattr(recorder, "_record_android", fake_record_android)
    out = recorder.record(1.0, out_path=tmp_path / "a.wav")
    assert out.suffix == ".m4a"
    assert seen["path"].suffix == ".m4a"
    # đã đúng đuôi thì giữ nguyên
    out2 = recorder.record(1.0, out_path=tmp_path / "b.m4a")
    assert out2.suffix == ".m4a"


def test_record_android_khong_can_nested_class(monkeypatch, tmp_path):
    """pyjnius khong expose MediaRecorder.AudioSource (bug run #11) ->
    _record_android phai dung hang so nguyen va van ghi duoc file."""
    import sys
    import types

    monkeypatch.setattr(recorder, "is_android", lambda: True)
    calls = {}

    class FakeMediaRecorder:
        def setAudioSource(self, v):
            calls["src"] = v

        def setOutputFormat(self, v):
            calls["fmt"] = v

        def setAudioEncoder(self, v):
            calls["enc"] = v

        def setOutputFile(self, p):
            calls["file"] = p

        def prepare(self):
            pass

        def start(self):
            pass

        def stop(self):
            from pathlib import Path

            Path(calls["file"]).write_bytes(b"m4a")

        def release(self):
            pass

    def autoclass(name):
        if name == "android.media.MediaRecorder":
            return FakeMediaRecorder
        raise KeyError(name)

    fake = types.ModuleType("jnius")
    fake.autoclass = autoclass
    monkeypatch.setitem(sys.modules, "jnius", fake)

    out = recorder._record_android(0.05, tmp_path / "x.m4a")
    assert out.exists()
    assert calls["src"] == 1  # AudioSource.MIC
    assert calls["fmt"] == 2  # OutputFormat.MPEG_4
    assert calls["enc"] == 3  # AudioEncoder.AAC


# -- Chon giong noi (GD 15) ----------------------------------------------------
class _Voice:
    def __init__(self, name: str, loc: str):
        self._n, self._l = name, loc

    def getName(self):
        return self._n

    def getLocale(self):
        class _L:
            def __init__(self, s):
                self._s = s

            def toString(self):
                return self._s

        return _L(self._l)


class _FakeTTS:
    def __init__(self, voices=None):
        self.voices = voices or []
        self.spoke = []
        self.voice_set = []

    def getVoices(self):
        return self.voices

    def setVoice(self, v):
        self.voice_set.append(v)

    def speak(self, text, mode, params, junk):
        self.spoke.append(text)

    def isSpeaking(self):
        return False


def test_list_voices_pc_loc_tieng_viet(monkeypatch):
    """edge-tts co vi + en -> chi tra ve giong vi."""
    import sys
    import types

    fake = types.ModuleType("edge_tts")

    async def list_voices():
        return [
            {"Name": "vi-VN-HoaiMyNeural", "Locale": "vi-VN"},
            {"Name": "en-US-GuyNeural", "Locale": "en-US"},
            {"Name": "vi-VN-NamMinhNeural", "Locale": "vi-VN"},
        ]

    fake.list_voices = list_voices
    monkeypatch.setitem(sys.modules, "edge_tts", fake)
    assert tts.list_voices() == ["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"]


def test_list_voices_pc_fallback_khi_loi(monkeypatch):
    """edge-tts loi (het mang...) -> VOICE_FALLBACK, khong crash."""
    import sys
    import types

    fake = types.ModuleType("edge_tts")

    async def list_voices():
        raise RuntimeError("het mang")

    fake.list_voices = list_voices
    monkeypatch.setitem(sys.modules, "edge_tts", fake)
    assert tts.list_voices() == tts.VOICE_FALLBACK


def test_list_voices_android_loc_vi(monkeypatch):
    """Android: getVoices() loc theo locale vi, sap xep theo ten."""
    import sys

    monkeypatch.setattr(sys, "platform", "android")
    voices = [
        _Voice("vi-VN-Standard-A", "vi_VN"),
        _Voice("en-US-Standard-A", "en_US"),
        _Voice("vi-VN-Wavenet-B", "vi_VN"),
    ]
    monkeypatch.setattr(tts, "_get_android_tts", lambda: _FakeTTS(voices))
    assert tts.list_voices() == ["vi-VN-Standard-A", "vi-VN-Wavenet-B"]


def test_speak_android_ap_dung_giong_chon(monkeypatch):
    """Ten giong khop -> setVoice duoc goi truoc khi noi."""
    import threading as th

    v = _Voice("vi-VN-Standard-A", "vi_VN")
    fake = _FakeTTS([v])
    monkeypatch.setattr(tts, "_get_android_tts", lambda: fake)
    ev = th.Event()
    ev.set()
    monkeypatch.setattr(tts, "_ANDROID_READY", ev)
    tts._speak_android_text("xin chao", False, voice="vi-VN-Standard-A")
    assert fake.voice_set == [v]
    assert fake.spoke == ["xin chao"]


def test_speak_android_giong_khong_khop_van_noi(monkeypatch):
    """Ten khong ton tai -> khong setVoice, van noi binh thuong."""
    import threading as th

    fake = _FakeTTS([_Voice("vi-VN-Standard-A", "vi_VN")])
    monkeypatch.setattr(tts, "_get_android_tts", lambda: fake)
    ev = th.Event()
    ev.set()
    monkeypatch.setattr(tts, "_ANDROID_READY", ev)
    tts._speak_android_text("hi", False, voice="khong-co")
    assert fake.voice_set == []
    assert fake.spoke == ["hi"]


def test_speak_truyen_voice_sang_android(monkeypatch):
    """speak() phai truyen voice xuong _speak_android_text (truoc do bi bo qua)."""
    import sys

    monkeypatch.setattr(sys, "platform", "android")
    seen = {}

    def fake_speak(text, block, voice=""):
        seen.update(text=text, voice=voice)

    monkeypatch.setattr(tts, "_speak_android_text", fake_speak)
    tts.speak("hi", voice="vi-VN-NamMinhNeural", block=False)
    assert seen == {"text": "hi", "voice": "vi-VN-NamMinhNeural"}
