"""Test giọng nói: ghi âm, TTS edge-tts (mạng thật), STT (HTTP giả lập)."""

from __future__ import annotations

import wave

import pytest

from xiaozhi.config import MODE_ONLINE, AppConfig
from xiaozhi.core.assistant import Assistant
from xiaozhi.llm.base import LLMNetworkError, LLMRateLimitError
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
