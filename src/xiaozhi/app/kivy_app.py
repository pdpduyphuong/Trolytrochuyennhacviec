"""Giao diện Kivy của Xiaozhi — chạy trên PC, điện thoại và máy tính bảng.

3 màn hình: Trò chuyện (bong bóng chat + nút mic), Cài đặt (provider/key/
chế độ mạng), Nhắc việc. Mọi thao tác nặng (LLM, STT, TTS, kiểm tra kết nối)
chạy trong thread phụ; cập nhật UI qua Clock.schedule_once (hoặc trực tiếp
nếu đang ở main thread).
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path
import time
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.textinput import TextInput

from xiaozhi.config import MODE_AUTO, MODE_OFFLINE, MODE_ONLINE, AppConfig, local_models_dir
from xiaozhi.llm import presets
from xiaozhi.llm.model_fetch import MODEL_PRESETS, download_model
from xiaozhi.llm.router import LLMRouter
from xiaozhi.storage import db
from xiaozhi.tools import build_default_registry
from xiaozhi.tools.reminders import ReminderService

log = logging.getLogger(__name__)

MODE_LABELS = {
    MODE_AUTO: "Tự động (mạng → Gemini, mất mạng → local)",
    MODE_ONLINE: "Chỉ online (Gemini)",
    MODE_OFFLINE: "Chỉ offline (local)",
}
MODE_BY_LABEL = {v: k for k, v in MODE_LABELS.items()}

KV = r"""
<RootLayout>:
    orientation: 'vertical'
    BoxLayout:
        size_hint_y: None
        height: dp(46)
        padding: dp(10), 0
        spacing: dp(8)
        Label:
            text: 'Xiaozhi — Trò chuyện với AI'
            size_hint_x: None
            width: dp(250)
            halign: 'left'
            text_size: self.size
            bold: True
        Label:
            id: status
            text: ''
            halign: 'right'
            valign: 'middle'
            text_size: self.size
            color: 0.55, 0.55, 0.55, 1
    ScreenManager:
        id: sm
    BoxLayout:
        size_hint_y: None
        height: dp(50)
        Button:
            text: 'Trò chuyện'
            on_release: app.show_screen('chat')
        Button:
            text: 'Cài đặt'
            on_release: app.show_screen('settings')
        Button:
            text: 'Nhắc việc'
            on_release: app.show_screen('reminders')

<ChatScreen>:
    BoxLayout:
        orientation: 'vertical'
        ScrollView:
            id: scroll
            do_scroll_x: False
            BoxLayout:
                id: messages
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(6)
                padding: dp(10)
        BoxLayout:
            size_hint_y: None
            height: dp(58)
            spacing: dp(6)
            padding: dp(6), 0
            Button:
                id: mic
                text: 'Mic'
                size_hint_x: None
                width: dp(70)
                on_release: app.mic_pressed()
            TextInput:
                id: input
                hint_text: 'Nhập câu hỏi / yêu cầu... (vd: mở google.com, nhắc việc 10 phút nữa họp)'
                input_type: 'text'
                multiline: False
                write_tab: False
                on_text_validate: app.send_text()
            Button:
                text: 'Gửi'
                size_hint_x: None
                width: dp(72)
                on_release: app.send_text()

<SettingsScreen>:
    ScrollView:
        do_scroll_x: False
        GridLayout:
            id: form
            cols: 2
            size_hint_y: None
            height: self.minimum_height
            padding: dp(12)
            spacing: dp(8)
            row_default_height: dp(44)
            Label:
                text: 'Chế độ mạng'
                halign: 'right'
                text_size: self.size
            Spinner:
                id: mode_spin
                text: 'Tự động (mạng → Gemini, mất mạng → local)'
            Label:
                text: 'Provider online'
                halign: 'right'
                text_size: self.size
            Spinner:
                id: prov_spin
                text: 'gemini'
                values: 'gemini', 'groq', 'openrouter', 'openai', 'ollama', 'mock'
            Label:
                text: 'API key'
                halign: 'right'
                text_size: self.size
            TextInput:
                id: api_key_input
                password: True
                multiline: False
                hint_text: 'dán API key vào đây'
            Label:
                text: 'Model online'
                halign: 'right'
                text_size: self.size
            BoxLayout:
                spacing: dp(6)
                TextInput:
                    id: model_input
                    multiline: False
                Spinner:
                    id: model_list
                    text: 'Chọn'
            Label:
                text: 'Model local'
                halign: 'right'
                text_size: self.size
            TextInput:
                id: local_model_input
                multiline: False
                hint_text: 'vd: qwen3:4b (Ollama) hoac file .gguf'
            Label:
                text: 'Tai model GGUF'
                halign: 'right'
                text_size: self.size
            BoxLayout:
                spacing: dp(6)
                Spinner:
                    id: dl_model_spin
                    text: 'Chon model'
                Button:
                    id: dl_btn
                    text: 'Tai'
                    size_hint_x: None
                    width: dp(70)
                    on_release: app.download_local_model()
            Label:
                text: 'Tien do tai'
                halign: 'right'
                text_size: self.size
            Label:
                id: dl_progress
                text: ''
                halign: 'left'
                valign: 'middle'
                text_size: self.size
            Label:
                text: 'Địa chỉ STT'
                halign: 'right'
                text_size: self.size
            TextInput:
                id: stt_url_input
                multiline: False
            Label:
                text: 'Key STT'
                halign: 'right'
                text_size: self.size
            TextInput:
                id: stt_key_input
                password: True
                multiline: False
            Label:
                text: 'Model STT'
                halign: 'right'
                text_size: self.size
            TextInput:
                id: stt_model_input
                multiline: False
            Label:
                text: 'Giọng nói (TTS)'
                halign: 'right'
                text_size: self.size
            Spinner:
                id: tts_voice_input
                text: ''
                values: ()
            Label:
                text: 'Đọc trả lời'
                halign: 'right'
                text_size: self.size
            Spinner:
                id: tts_spin
                text: 'Bật'
                values: 'Bật', 'Tắt'
            Label:
                text: 'Kiểm tra'
                halign: 'right'
                text_size: self.size
            Button:
                id: check_btn
                text: 'Kiểm tra kết nối'
                on_release: app.check_connection()
            Label:
                id: check_result
                text: ''
                size_hint_y: None
                height: dp(70)
                halign: 'left'
                valign: 'top'
                text_size: self.size
            BoxLayout:
                size_hint_y: None
                height: dp(48)
                spacing: dp(8)
                Button:
                    text: 'Tải danh sách model'
                    on_release: app.load_models()
                Button:
                    text: 'Lưu cài đặt'
                    bold: True
                    on_release: app.save_settings()

<RemindersScreen>:
    BoxLayout:
        orientation: 'vertical'
        padding: dp(10)
        spacing: dp(8)
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(6)
            TextInput:
                id: rem_text
                hint_text: 'Việc cần nhắc...'
                input_type: 'text'
                multiline: False
            TextInput:
                id: rem_min
                text: '10'
                hint_text: 'phút'
                multiline: False
                input_filter: 'int'
                size_hint_x: None
                width: dp(70)
            Button:
                text: 'Thêm'
                size_hint_x: None
                width: dp(70)
                on_release: app.add_reminder_from_ui()
        ScrollView:
            do_scroll_x: False
            BoxLayout:
                id: rem_list
                orientation: 'vertical'
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(4)
"""

Builder.load_string(KV)


class Bubble(Label):
    """Bong bóng chat 1 tin nhắn."""

    def __init__(self, role: str, text: str, **kwargs):
        palette = {
            "user": ((0.13, 0.45, 0.90, 1), (1, 1, 1, 1), "right"),
            "assistant": ((0.93, 0.94, 0.96, 1), (0.08, 0.08, 0.08, 1), "left"),
            "tool": ((1.0, 0.93, 0.7, 1), (0.25, 0.18, 0.0, 1), "left"),
            "error": ((0.85, 0.22, 0.20, 1), (1, 1, 1, 1), "left"),
        }
        bg, fg, align = palette.get(role, palette["assistant"])
        super().__init__(
            text=text,
            color=fg,
            halign=align,
            valign="middle",
            size_hint_y=None,
            **kwargs,
        )
        self._bg_color = bg
        with self.canvas.before:
            Color(*bg)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(
            pos=lambda _s, _p: setattr(self._bg, "pos", _p),
            size=lambda _s, _sz: setattr(self._bg, "size", _sz),
            width=lambda _s, w: setattr(self, "text_size", (max(w - dp(24), dp(40)), None)),
            texture_size=lambda _s, v: setattr(self, "height", v[1] + dp(16)),
        )


class RootLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.chat = ChatScreen(name="chat")
        self.settings = SettingsScreen(name="settings")
        self.reminders = RemindersScreen(name="reminders")
        sm = self.ids.sm
        sm.add_widget(self.chat)
        sm.add_widget(self.settings)
        sm.add_widget(self.reminders)
        sm.current = "chat"


class ChatScreen(Screen):
    pass


class SettingsScreen(Screen):
    def on_enter(self, _instance=None):
        app = App.get_running_app()
        if app:
            app.load_settings_to_ui()
            app._start_voice_populate()


class RemindersScreen(Screen):
    def on_enter(self, _instance=None):
        app = App.get_running_app()
        if app:
            app.refresh_reminders()


class XiaozhiApp(App):
    title = "Xiaozhi"

    def __init__(self, config: AppConfig | None = None, router: LLMRouter | None = None, **kwargs):
        super().__init__(**kwargs)
        self.app_config = config or AppConfig.load()
        self.router = router or LLMRouter(self.app_config)
        self.conn = db.connect(self.app_config.path.parent / "history.db")
        self.registry = build_default_registry(self.app_config, self.conn)
        self.assistant = None  # tạo sau khi có root (cần config)
        self.service = ReminderService(self.conn)
        self._busy = False
        self._root_layout: RootLayout | None = None

    # -- Vòng đời ------------------------------------------------------------
    def build(self) -> RootLayout:
        from xiaozhi.core.assistant import Assistant

        self._root_layout = RootLayout()
        self.assistant = Assistant(self.app_config, self.router, self.registry, self.conn)
        self.load_settings_to_ui()
        self.refresh_reminders()
        return self._root_layout

    def on_start(self) -> None:
        if self.assistant is None:
            from xiaozhi.core.assistant import Assistant

            self.assistant = Assistant(self.app_config, self.router, self.registry, self.conn)
        try:
            self.service.start()
        except Exception as exc:  # scheduler lỗi không được chặn UI
            log.warning("Không chạy được ReminderService: %s", exc)
        self._set_status(f"Chế độ: {self.app_config.mode} | Provider: {self.app_config.online_provider}")

    def on_stop(self) -> None:
        self.service.stop()

    # -- Tiện ích thread-safe --------------------------------------------------
    def _post(self, fn, *args) -> None:
        """Chạy `fn` trên main thread (an toàn cho Kivy)."""
        if threading.current_thread() is threading.main_thread():
            fn(*args)
        else:
            Clock.schedule_once(lambda _dt: fn(*args))

    def _run_async(self, fn) -> None:
        if self._busy:
            return
        self._busy = True

        def worker() -> None:
            try:
                fn()
            except Exception as exc:  # mọi lỗi đều phải hiện cho người dùng
                log.exception("Lỗi worker")
                self._post(self.add_message, "error", f"Lỗi: {exc}")
            finally:
                self._post(self._set_busy, False)

        threading.Thread(target=worker, daemon=True).start()

    def _set_busy(self, value: bool) -> None:
        self._busy = value

    def _status_label(self) -> Label | None:
        if not self._root_layout:
            return None
        return self._root_layout.ids.get("status")

    def _set_status(self, text: str) -> None:
        """Cập nhật nhãn trạng thái — an toàn khi gọi từ thread phụ."""
        if threading.current_thread() is not threading.main_thread():
            Clock.schedule_once(lambda _dt: self._set_status(text))
            return
        label = self._status_label()
        if label:
            label.text = text

    # -- Chat ------------------------------------------------------------------
    def show_screen(self, name: str) -> None:
        if self._root_layout:
            self._root_layout.ids.sm.current = name

    @property
    def chat_screen(self) -> ChatScreen:
        return self._root_layout.chat

    def add_message(self, role: str, text: str) -> None:
        """Thêm bong bóng chat — an toàn khi gọi từ thread phụ (tự về main thread)."""
        if threading.current_thread() is not threading.main_thread():
            Clock.schedule_once(lambda _dt: self.add_message(role, text))
            return
        box = self.chat_screen.ids.messages
        box.add_widget(Bubble(role, text))
        scroll = self.chat_screen.ids.scroll
        Clock.schedule_once(lambda _dt: setattr(scroll, "scroll_y", 0), 0.1)

    def send_text(self, text: str | None = None, background: bool = True) -> None:
        if text is None:
            text = self.chat_screen.ids.input.text
        text = (text or "").strip()
        if not text or self._busy:
            return
        self.chat_screen.ids.input.text = ""
        self.add_message("user", text)
        if background:
            self._run_async(lambda: self._ask_sync(text))
        else:
            self._ask_sync(text)

    def _ask_sync(self, text: str) -> None:
        self._set_status("Đang suy nghĩ...")
        result = self.assistant.ask(text)
        for ev in result.tool_events:
            self.add_message("tool", f"{ev.name}({ev.arguments}) → {ev.result[:140]}")
        if result.error:
            self.add_message("error", result.error)
            self._set_status("Lỗi — xem Cài đặt (key/mạng)")
            return
        self.add_message("assistant", result.text)
        self._set_status(f"Đang dùng: {result.provider}")
        if self.app_config.tts.get("enabled") and result.text:
            try:
                from xiaozhi.voice import tts

                voice = str(self.app_config.tts.get("voice", "")).strip() or tts.DEFAULT_VOICE
                tts.speak(result.text, voice=voice, block=False)
            except Exception as exc:
                log.info("TTS bỏ qua: %s", exc)

    def mic_pressed(self) -> None:
        if self._busy or getattr(self, "_mic_waiting", False):
            return

        from xiaozhi.voice import permission

        if permission.has_permission():
            self._start_mic_job()
            return

        # Android: chưa có quyền RECORD_AUDIO → xin trước (trên thread UI này)
        self._mic_waiting = True
        self._set_status("Đang xin quyền dùng mic...")

        def on_granted(granted: bool) -> None:
            # callback đến từ thread Java → lên main thread rồi xử lý
            Clock.schedule_once(lambda _dt: self._mic_permission_done(granted), 0)

        permission.request_permission(on_granted)

    def _mic_permission_done(self, granted: bool) -> None:
        self._mic_waiting = False
        self._set_status("")
        if granted:
            self._start_mic_job()
            return
        self.add_message(
            "error",
            "Bạn chưa cho phép dùng mic. Vào Cài đặt Android → Ứng dụng → Xiaozhi "
            "→ Quyền → bật \"Ghi âm\", rồi thử lại nhé.",
        )

    def _start_mic_job(self) -> None:
        if self._busy:
            return

        def job() -> None:
            self._set_status("Đang nghe (3 giây)...")
            from xiaozhi.voice import recorder, stt

            wav = recorder.record(3.0)
            # effective_stt(): key rỗng → dùng chung key Gemini (user dán 1 key)
            text = stt.transcribe(wav, self.app_config.effective_stt())
            if not text:
                self.add_message("error", "Không nghe rõ bạn nói gì")
                self._set_status("")
                return
            self.add_message("user", f"[mic] {text}")
            self._ask_sync(text)

        self._run_async(job)

    # -- Cài đặt -----------------------------------------------------------------
    def _ids(self):
        return self._root_layout.settings.ids

    def load_settings_to_ui(self) -> None:
        if not self._root_layout:
            return
        ids = self._ids()
        c = self.app_config
        ids.mode_spin.values = list(MODE_LABELS.values())
        ids.mode_spin.text = MODE_LABELS.get(c.mode, MODE_LABELS[MODE_AUTO])
        ids.prov_spin.text = c.online_provider
        try:
            ids.api_key_input.text = c.api_key_for(c.online_provider)
            ids.model_input.text = str(c.provider(c.online_provider).get("model", ""))
        except KeyError:
            ids.api_key_input.text = ""
            ids.model_input.text = ""
        ids.local_model_input.text = str(c.provider(c.local_provider).get("model", ""))
        ids.dl_model_spin.values = list(MODEL_PRESETS)
        if ids.dl_model_spin.text in ("Chon model", ""):
            ids.dl_model_spin.text = next(iter(MODEL_PRESETS))
        ids.stt_url_input.text = str(c.stt.get("base_url", ""))
        ids.stt_key_input.text = str(c.stt.get("api_key", ""))
        ids.stt_model_input.text = str(c.stt.get("model", ""))
        ids.tts_voice_input.text = str(c.tts.get("voice", ""))
        ids.tts_spin.text = "Bật" if c.tts.get("enabled") else "Tắt"


    # -- Chọn giọng nói (GD 15) ------------------------------------------------
    @staticmethod
    def _voice_load() -> list[str]:
        """Lấy danh sách giọng (chạy trên thread phụ) — lỗi -> []."""
        from xiaozhi.voice import tts

        try:
            return list(tts.list_voices())
        except Exception as exc:  # noqa: BLE001 — không được chặn UI
            log.debug("list_voices lỗi: %s", exc)
            return []

    def _apply_voice_values(self, values) -> None:
        """Nạp list giọng vào Spinner; giữ text đang lưu nếu không có trong list."""
        if not self._root_layout:
            return
        try:
            ids = self._ids()
            cur = str(ids.tts_voice_input.text or "").strip()
            vals = [str(v) for v in dict.fromkeys(values or []) if v]
            if cur and cur not in vals:
                vals = [cur] + vals
            ids.tts_voice_input.values = vals
            if not cur and vals:
                ids.tts_voice_input.text = vals[0]
        except Exception as exc:  # noqa: BLE001 — lỗi UI không được crash màn hình
            log.debug("nạp danh sách giọng lỗi: %s", exc)

    def _start_voice_populate(self) -> None:
        """Nạp list giọng bằng thread phụ khi mở Cài đặt (không chặn UI)."""

        def work() -> None:
            self._post(self._apply_voice_values, self._voice_load())

        threading.Thread(target=work, daemon=True).start()

    def save_settings(self) -> None:
        ids = self._ids()
        c = self.app_config
        c.mode = MODE_BY_LABEL.get(ids.mode_spin.text, MODE_AUTO)
        c.online_provider = ids.prov_spin.text.strip()
        c.set_provider_field(
            c.online_provider,
            api_key=ids.api_key_input.text.strip(),
            model=ids.model_input.text.strip(),
        )
        if c.local_provider in c.providers:
            c.set_provider_field(c.local_provider, model=ids.local_model_input.text.strip())
        c.stt.update(
            base_url=ids.stt_url_input.text.strip(),
            api_key=ids.stt_key_input.text.strip(),
            model=ids.stt_model_input.text.strip(),
        )
        c.tts.update(
            voice=ids.tts_voice_input.text.strip(),
            enabled=ids.tts_spin.text in ("Bật", "Bat"),
        )
        c.save()
        self.router.invalidate()
        from xiaozhi.core.assistant import Assistant

        self.assistant = Assistant(self.app_config, self.router, self.registry, self.conn)
        self._set_status("Đã lưu cài đặt")

    def fill_model(self, value: str) -> None:
        if value and value not in ("Chon", "Tải danh sách model"):
            self._ids().model_input.text = value

    # -- Tai model GGUF (che do Offline / llama.cpp) --------------------------
    def download_local_model(self) -> None:
        """Bam 'Tai': tai model da chon ve data dir; bam lan nua de huy."""
        ids = self._ids()
        thread = getattr(self, "_dl_thread", None)
        if thread is not None and thread.is_alive():
            self._dl_cancel = True
            ids.dl_progress.text = "Dang huy..."
            return

        name = ids.dl_model_spin.text
        url = MODEL_PRESETS.get(name)
        if not url:
            ids.dl_progress.text = "Hãy chọn model trước"
            return

        self._dl_cancel = False
        self._dl_last = 0.0
        ids.dl_btn.text = "Huy"
        ids.dl_progress.text = "Dang tai..."
        self._set_status(f"Dang tai model {name}...")

        def progress(done: int, total: int) -> None:
            now = time.monotonic()
            if now - self._dl_last < 0.5 and (total < 0 or done < total):
                return
            self._dl_last = now
            if total > 0:
                txt = f"Da tai {done * 100 // total}% ({done >> 20}/{total >> 20} MB)"
            else:
                txt = f"Da tai {done >> 20} MB"
            self._post(self._set_dl_progress, txt, ids)

        def job() -> None:
            try:
                path = download_model(
                    url,
                    local_models_dir(),
                    progress=progress,
                    cancel=lambda: self._dl_cancel,
                )
            except Exception as exc:
                self._post(self._dl_finished, str(exc), False, ids, None)
                return
            self._post(self._dl_finished, f"Da tai {path.name}", True, ids, path)

        self._dl_thread = threading.Thread(target=job, daemon=True)
        self._dl_thread.start()

    def _set_dl_progress(self, text: str, ids) -> None:
        ids.dl_progress.text = text

    def _dl_finished(self, msg: str, ok: bool, ids, path) -> None:
        ids.dl_btn.text = "Tai"
        if ok and path is not None:
            c = self.app_config
            c.set_provider_field("llamacpp", model=str(path))
            c.local_provider = "llamacpp"
            c.save()
            self.router.invalidate()
            try:
                ids.local_model_input.text = str(path)
            except Exception:
                pass
            ids.dl_progress.text = f"OK - da dung llama.cpp: {path.name}"
            self._set_status(f"Da tai model: {path.name}")
        else:
            ids.dl_progress.text = msg
            self._set_status(msg)

    def check_connection(self) -> None:
        ids = self._ids()

        def job() -> None:
            self._post(self._begin_check, ids)
            self.router.invalidate()
            results = self.router.check_connection()
            lines = [
                f"{name}: {'OK' if ok else 'LỖI'} — {reason}"
                for name, (ok, reason) in results.items()
            ]
            self._post(self._finish_check, lines, ids)

        self._run_async(job)

    def _begin_check(self, ids) -> None:
        ids.check_btn.disabled = True
        ids.check_result.text = "Đang kiểm tra..."
        self._set_status("Đang kiểm tra kết nối...")

    def _finish_check(self, lines: list, ids) -> None:
        ids.check_btn.disabled = False
        ids.check_result.text = "\n".join(lines)
        self._set_status("Đã kiểm tra kết nối")

    def load_models(self) -> None:
        ids = self._ids()
        name = ids.prov_spin.text  # đọc widget phải ở main thread

        def job() -> None:
            try:
                cfg = self.app_config.provider(name)
                models = presets.list_models(name, cfg, self.app_config.api_key_for(name))
                self._post(self._finish_models, models, ids, "")
            except Exception as exc:
                self._post(self._finish_models, [], ids, str(exc))

        self._run_async(job)

    def _finish_models(self, models: list, ids, error: str) -> None:
        if error:
            ids.check_result.text = f"Không tải được model: {error}"
        else:
            ids.model_list.values = list(models)
            ids.check_result.text = f"Đã tải {len(models)} model. Chọn từ ô bên trái."
        self._set_status("Xong")

    # -- Nhắc việc -----------------------------------------------------------------
    def refresh_reminders(self) -> None:
        if not self._root_layout:
            return
        box = self._root_layout.reminders.ids.rem_list
        box.clear_widgets()
        rows = db.list_reminders(self.conn, status="pending")
        if not rows:
            box.add_widget(Label(text="Chưa có nhắc việc nào.", size_hint_y=None, height=dp(40)))
            return
        for row in rows:
            line = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
            line.add_widget(
                Label(
                    text=f"#{row['id']} [{row['due_at'][:16].replace('T', ' ')}] {row['text']}",
                    halign="left",
                    valign="middle",
                    size_hint_x=0.8,
                )
            )
            btn = Button(text="Huy", size_hint_x=None, width=dp(70))
            btn.bind(on_release=lambda _b, rid=row["id"]: self.cancel_reminder_ui(rid))
            line.add_widget(btn)
            box.add_widget(line)

    def add_reminder_from_ui(self) -> None:
        ids = self._root_layout.reminders.ids
        text = ids.rem_text.text.strip()
        try:
            minutes = int(ids.rem_min.text or "10")
        except ValueError:
            minutes = 10
        if not text:
            self._set_status("Nhập nội dung nhắc việc trước")
            return
        from xiaozhi.tools.reminders import add_reminder

        try:
            out = add_reminder({"text": text, "due_in_minutes": minutes}, self.conn)
        except Exception as exc:
            self._set_status(str(exc))
            return
        ids.rem_text.text = ""
        self.refresh_reminders()
        self._set_status(out)

    def cancel_reminder_ui(self, reminder_id: int) -> None:
        db.cancel_reminder(self.conn, reminder_id)
        self.refresh_reminders()
        self._set_status(f"Đã huỷ nhắc việc #{reminder_id}")


def run_app(config: AppConfig | None = None, router: LLMRouter | None = None) -> int:
    """Khởi động GUI (điểm vào từ main.py)."""
    import os

    os.environ.setdefault("KIVY_NO_ARGS", "1")
    if sys.platform != "android":
        from kivy.core.window import Window

        Window.size = (1100, 760)
    app = XiaozhiApp(config=config, router=router)
    app.run()
    return 0
