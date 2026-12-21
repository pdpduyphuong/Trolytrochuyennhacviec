# Xiaozhi — Trợ lý AI cá nhân (Windows + Android + máy tính bảng)

Trợ lý AI giống Xiaozhi viết bằng **Python + Kivy**: trò chuyện, mở ứng dụng, mở
trang web, nhắc việc, giọng nói (nói vào — máy nói lại), chạy được cả **online**
(Gemini) lẫn **offline** (Ollama trên PC, llama.cpp nhúng trên Android).

> Trạng thái: đang trong giai đoạn xây dựng đầu tiên — xem `PLAN.md` để biết
> bước nào đã xong, bước nào đang chờ.

## Tính năng

| Tính năng | Chi tiết |
|---|---|
| Trò chuyện | Giao diện chat (bong bóng), giữ lịch sử trong SQLite |
| Mở web / mở app | `mở google.com`, `mở notepad` (Windows) / gọi app Android |
| Nhắc việc | Nhắn + hẹn giờ (APScheduler), thông báo hệ thống |
| Giọng nói | Mic push-to-talk → STT (Gemini/Groq Whisper) → trả lời → TTS (`edge-tts` giọng vi-VN, **chọn được giọng** trong Cài đặt; Android = TTS hệ thống) |
| Chế độ mạng | **Tự động** (mạng OK → Gemini, lỗi/tắt mạng → local) / **Chỉ online** / **Chỉ offline** |
| Provider | Gemini (mặc định), Groq, OpenRouter, Ollama — cùng một lớp OpenAI-compatible |
| Offline PC | Ollama tại `localhost:11434` |
| Offline Android | TTS dùng **hệ thống** (TextToSpeech), LLM local = **llama.cpp nhúng** + tải model GGUF trong app (Qwen3 0.6/1.7/4B) |

## 1. Cài để phát triển (PC)

Yêu cầu: **Python 3.10+** (đã thử trên 3.12, Windows).

```powershell
pip install -r requirements.txt
$env:PYTHONPATH = "src"          # PowerShell — Bash: export PYTHONPATH=src
python -m xiaozhi                # mở giao diện đồ hoạ
```

### Lấy API key Gemini (miễn phí)

1. Vào <https://aistudio.google.com/apikey> → **Create API key**.
2. Mở app → tab **Cài đặt** → chọn provider `gemini` → dán key → **Lưu**.
   (Key chỉ lưu trong file cấu hình cục bộ ở thư mục dữ liệu người dùng —
   `config.json` nằm trong `.gitignore`, **không** nằm trong mã nguồn.)

   > **Android:** file cấu hình nằm trong thư mục riêng của app trên máy
   > (không copy từ PC sang được) nên bạn **dán key ngay trên điện thoại**:
   > mở app → **Cài đặt** → dán key vào ô *API key* → **Lưu**. Sau đó bấm
   > **Kiểm tra kết nối** để xác nhận.

Cách khác (không cần giao diện): biến môi trường

```powershell
$env:GEMINI_API_KEY = "AIza..."        # hoặc XIAOZHI_API_KEY_GEMINI
```

### Chạy offline (không cần mạng/key)

```powershell
# mô phỏng AI — thử mọi tính năng không cần key
python -m xiaozhi --cli --provider mock "xin chào"
python -m xiaozhi --cli --provider mock "mở google.com"
python -m xiaozhi --cli --provider mock "nhắc việc 10 phút nữa họp"

# AI thật trên máy (cần cài Ollama + tải model, ví dụ: ollama pull qwen3:4b)
python -m xiaozhi --mode offline --provider ollama "hôm nay trời thế nào"
```

Trên **Android**: llama.cpp đã nhúng trong APK — mở *Cài đặt* → chọn preset model (Qwen3 0.6B / 1.7B / 4B) → **Tải** (có tiến độ, tải dở tiếp tục được) → chuyển chế độ mạng sang **Chỉ offline**.

Lệnh hữu ích khác:

```powershell
python -m xiaozhi --check      # kiểm tra key/kết nối các provider
python -m xiaozhi --tools      # liệt kê công cụ (open_web, open_app, reminders…)
python -m xiaozhi --version
```

### Chạy test

```powershell
python -m pytest tests          # toàn bộ (~2 phút, có test mic/TTS thật)
python -m pytest tests/test_ui.py   # riêng test giao diện
```

## 2. Build bản cài cho Windows

Cần cài sẵn: `pip install pyinstaller` và [Inno Setup 6](https://jrsoftware.org/isinfo.php)
(đã thử với 6.7.3 qua `winget install jrsoftware.innosetup`).

```powershell
# 1) Build thư mục app (Xiaozhi.exe)
python -m PyInstaller packaging\windows\xiaozhi.spec --noconfirm --clean

# 2) Build trình cài đặt
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" packaging\windows\installer.iss
```

Kết quả:

- `dist\Xiaozhi\Xiaozhi.exe` — app portable (chạy trực tiếp, không cần cài).
- `dist\XiaozhiSetup.exe` (~68 MB) — trình cài đặt: cài vào `%LOCALAPPDATA%\Programs\Xiaozhi`,
  có menu Start, tuỳ chọn tạo icon màn hình, gỡ sạch bằng app Gỡ cài đặt của Windows.

> Inno Setup bản tiếng Anh: giao diện trình cài đặt mặc định là tiếng Anh;
> giao diện **ứng dụng** vẫn 100% tiếng Việt.

## 3. Build APK cho Android

Máy local **không** có Java/WSL/Docker → build APK bắt buộc chạy trên
**GitHub Actions** (miễn phí cho repo công khai):

1. Tạo repo GitHub mới, push toàn bộ dự án này lên (cần cài `git` +
   tài khoản GitHub):

   ```powershell
   git init
   git add .
   git commit -m "Xiaozhi v0.1.0"
   git remote add origin https://github.com/<tai-khoan>/xiaozhi.git
   git push -u origin main
   ```

2. Vào tab **Actions** → chọn **Android APK** → **Run workflow**
   (hoặc build tự chạy sau mỗi lần push vào `main`).
3. Build xong (~40–90 phút lần đầu, lần sau có cache nhanh hơn) → tải file
   `.apk` ở tab **Artifacts** → cài vào máy (cho phép "cài từ nguồn không rõ").

Build local (chỉ trên máy có WSL2/Ubuntu):

```bash
sudo apt install openjdk-17-jdk
pip install buildozer
cp packaging/android/buildozer.spec .    # buildozer chỉ đọc spec ở thư mục hiện tại
buildozer -v android debug               # APK ra thư mục bin/
```

Quyền của app: Internet, micro (nói), thông báo (nhắc việc), VIBRATE.
`<queries>` đã cấu hình sẵn (`packaging/android/extra_manifest.xml`) để
`open_web`/`open_app` hoạt động từ Android 11+.

## 4. Cấu trúc thư mục

```
src/xiaozhi/          mã nguồn app
  llm/                client OpenAI-compatible + Router (Tự động/Online/Offline)
  core/               bộ điều phối: chat + tool calling + push-to-talk
  tools/              open_web, open_app, reminders, get_time, system
  voice/              ghi âm, STT, TTS (edge-tts / TTS hệ thống Android)
  app/                giao diện Kivy (Chat / Cài đặt / Nhắc việc)
  adapters/           mở app, thông báo (theo nền tảng)
  storage/            SQLite (lịch sử chat, nhắc việc)
src/main.py           entry point Android (python-for-android)
tests/                pytest (~116 test)
packaging/windows/    PyInstaller spec + Inno Setup installer
packaging/android/    buildozer.spec + <queries>
.github/workflows/    CI build APK
PLAN.md               kế hoạch + tiến độ (checklist)
AGENTS.md             quy tắc làm việc của dự án
```

## 5. Giới hạn đã biết

- **APK thật**: tải ở tab Actions → Artifacts sau mỗi lần build (~16 phút). Bản run #11 (20/12) đã có llama.cpp nhúng + nút tải model.
- Nhắc việc trên Android chỉ nhắc khi app đang chạy (cần AlarmManager native để
  nhắc khi app đã tắt — ngoài phạm vi bản đầu).
- STT/TTS **offline trên PC** (faster-whisper, Piper) chưa cài — đang dùng
  online; muốn offline thì cài thêm, code đã có guard.
- Ollama chưa hỗ trợ chính thức trên Android → bản Android dùng **llama.cpp nhúng**
  (có trong APK) + model GGUF tải ngay trong app; Ollama vẫn là lựa chọn cho PC.

## 6. Cấu hình & bảo mật

- File cấu hình: `%APPDATA%\Xiaozhi\config.json` (Windows),
  `~/.xiaozhi/config.json` (Linux), app-private dir (Android).
  Override bằng biến `XIAOZHI_DATA_DIR`.
- API key: dán trong Cài đặt, hoặc env `XIAOZHI_API_KEY_<PROVIDER>` /
  `GEMINI_API_KEY`. **Không** hardcode trong mã nguồn, không commit key.
- Nhật ký: `xiaozhi.log` cùng thư mục dữ liệu.
