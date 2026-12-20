# AGENTS.md

Project: trợ lý AI giống Xiaozhi bằng Python, chạy trên Windows, Android, và máy tính bảng. Mã nguồn đã trong `src/xiaozhi/` (GĐ 0–6 xong; APK thật còn chờ GitHub Actions) — xem `PLAN.md` để biết tiến độ và các quyết định thiết kế đã chốt.

## Quy tắc bắt buộc (workflow)

1. **Luôn đọc `PLAN.md` trước khi làm việc** để nắm tiến độ hiện tại.
2. **Khi nhận yêu cầu mới, lập kế hoạch chi tiết dạng checklist `- [ ]` vào `PLAN.md`** (thêm mục/giai đoạn mới), chia nhỏ đến mức mỗi bước kiểm thử được. Không bắt đầu code trước khi checklist đã nằm trong `PLAN.md`.
3. **Làm xong + kiểm thử xong mỗi bước nhỏ → bắt buộc đổi `- [ ]` thành `- [x]` trong `PLAN.md` trước khi sang bước tiếp theo.**
   - Không đánh dấu `[x]` khi chưa chạy kiểm thử thật.
   - Bị chặn → ghi lý do ngay dưới bước đó, giữ nguyên `[ ]`.
4. Không làm lại các bước đã `[x]` trừ khi người dùng yêu cầu.
5. Không hardcode API key/khoá bí mật; lấy từ biến môi trường hoặc file cấu hình người dùng (không commit).
6. UI và câu trả lời cho người dùng bằng tiếng Việt.

## Thiết kế đã chốt (không tự ý đổi)

- **UI:** Kivy — một codebase cho Windows + Android + tablet; responsive.
- **Cấu trúc:** mã nguồn trong `src/xiaozhi/`, test trong `tests/`, đóng gói trong `packaging/windows/` và `packaging/android/`.
- **LLM:** lớp OpenAI-compatible duy nhất, preset cho **Gemini (mặc định)**, Groq, OpenRouter, Ollama. Cần `LLM Router` có 3 chế độ: *Tự động* (mạng OK → Gemini, lỗi/tắt mạng → local), *Chỉ Gemini*, *Chỉ Offline*.
- **Offline:** PC → Ollama (`localhost:11434`); Android → llama.cpp nhúng, model GGUF nhỏ (1–4B) tải trong app.
- **Giọng nói:** STT online = Gemini/Groq Whisper; TTS = `edge-tts` (giọng `vi-VN-HoaiMyNeural` / `vi-VN-NamMinhNeural`) trên PC, **Android dùng TTS hệ thống** (`TextToSpeech` qua jnius — không phụ thuộc edge-tts/pygame); **chọn giọng trong Cài đặt** (`tts.list_voices()` lọc giọng vi, Android `setVoice`); offline PC = faster-whisper + Piper; gõ chữ dự phòng.
- **Công cụ (tool calling):** `open_web`, `open_app` (Windows: `os.startfile`/`subprocess`; Android: jnius `PackageManager` — cần `<queries>` trong manifest cho Android 11+), `reminders` (SQLite + APScheduler + thông báo), `get_time`. Phải có fallback "tool calling bằng prompt JSON" cho model không hỗ trợ function calling.
- **Đóng gói:** Windows = PyInstaller + Inno Setup; Android = Buildozer trên GitHub Actions (máy không có Java/WSL/Docker).
- **Giới hạn đã biết:** Android không chính thức hỗ trợ Ollama (đó là lý do nhúng llama.cpp); nhắc việc khi app Android bị tắt hẳn cần AlarmManager native — bản đầu chỉ nhắc khi app đang chạy.

## Quy ước kỹ thuật

- Python 3.10+ (máy hiện có 3.12).
- Android build qua `packaging/android/buildozer.spec` (buildozer chỉ đọc spec ở thư mục hiện tại → phải copy về gốc trước khi build; CI đã làm sẵn); PC build qua `packaging/windows/`. Entry point: Android = `src/main.py`, PyInstaller = `packaging/windows/entry.py`. Không dùng thư viện desktop-only (ví dụ `sounddevice`, `pyaudio`, `edge-tts`, `pygame`) ở module chạy trên Android — đặt trong nhánh adapter nền tảng riêng (đã có guard + test giả lập android).
- Test: `python -m pytest`; test riêng từng file: `python -m pytest tests/test_tên_file.py`. Chạy test trước khi đánh dấu `[x]` cho bước có liên quan.
