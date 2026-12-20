"""Test giao diện Kivy: build widget tree, chat, cài đặt, nhắc việc.

Lưu ý: KIVY_NO_ARGS phải đặt TRƯỚC khi import kivy (pytest truyền argv).
Không chạy vòng lặp sự kiện — kiểm thử gọi trực tiếp các method của App.
"""

from __future__ import annotations

import os

os.environ.setdefault("KIVY_NO_ARGS", "1")

import pytest

from xiaozhi.app.kivy_app import MODE_LABELS, XiaozhiApp
from xiaozhi.config import MODE_OFFLINE, MODE_ONLINE, AppConfig
from xiaozhi.llm.mock_client import MockLLMClient
from xiaozhi.llm.router import LLMRouter
from xiaozhi.storage import db


@pytest.fixture
def app(tmp_path):
    config = AppConfig.load(tmp_path / "config.json")
    config.mode = MODE_ONLINE
    config.online_provider = "mock"
    config.tts["enabled"] = False  # không phát âm trong test
    router = LLMRouter(config, factory=lambda name: MockLLMClient())
    a = XiaozhiApp(config=config, router=router)
    a.build()
    yield a
    a.on_stop()


def test_build_creates_three_screens(app):
    sm = app._root_layout.ids.sm
    assert set(sm.screen_names) == {"chat", "settings", "reminders"}
    assert sm.current == "chat"
    assert app.chat_screen.ids.messages is not None


def test_switch_screen(app):
    app.show_screen("settings")
    assert app._root_layout.ids.sm.current == "settings"
    app.show_screen("reminders")
    assert app._root_layout.ids.sm.current == "reminders"


def test_send_text_sync_adds_bubbles(app):
    before = len(app.chat_screen.ids.messages.children)
    app.chat_screen.ids.input.text = "xin chào"
    app.send_text(background=False)

    assert app.chat_screen.ids.input.text == ""  # đã gửi là xóa ô
    after = len(app.chat_screen.ids.messages.children)
    assert after == before + 2  # 1 user + 1 assistant
    assert "Đang dùng: mock" in app._status_label().text


def test_send_text_ignored_when_busy(app):
    app._busy = True
    before = len(app.chat_screen.ids.messages.children)
    app.send_text("xin chào", background=False)
    assert len(app.chat_screen.ids.messages.children) == before
    app._busy = False


def test_tool_event_bubbles(app):
    before = len(app.chat_screen.ids.messages.children)
    app.send_text("mở google.com", background=False)
    # user + tool + assistant
    assert len(app.chat_screen.ids.messages.children) == before + 3


def test_settings_save_and_reload(app, tmp_path):
    ids = app._ids()
    ids.prov_spin.text = "gemini"
    ids.api_key_input.text = "KEY-UI-TEST"
    ids.model_input.text = "gemini-test-model"
    ids.local_model_input.text = "qwen3:4b"
    ids.tts_spin.text = "Tắt"
    app.save_settings()

    reloaded = AppConfig.load(tmp_path / "config.json")
    assert reloaded.provider("gemini")["api_key"] == "KEY-UI-TEST"
    assert reloaded.provider("gemini")["model"] == "gemini-test-model"
    assert reloaded.provider("ollama")["model"] == "qwen3:4b"
    assert reloaded.tts["enabled"] is False
    assert "Đã lưu" in app._status_label().text


def test_settings_load_into_ui(app):
    app.app_config.online_provider = "gemini"
    app.app_config.set_provider_field("gemini", api_key="TU-CONFIG", model="m-cfg")
    app.app_config.mode = MODE_OFFLINE
    app.load_settings_to_ui()
    ids = app._ids()
    assert ids.api_key_input.text == "TU-CONFIG"
    assert ids.model_input.text == "m-cfg"
    assert ids.mode_spin.text == MODE_LABELS[MODE_OFFLINE]


def test_reminders_ui_add_and_cancel(app):
    ids = app._root_layout.reminders.ids
    ids.rem_text.text = "uống thuốc từ UI"
    ids.rem_min.text = "15"
    app.add_reminder_from_ui()

    rows = db.list_reminders(app.conn)
    assert len(rows) == 1 and rows[0]["text"] == "uống thuốc từ UI"
    list_box = app._root_layout.reminders.ids.rem_list
    assert len(list_box.children) == 1  # 1 dòng

    app.cancel_reminder_ui(rows[0]["id"])
    assert db.list_reminders(app.conn) == []
    # danh sách quay về nhãn "chưa có"
    assert len(list_box.children) == 1


def test_reminder_ui_requires_text(app):
    ids = app._root_layout.reminders.ids
    ids.rem_text.text = ""
    app.add_reminder_from_ui()
    assert db.list_reminders(app.conn) == []
    assert "Nhập nội dung" in app._status_label().text


def test_refresh_reminders_populates(app):
    db.add_reminder(app.conn, "việc A", "2030-01-01T08:00:00+07:00")
    db.add_reminder(app.conn, "việc B", "2030-01-02T08:00:00+07:00")
    app.refresh_reminders()
    box = app._root_layout.reminders.ids.rem_list
    assert len(box.children) == 2


# -- GĐ 12: nút mic + quyền RECORD_AUDIO --------------------------------------
def test_mic_da_co_quyen_chay_ngay(app, monkeypatch):
    from xiaozhi.voice import permission as perm_mod

    monkeypatch.setattr(perm_mod, "has_permission", lambda *a, **k: True)
    started = []
    monkeypatch.setattr(app, "_start_mic_job", lambda: started.append(1))
    app.mic_pressed()
    assert started == [1]
    assert not getattr(app, "_mic_waiting", False)


def test_mic_chua_co_quyen_xin_roi_chay_tiep(app, monkeypatch):
    from xiaozhi.voice import permission as perm_mod

    monkeypatch.setattr(perm_mod, "has_permission", lambda *a, **k: False)
    captured = {}
    monkeypatch.setattr(perm_mod, "request_permission", lambda cb: captured.setdefault("cb", cb))
    started = []
    monkeypatch.setattr(app, "_start_mic_job", lambda: started.append(1))

    app.mic_pressed()
    assert started == []  # chưa ghi âm khi chưa có quyền
    assert app._mic_waiting is True
    assert "xin quyền" in app._status_label().text.lower()

    from kivy.clock import Clock

    captured["cb"](True)  # user bấm Cho phép
    Clock.tick()  # on_granted dùng schedule_once → chạy trên main thread
    assert started == [1]
    assert app._mic_waiting is False


def test_mic_tu_choi_quyen_thong_bao_ro(app, monkeypatch):
    from xiaozhi.voice import permission as perm_mod

    monkeypatch.setattr(perm_mod, "has_permission", lambda *a, **k: False)
    captured = {}
    monkeypatch.setattr(perm_mod, "request_permission", lambda cb: captured.setdefault("cb", cb))
    started = []
    monkeypatch.setattr(app, "_start_mic_job", lambda: started.append(1))
    before = len(app.chat_screen.ids.messages.children)

    app.mic_pressed()
    captured["cb"](False)  # user bấm Từ chối
    from kivy.clock import Clock

    Clock.tick()
    assert started == []
    assert app._mic_waiting is False
    # có thêm 1 bong bóng lỗi với hướng dẫn bật quyền (Bubble là Label)
    assert len(app.chat_screen.ids.messages.children) == before + 1
    assert "chưa cho phép dùng mic" in app.chat_screen.ids.messages.children[0].text


# -- GD 13: nut tai model GGUF --------------------------------------------------
def test_settings_load_dl_presets(app):
    app.load_settings_to_ui()
    ids = app._ids()
    assert len(ids.dl_model_spin.values) >= 3
    assert ids.dl_model_spin.text in ids.dl_model_spin.values
    assert ids.dl_btn.text == "Tai"


def test_download_chua_chon_model_bao(app):
    ids = app._ids()
    ids.dl_model_spin.text = "Chon model"
    app.download_local_model()
    assert "model" in ids.dl_progress.text.lower()


def test_dl_finished_dat_file_chuyen_llamacpp(app, tmp_path):
    ids = app._ids()
    fake = tmp_path / "qwen.gguf"
    fake.write_bytes(b"GGUF\x03\x00\x00\x00")

    app._dl_finished(f"Da tai {fake.name}", True, ids, fake)

    c = app.app_config
    assert c.local_provider == "llamacpp"
    assert c.provider("llamacpp")["model"] == str(fake)
    assert ids.dl_btn.text == "Tai"
    assert "OK" in ids.dl_progress.text
    reloaded = AppConfig.load(tmp_path / "config.json")
    assert reloaded.provider("llamacpp")["model"] == str(fake)


def test_dl_finished_loi_giu_nguyen_config(app, tmp_path):
    ids = app._ids()
    before = app.app_config.local_provider
    app._dl_finished("Khong tai duoc (HTTP 404)", False, ids, None)
    assert app.app_config.local_provider == before
    assert "404" in ids.dl_progress.text
    assert ids.dl_btn.text == "Tai"


# -- Gõ tiếng Việt + chọn giọng (GD 15/16) --------------------------------------
def test_o_nhap_tieng_viet_dung_input_type_text(app):
    """TextInput tiếng Việt phải input_type 'text': default 'null' của Kivy 2.1+ khiến
    Android chạy IME 'generate key events' -> khong compose (gõ telex a+f ra 'af')."""
    root = app._root_layout
    assert root.chat.ids.input.input_type == "text"
    assert root.reminders.ids.rem_text.input_type == "text"


def test_spinner_giong_noi_ton_tai(app):
    """Ô 'Giọng nói (TTS)' phai la Spinner (khong con TextInput)."""
    from kivy.uix.spinner import Spinner

    ids = app._root_layout.settings.ids
    assert isinstance(ids.tts_voice_input, Spinner)


def test_apply_voice_values_giu_text_dang_luu(app):
    """Text dang luu (nhap tay/truoc do khong fetch duoc) van nam trong values."""
    ids = app._root_layout.settings.ids
    ids.tts_voice_input.text = "cu-giong"
    app._apply_voice_values(["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"])
    assert ids.tts_voice_input.text == "cu-giong"
    vals = list(ids.tts_voice_input.values)
    assert "cu-giong" in vals
    assert "vi-VN-HoaiMyNeural" in vals


def test_apply_voice_values_text_rong_chon_dau_tien(app):
    ids = app._root_layout.settings.ids
    ids.tts_voice_input.text = ""
    app._apply_voice_values(["vi-A", "vi-B"])
    assert list(ids.tts_voice_input.values) == ["vi-A", "vi-B"]
    assert ids.tts_voice_input.text == "vi-A"


def test_voice_load_loi_tra_ve_rong(monkeypatch):
    """list_voices loi (het mang...) -> [], khong nem ra ngoai."""
    from xiaozhi.voice import tts

    def boom():
        raise RuntimeError("het mang")

    monkeypatch.setattr(tts, "list_voices", boom)
    assert XiaozhiApp._voice_load() == []


def test_start_voice_populate_khong_crash(app, monkeypatch):
    """populate loi van khong nem ra ngoai (thread rieng, da try/except)."""
    from xiaozhi.voice import tts

    def boom():
        raise RuntimeError("het mang")

    monkeypatch.setattr(tts, "list_voices", boom)
    app._start_voice_populate()


def test_tts_doc_tra_loi_khong_tu_tat(app, tmp_path):
    """Chon 'Bật' + Luu phai luu enabled=True (truoc do save so sanh == 'Bat'
    -> chon 'Bật' van luu False = "tu tat" ma user bao)."""
    ids = app._ids()
    ids.tts_spin.text = "Bật"
    app.save_settings()
    reloaded = AppConfig.load(tmp_path / "config.json")
    assert reloaded.tts["enabled"] is True
    app.load_settings_to_ui()
    assert ids.tts_spin.text == "Bật"
