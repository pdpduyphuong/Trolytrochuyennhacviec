# PLAN.md — Tiến độ dự án Trợ lý AI Xiaozhi (Python)

> Quy tắc: đọc file này trước khi làm việc. Khi nhận yêu cầu mới → thêm checklist `- [ ]` tại đây. Làm xong + kiểm thử xong một bước → đổi thành `[x]` ngay. Không đánh dấu `[x]` nếu chưa kiểm thử thật. Bị chặn → giữ `[ ]` và ghi lý do ngay bên dưới.

Trạng thái: **GĐ 0–17 xong (trừ test máy thật còn chờ user: nhắc việc, giọng nói, run16) — 219/220 test xanh; APK run #16 (đủ fix GĐ 15/16/17) đã tải về `dist/` + verify** — ngày 2026-12-21

---

## GĐ 0 — Khung dự án
- [x] Tạo `AGENTS.md` (quy tắc workflow 3 mục + quyết định thiết kế)
- [x] Tạo `PLAN.md` này với toàn bộ checklist GĐ 0–7
- [x] Tạo cấu trúc thư mục `src/xiaozhi/`, `tests/`, `packaging/`, `pyproject.toml`, `requirements.txt`
- [x] `config.py`: nạp/lưu cấu hình JSON (provider, API key, model, chế độ mạng) vào thư mục dữ liệu người dùng — test: tạo/lấy lại config (7 test)
- [x] Setup logging + `.gitignore` (loại trừ key/secrets) — test: file log tạo được, setup lặp lại không nhân đôi handler
- [x] Chạy `python -m pytest` toàn bộ phải xanh trước khi sang GĐ 1 — **8/8 passed (2026-12-18)**

## GĐ 1 — Lõi trợ lý (LLM + hội thoại)
- [x] `llm/base.py`: kiểu dữ liệu (ChatMessage, ToolSpec, ToolCall, ChatReply) + interface LLMClient — test: mock client hoạt động
- [x] `llm/openai_compat.py`: client HTTP thuần (`requests`) gọi endpoint OpenAI-compatible, parse text + tool_calls — test: mock HTTP (no network) — 8 test
- [x] `llm/presets.py`: preset Gemini (mặc định), Groq, OpenRouter, Ollama, OpenAI, mock — test: build_client đúng theo config, list_models
- [x] `llm/prompt_tools.py`: chế độ tool calling bằng prompt JSON (fallback cho model không hỗ trợ function calling) — test: parse JSON từ câu trả lời mẫu — 5 test
- [x] `llm/router.py`: 3 chế độ Tự động / Chỉ Gemini / Chỉ Offline, tự fallback khi lỗi mạng hay `429` — test: mô phỏng lỗi mạng → chuyển provider — 9 test
- [x] `storage/db.py`: SQLite lưu lịch sử hội thoại — test: lưu/đọc lại với db tạm — 4 test (kèm nhắc việc)
- [x] `core/assistant.py`: bộ điều phối (tin nhắn → LLM → tool → trả lời, tối đa 5 vòng) — test: dùng mock LLM + tool giả lập — 5 test
- [x] `main.py` + `__main__.py`: CLI chat (`python -m xiaozhi --cli "xin chào"`), chế độ `--provider mock` chạy offline — test: chạy thật bằng subprocess (6 test)
- [x] Chạy `python -m pytest` toàn bộ xanh — **46/46 passed (2026-12-18)**

## GĐ 2 — Công cụ (mở web, mở ứng dụng, nhắc việc)
- [x] `tools/registry.py`: đăng ký tool + JSON schema + dispatch an toàn — test: gọi đúng/sai tên, thiếu tham số, trùng tên — 8 test
- [x] `tools/web.py`: `open_url` (chỉ http/https, có `dry_run` cho test) — test: dry_run + từ chối ftp/file/javascript — 8 test
- [x] `tools/apps.py` + `adapters/app_launcher.py`: `open_app` cho Windows (`shutil.which`/`os.startfile`) và Android (jnius, có guard) — test: dry_run trên Windows, tìm notepad thật, tên lạ báo lỗi, thiếu jnius báo "Android". **Đã sửa bug:** đường dẫn phổ biến từng gán nhầm Chrome cho mọi app lạ
- [x] `tools/system.py`: `get_time`, `get_date` — test: đúng định dạng tiếng Việt
- [x] `tools/reminders.py`: thêm/liệt kê/huỷ nhắc việc + `ReminderService` (SQLite + APScheduler + thông báo) — test: db tạm, gọi check đến hạn thủ công, notifier lỗi không sập service — 9 test
- [x] `adapters/notifier.py`: thông báo Windows (plyer) / Android (jnius) / fallback in log — test: không ném exception
- [x] Ghép tool vào assistant: LLM thật (mock) gọi tool và kết quả quay lại — test: vòng tool-call hoàn chỉnh (add_reminder → db, open_url dry_run) + CLI end-to-end đã chạy thật
- [x] Chạy `python -m pytest` toàn bộ xanh — **80 passed, 1 skipped (test Android, đúng chủ đích) (2026-12-18)**

## GĐ 3 — Giọng nói (STT/TTS)
- [x] `voice/recorder.py`: ghi âm WAV đa nền tảng (Windows: sounddevice+numpy; Android: jnius — guard) — test: ghi 0.4s ra WAV 16kHz hợp lệ (mic thật), guard Android đúng
- [x] `voice/tts.py`: `edge-tts` sinh MP3 tiếng Việt + phát (pygame trên PC, MediaPlayer jnius trên Android) — test: sinh MP3 thật + phát qua loa (cần mạng — đã chạy thật)
- [x] `voice/stt.py`: STT qua OpenAI-compatible `/audio/transcriptions` (Groq/Whisper) — test: mock HTTP — 5 test (thành công, 429, mất mạng, thiếu file)
- [x] Chế độ offline PC: import có guard cho faster-whisper/Piper (chưa cài → ghi chú) — test: import không crash, báo rõ hướng cài
- [x] Push-to-talk trong assistant (`ask_from_audio`): mic → STT → chat — test: mock STT (kể cả STT rỗng/mất mạng)
- [x] Chạy `python -m pytest` toàn bộ xanh — **94 passed, 1 skipped (2026-12-18)**

## GĐ 4 — Giao diện Kivy
- [x] `app/kivy_app.py`: App chính, màn hình Chat (bong bóng, ô nhập, nút mic), responsive điện thoại/máy tính bảng/PC — **đã sửa 3 bug khi kiểm thử thật:** trùng screen (KV + Python), tên `config` đụng thuộc tính ConfigParser của Kivy (đổi thành `app_config`), tạo widget ngoài main thread (tự chuyển về main thread)
- [x] Màn hình Cài đặt: chọn provider (preset), dán API key, chế độ mạng (Tự động/Gemini/Offline), chọn model, nút "Kiểm tra kết nối" + "Tải danh sách model"
- [x] Màn hình Nhắc việc: danh sách + thêm/huỷ
- [x] Smoke test: khởi tạo App + build widget tree trong test (không vào vòng lặp sự kiện) — 9 test UI
- [x] Kiểm thử GUI thật: cửa sổ mở, chuyển đủ 3 màn hình, chat mock ("xin chào", "mở google.com"), trạng thái "Đang dùng: mock", ReminderService start/stop sạch, exit code 0 (script Clock tự đóng sau 4s)
- [x] Chạy `python -m pytest` toàn bộ xanh — **104 passed, 1 skipped (2026-12-18)**

## GĐ 5 — Đóng gói Windows
- [x] `packaging/windows/xiaozhi.spec` (PyInstaller, ẩn console, đóng data) — test: build ra `dist/Xiaozhi/Xiaozhi.exe` thành công
- [x] Chạy exe đã build: `Xiaozhi.exe --cli --provider mock "xin chào"` → exit 0, có trả lời, tạo history.db; exe GUI mở cửa sổ, sống >7s
- [x] `packaging/windows/installer.iss` (Inno Setup) — test: cài Inno Setup 6.7.3 qua winget, biên dịch `XiaozhiSetup.exe` (68.4 MB), **cài silent thật** → chạy được → gỡ sạch. **Đã sửa 2 lỗi:** comment `#`→`;`, bỏ `Vietnamese.isl` (Inno không có), `x64`→`x64compatible`
- [x] Ghi hướng dẫn build vào README — *(hoàn thành ở GĐ 7)*

## GĐ 6 — Đóng gói Android (Buildozer + GitHub Actions)
- [x] `config.py`: thư mục dữ liệu Android (`ANDROID_PRIVATE`/`ANDROID_ARGUMENT`) thay vì `~/.xiaozhi` — test: monkeypatch env + `sys.platform` (3 test)
- [x] `voice/tts.py`: `speak()` trên Android dùng TTS hệ thống (jnius `TextToSpeech`, chờ `onInit`) — không phụ thuộc edge-tts — test: fake `jnius` trong `sys.modules` (nói được / thiếu jnius báo lỗi / PC giữ nguyên edge-tts)
- [x] `src/main.py`: entry point Android (set `KIVY_NO_ARGS` + cắt `sys.argv` trước khi chạy) — test: import đặt đúng env, `main_android()` cắt argv còn 1 phần tử
- [x] `packaging/android/buildozer.spec` (quyền mic/notify/internet, `<queries>` qua `extra_manifest_xml`, requirements chỉ gồm package có recipe p4a — **đã đối chiếu danh sách recipe thật của python-for-android**: requests/plyer/apscheduler là pure-python → pip tự cài) — test: configparser đọc được + **`Buildozer.check_configuration_tokens()` chạy thật → TOKENS_OK**
- [x] `packaging/android/extra_manifest.xml`: `<queries>` cho `open_web`/`open_app` trên Android 11+ — test: parse XML, root = `queries`
- [x] `.github/workflows/android.yml`: JDK 17 + cache `.buildozer` + copy spec về gốc + `buildozer android debug` + upload `bin/*.apk` — test: PyYAML parse + assert đủ bước
- [x] APK thật chỉ build được sau khi push lên GitHub → **đã có**: run #6 trên Actions xanh, artifact `xiaozhi-apk` (2026-12-19)
- [x] Ghi hướng dẫn build APK vào README — *README mục 3 (cả 3 cách: GitHub Actions / local WSL / lưu ý)*

## GĐ 8 — Git & APK thật (19/12/2026)
- [x] Cấu hình git (identity local: `pdpdu <pdpdu@users.noreply.github.com>` — user đã chọn) — test: `git config user.name/user.email` có giá trị
- [x] `git init -b main` + commit lần đầu toàn dự án — test: `git status` sạch (CLEAN=True), `git log --oneline` có commit `5108406` (59 file, không file >2MB)
- [x] Rà `.gitignore`: thêm `config.json` + `.pytest_cache/` — test: `git check-ignore -v` đúng 6/6 (`config.json`, `dist/`, `build/`, `*.db`, `*.log`, `.pytest_cache/`)
- [x] Push lên GitHub — remote `origin` = `https://github.com/pdpduyphuong/Trolytrochuyennhacviec.git`; push lần 2 sau khi mở lại cửa sổ đăng nhập → `* [new branch] main -> main`, `PUSH_EXIT=0` (2026-12-19)
- [x] Chờ workflow "Android APK" trên Actions chạy xanh → tải artifact APK thật → **run #6 `success` (04:39–04:56 UTC, 17 phút), artifact `xiaozhi-apk` 29.858.934 byte** — tải về `dist/xiaozhi-0.1.0-arm64-v8a-debug.apk` (29.957.697 byte) + kiểm tra thật: `zipfile.testzip()` OK, có `AndroidManifest.xml`/`classes.dex`/`resources.arsc`, `lib/arm64-v8a/` đủ (libpybundle 21 MB, libpython3.14, SDL2, openssl, sqlite)
- [ ] Cài APK lên điện thoại/tablet thật, kiểm thử: mở app, chat mock, mic, nhắc việc — ghi kết quả tại đây
  - *Đã xác nhận (qua GĐ 10/14): app mở được, chat chạy, mic ghi + STT được; còn **nhắc việc** chưa xác nhận*

## GĐ 9 — Sửa lỗi CI build APK (19/12/2026)
- [x] Đọc log Actions thật (dùng credential Git Credential Manager, không cần đăng nhập web) — tìm ra nguyên nhân: **buildozer 1.6.0 tự chọn `build-tools;38.0.0-rc2` rồi stringify mất dấu `-` → `sdkmanager` báo "Failed to find package"** (bug upstream, 1.6.0 đã là bản mới nhất)
- [x] `packaging/android/patch_buildozer.py`: vá `_android_list_build_tools_versions` — bỏ package pre-release, chỉ lấy bản final (vd. 37.0.0) — test: patch bản copy của file thật + idempotent + kiểm chứng `packaging.version` (rc2 là prerelease, `str(parse(37.0.0))` khớp tên package) → 6 test `tests/test_patch_buildozer.py` xanh; chú ý: **không import `buildozer.targets.android`** (bản Windows chủ động raise `NotImplementedError`) → dò đường dẫn qua `importlib.util.find_spec`; indent guard lấy từ dòng anchor, không hardcode
- [x] Gọi patch trong `.github/workflows/android.yml` sau bước cài buildozer — test: YAML parse + có bước `patch_buildozer.py` + thứ tự install → patch → build (`tests/test_android_packaging.py`) → tổng suite **123 passed, 1 skipped**
- [x] Lỗi thứ 2 (run #2, sau khi vá RC): buildozer giờ chọn đúng `build-tools;37.0.0` nhưng **sdkmanager bỏ qua vì license chưa accept** (`accept? (y/N)` không có stdin → "Aidl not found") → thêm `android.accept_sdk_license = True` vào `buildozer.spec` (buildozer tự dùng pexpect trả lời `y`) + test `app.getboolean(...)` trong `test_buildozer_spec_keys`
- [x] Lỗi thứ 3 (run #3): license OK, build đi tới **recipe libffi** rồi chết — `configure.ac:215: possibly undefined macro: LT_SYS_SYMBOL_USCORE` → docstring recipe libffi của p4a ghi rõ cần **`libltdl-dev`** (macro đó nằm trong đó) → thêm vào bước apt + test `test_workflow_cai_libltdl_cho_recipe_libffi`
- [x] Lỗi thứ 4 (run #4, build 12 phút): đi tới bước cài pure-python rồi chết — `charset_normalizer-3.5.3-cp314-cp314-android_24_arm64_v8a.whl is not a supported wheel on this platform`. Nguyên nhân: p4a resolve với `--platform android` rồi ghi **URL wheel android** vào requirements.txt, nhưng lệnh pip cài cuối **thiếu `--platform`** → pip tính tag theo máy host. Sửa: `packaging/android/patch_p4a.py` (thêm đúng bộ cờ của bước resolve vào lệnh cài cuối) + clone p4a trước khi build trong workflow. **Đã test thật với pip 26.3.1** (đúng bản CI): không cờ → reproduces đúng lỗi, có cờ → cài thành công
- [x] Lỗi thứ 5 (run #5): vá p4a **không ăn** vì vá nhầm chỗ — buildozer đặt p4a ở **`.buildozer` NGAY TRONG thư mục dự án** (`platform_dir = buildozer_dir/android/platform`), còn `~/.buildozer` chỉ chứa SDK/NDK → traceback vẫn ở dòng 927 cũ. Sửa: `patch_p4a.py` dò ứng viên theo thứ tự **cwd trước, home sau** (`candidate_dirs()`), workflow clone vào `$PWD/.buildozer/...` + test `test_find_p4a_build_py_tim_theo_cwd_truoc` và test chặn `$HOME/.buildozer` trong workflow → **132 passed, 1 skipped**
- [x] Push → chạy lại Actions → theo dõi: **run #6 `success`** — Build APK + Upload APK đều xanh (job 04:39:02 → 04:56:18 UTC, 17 phút 16 giây); cả 5 lỗi GĐ 9 đã vá hết, không còn lỗi nào ở bước sau
- [x] APK thật: **`dist/xiaozhi-0.1.0-arm64-v8a-debug.apk`** — 29.957.697 byte (28,6 MB), tải từ artifact `xiaozhi-apk` của run #6, đã kiểm tra cấu trúc zip/APK hợp lệ (xem GĐ 8)

## GĐ 10 — Sửa crash khi mở app KHÔNG có tham số (Windows + Android) (19/12/2026)
> Triệu chứng user báo: Android cài xong → hiện loading vài giây rồi tắt; Windows chạy exe → hộp thoại `entry.py:18 → xiaozhi\main.py:155 UnboundLocalError: cannot access local variable 'router'`.
> Nguyên nhân (đã đọc code): `main()` chỉ tạo `router` khi có `--check/--tools/--cli/--gui/text`; chạy không tham số (đúng như entry Windows và `src/main.py` trên Android) nhảy thẳng `return launch_gui(config, router)` → `router` chưa tồn tại.
- [x] `src/xiaozhi/main.py`: nhánh không tham số cũng tạo `router` rồi mở GUI — test: `main([])` + `launch_gui` giả (monkeypatch) → trả về đúng, `router` là `LLMRouter`; cờ `--gui` vẫn chạy; các nhánh `--check/--tools/--cli` giữ nguyên → thêm 3 test trong `tests/test_cli.py` (patch luôn `setup_logging` để không làm nhiễu test logging idempotent)
- [x] Chạy `python -m pytest` toàn bộ xanh — **135 passed, 1 skipped (2026-12-19)**
- [x] Build lại exe Windows bằng `packaging/windows/` + chạy thật entry → hết hộp thoại lỗi — `Xiaozhi.exe --version` exit 0, `--check --provider mock` exit 0, **chạy không tham số → GUI Kivy mở được, sống >12 giây, không còn `UnboundLocalError`**
- [x] Push → Actions build APK mới → tải artifact (bản vá) — push `6da4ba5` → **run #7 `success`** (job 05:46:03 → 06:02:17 UTC, 16 phút 14 giây, Build APK + Upload APK đều xanh); APK mới **29.957.425 byte** (sha256 `fd002fae5752e1ec`), ghi đè `dist/xiaozhi-0.1.0-arm64-v8a-debug.apk`, kiểm tra zip/APK hợp lệ (`AndroidManifest.xml`, `classes.dex`, 13 file `lib/arm64-v8a/`) — **2026-12-19**
- [x] Cài APK lên máy thật → xác nhận app mở được, không còn loading rồi tắt — **user báo "đã chạy" (19/12)**
- [ ] Test đầy đủ trên máy thật: chat mock, mic, nhắc việc — ghi kết quả tại đây (chưa xác nhận hết)
  - *Đã xác nhận: app mở + chat + mic (screenshot 20/12, GĐ 14); còn **nhắc việc** chưa xác nhận*

## GĐ 11 — Cấu hình mặc định Gemini cho người dùng (19/12/2026)
> Yêu cầu user: cấu hình Gemini làm mặc định + dán API key Google của họ.
> Nguyên tắc (AGENTS.md): key KHÔNG commit — chỉ ghi vào file config người dùng (`%APPDATA%\Xiaozhi\config.json`, đã nằm trong `.gitignore`) hoặc biến môi trường.
- [x] Kiểm tra key Gemini người dùng thật (không in key ra log/output) → **phát hiện bug mới:** `--check --provider gemini` trả `Chưa có cấu hình cho nhà cung cấp: gemini` (exit 1) dù config mặc định có gemini
- [x] **Sửa bug `llm/presets.py:43`:** `if name not in cfg` kiểm tra tên provider trong dict *của chính provider đó* (`base_url/api_key/model`) → luôn đúng "không có" → mọi provider thật bị `LLMError`, chỉ `mock` chạy được (bug từ commit đầu, chưa có test nào gọi `build_client` với provider thật) — sửa guard theo nghĩa đúng (cfg rỗng / thiếu `base_url` thì báo lỗi) + 6 test trong `tests/test_llm_presets.py` (build được mọi provider mặc định, mock vẫn chạy, `router.client("gemini")` không ném)
- [x] Chạy lại `--check --provider gemini` với key thật → **`[OK ] gemini: OK`, exit 0** — key hợp lệ (không cần đổi key mới)
- [x] `--check` **`OK`** — key người dùng hợp lệ; nhưng chat thật lỗi **HTTP 404: `gemini-2.5-flash` no longer available to new users** → thử thật 3 ứng viên: `gemini-3.5-flash` **OK**, `gemini-flash-latest` 503, `gemini-3.5-flash-lite` OK
- [x] Đổi default model Gemini — thử tiếp `gemini-3.5-flash` **treo >40s liên tục** (curl/PowerShell/Python đều treo, reproduce nhiều lần) → chọn **`gemini-3.5-flash-lite`** (Google khuyến nghị trong thông báo lỗi; đo 0.8s) — `config.py` + test; đã ghi đè vào config người dùng
- [x] CLI trả exit code ≠ 0 khi chat lỗi — `cmd_cli` giờ trả 1 khi `result.error` + test `test_cli_loi_tra_exit_code_khac_0` (gemini không key trong config tạm → exit 1); kèm làm hermetic `run_cli` (loại key khỏi env test)
- [x] **Vòng tool với Gemini lỗi 400 `thought_signature`:** Gemini 3.5 trả `extra_content.google.thought_signature` (ở message và từng tool_call) nhưng `openai_compat.parse` làm mất → `assistant` reconstruct tin nhắn assistant không kèm signature → API từ chối ("Function call is missing a thought_signature"). Sửa: `ToolCall`/`ChatReply` giữ `extra_content` + `assistant` ghép lại khi gửi — **4 test** (parse message/tool_call/ko-co-extra, fake-router capture messages) + **chat thật Gemini gọi tool exit 0** (get_date+get_time, open_url)
- [x] Ghi key vào `%APPDATA%\Xiaozhi\config.json`: `providers.gemini.api_key` (53 ký tự, ghi bằng chính `AppConfig.save()`); xác nhận `online_provider=gemini`, `mode=auto`, `model=gemini-3.5-flash-lite` — `git status` chỉ có file dự kiến, **key không nằm trong repo**
- [x] Test tự động: mặc định `online_provider == "gemini"` (`test_load_defaults_when_no_file` + `test_router_client_gemini_tao_duoc_client`); `api_key_for` đọc đúng từ file config tạm/env (`test_api_key_env_override`) — key giả trong test, không hardcode key thật
- [x] Chạy `python -m pytest` toàn bộ xanh — **146 passed, 1 skipped (2026-12-19)**
- [x] Chat thật qua Gemini (không env var, đọc config người dùng): `--check` OK; `"xin chào"` → `(gemini) Tôi là Xiaozhi...` exit 0; **vòng tool thật**: get_date+get_time + open_url → trả lời đúng, exit 0
- [x] Build lại Windows sau khi sửa: `Xiaozhi.exe` mới (14.756.807 byte) — `--version`/`--check --provider gemini` exit 0, chat có tool `open_url` → `(gemini) Mình đã mở xong...` exit 0; `XiaozhiSetup.exe` mới (72.960.669 byte, ISCC tại `%LOCALAPPDATA%\Programs\Inno Setup 6`)
- [x] Push `c5ab864` → Actions build APK bản vá Gemini — **run #8 `success`** (Build APK + Upload APK xanh, job xong 06:56:03Z); tải artifact → ghi đè `dist/xiaozhi-0.1.0-arm64-v8a-debug.apk` **29.957.581 byte** (sha256 `70b25cf24f589362`), kiểm tra zip/APK hợp lệ (manifest, dex, 13 file `lib/arm64-v8a/`) — **2026-12-19**
- [x] Android: hướng dẫn user dán key ở màn hình Cài đặt (config trên máy nằm trong app private dir, không ghi từ PC được) — **xong**: ghi vào README mục "Lấy API key Gemini" (khung Android: dán trên chính điện thoại → Lưu → Kiểm tra kết nối) — 2026-12-21

## GĐ 12 — Mic + STT trên Android (19/12/2026)
> User báo: app Android chạy được rồi nhưng **chưa dùng mic được**. Đã rà code → 3 nguyên nhân có thể: (1) chưa xin quyền mic runtime (`RECORD_AUDIO` chỉ có trong manifest, Android 6+ phải xin lúc chạy); (2) `stt.api_key` mặc định rỗng → STT Groq 401 (user chỉ có key Gemini); (3) bug format: Android ghi **AAC/MPEG_4** nhưng đặt tên `.wav` rồi gửi mime `audio/wav` → server từ chối.
> Đã test thật (19/12): endpoint OpenAI-compat `/audio/transcriptions` của Gemini → **404 (không tồn tại)**; nhưng **Gemini native `generateContent` + inline audio → 200, trả text trong 1.6s** (audio mẫu SAPI) → chọn con đường native.
- [x] `voice/stt.py`: nhánh STT **Gemini native** (`POST .../models/{model}:generateContent`, header `x-goog-api-key`, `inline_data` base64 + prompt tiếng Việt) — chọn theo `stt.provider == "gemini"`; mime tính theo đuôi file (`.wav→audio/wav`, `.m4a→audio/mp4`, `.mp3→audio/mpeg`); map lỗi 429/401/404 đúng kiểu exception cũ — **8 test** (`test_stt_gemini_*`, `test_mime_of_*`) — endpoint OpenAI-compat cũ của Gemini đã test thật 404 nên bỏ, giữ nhánh `openai` cho Groq
- [x] `config.py`: `stt` mặc định mới — `provider: "gemini"`, `model: ""` (rỗng = mặc định provider; **guard**: config cũ còn `whisper-1` → tự bỏ, không gọi nhầm model 404) + `AppConfig.effective_stt()`: key rỗng → fallback `api_key_for("gemini")` — **4 test** (fallback đúng, không ghi đè key riêng, openai không fallback)
- [x] `recorder.py`: Android ghi ra **`.m4a`** (đúng nội dung AAC); PC giữ `.wav`; `record_to_temp` bỏ `tempfile` (Android không có `/tmp`) — test `test_record_android_dung_duoi_m4a`
- [x] Quyền mic runtime: module `voice/permission.py` (`has_permission`/`request_permission` dùng `android.permissions` của p4a — **đã đọc source p4a**: cb nhận `(permissions, grant_results: list[bool])`, có case list rỗng khi bị ngắt → check lại) + `kivy_app.mic_pressed` xin quyền **trên main thread trước khi ghi** (đã cấp → chạy ngay; chưa → xin rồi chạy tiếp qua `Clock.schedule_once`; từ chối → bubble lỗi hướng dẫn bật quyền) — **6 test** giả lập `android.permissions` trong sys.modules
- [x] Nối pipeline: `mic_pressed` + `assistant.ask_from_audio` dùng `effective_stt()`; lỗi hiện bubble lỗi tiếng Việt — **3 test UI** (có quyền → chạy ngay, xin rồi chạy tiếp, từ chối → bubble)
- [x] `python -m pytest` toàn bộ xanh — **166 passed, 1 skipped (2026-12-19)**
- [x] Thử thật trên PC end-to-end: **mic thật ghi 4s (128KB WAV) → STT Gemini native** với key từ config → tiếng Anh nhận đúng *"Hello Zaza. Today is Saturday, the 19th of"* (độ chính xác acoustic tốt; tiếng Việt bị bẻ do giọng SAPI đọc phoneme Anh — không phải lỗi app)
- [x] Build APK mới (Actions) → user cài, test mic trên điện thoại — **chờ user xác nhận** (ghi lỗi/hiện tượng nếu còn) — **xong**: user xác nhận mic ghi + STT chạy trên APK run14 (screenshot 20/12, ghi ở GĐ 14)

## GĐ 13 — Mô hình local nhúng (llama.cpp) cho Android (19/12/2026)
> User báo: **mô hình local chưa chạy được**. Hiện tại: Android không có Ollama (localhost:11434 không có gì) và llama.cpp chưa từng được nhúng (README đã ghi "để sau") → chế độ Offline trên Android tất yếu lỗi. AGENTS.md chốt: llama.cpp nhúng + GGUF 1–4B tải trong app.
- [x] **Điều tra 1 (20/12):** llama.cpp release `b13494` có sẵn bản **`llama-b13494-bin-win-cpu-x64.zip`** (27MB, `llama.dll` + `ggml-*.dll`) — KHÔNG cần build; GGUF dev = `bartowski/Qwen_Qwen3-0.6B-GGUF` Q4_K_M (484MB) tải về `%TEMP%\llamacpp_dev\` — `llama.h` b13494 làm căn cứ ctypes (API mới: `llama_batch_ext_*`, `llama_process`, `llama_init_from_model`, `llama_chat_apply_template`, vocab qua `llama_model_get_vocab`)
- [x] **Điều tra 2 (20/12):** KHÔNG cần build NDK — p4a có sẵn: recipe có `built_libraries` → `install_libraries()` copy vào `ctx.get_libs_dir(arch)` → SDL bootstrap `distribute_libs()` → dist `libs/<arm64-v8a>/` → gradle jniLibs → APK; buildozer nhận recipe local qua key spec **`p4a.local_recipes`** + `requirements` (đã đọc source cả 2 repo); bản Android upstream `llama-b13494-bin-android-arm64.tar.gz` (89MB) đã có `.so` (libllama.so, libggml-base, libggml-cpu-*)
- [x] `llm/llamacpp.py`: client `BaseLLMClient` qua ctypes — nạp lib + **`ggml_backend_load_all[_from_path]` (b13494 không tự nạp backend — bắt buộc, đã test)**, struct `llama_model_params`/`llama_context_params` theo header, tokenize/decode/sample, KV cache tái sử dụng (prompt delta theo mẫu simple-chat; tràn → reset context + gửi full), `ping()` = file lib + GGUF tồn tại, `/no_think` (lệnh Qwen3 — tắt reasoning, test thật: turn 2 vẫn sạch), cắt `<think>`, chặn log INFO qua `llama_log_set` — **test thật Windows: ping OK, chat 2 lượt tiếng Việt, tool-call JSON qua PromptToolsClient → 13 test (2 integration thật)**
- [x] `config.py` + `presets.py`: provider `llamacpp` (tham số: `lib_dir`, `model`, `n_ctx`, `n_threads`, `temperature`, `max_tokens`, `no_think`; `supports_tools: False` → `build_client` bọc `PromptToolsClient`) — Android mặc định `local_provider="llamacpp"` + migration config cũ `ollama→llamacpp`; router `_skippable` bỏ qua khi thiếu file GGUF; `list_models` trả tên file — **test: 179 passed, 1 skipped (20/12)** (fallback mạng lỗi → local đã có sẵn ở test_router)
- [x] Tải model trong app (20/12): nút ở Cài đặt (URL GGUF → data dir, có tiến độ, kiểm tra dung lượng trống, báo lỗi rõ) — **xong**: nút Tải/Hủy + tiến độ + kiểm tra dung lượng + GGUF magic; 3 preset Qwen3 (0.6/1.7/4B, URL đã check 200); tải dở tiếp tục được (Range); xong tự chuyển `local_provider=llamacpp` — 11 test HTTP server giả + 4 test UI (toàn suite **194 passed, 1 skipped**)
- [x] CI: build llama.cpp arm64 trong workflow + đưa vào APK (20/12): recipe local `packaging/android/recipes/llamacpp/` + `p4a.local_recipes` — run #10 FAIL (`no attribute 'recipe'`) → thêm `recipe = LlamaCppRecipe()`; **run #11 SUCCESS** (run id 50609270562): APK 36.2MB đã verify chứa đủ **11 `.so` llama.cpp** (`lib/arm64-v8a/libllama.so` 4.8MB + libggml + 7 backend CPU) — test YAML/spec (không build thật local được)
- [x] Fix SSL v2 (20/12): urlopen dung SSLContext TUONG MINH — tls.https_context() = ssl.create_default_context(cafile=certifi.where()) truyen truc tiep vao 2 cho urlopen (HEAD + GET) trong model_fetch, khong con phu thuoc env SSL_CERT_FILE (env van giu cho lib khac); chung cu: run12 van loi SSL trong khi ping 'Kiem tra ket noi' OK = requests chay duoc con urllib loi — test: https_context co chung chi + fake urlopen nhan context= (toan suite **203 passed**)
- [x] User cua Downloads\xiaozhi-0.1.0-run13.apk (build 7c6f988, SSL v2 + fix mic) -> test lai: (1) bam Tai model Qwen3-0.6B thay % tien do thay loi SSL, (2) mic noi duoc, (3) chat van chay - **cho user xac nhan** — **xong**: user xac nhan ca 3 (tai model OK run13; mic + chat screenshot 20/12 run14)
- [x] Cập nhật README/AGENTS/PLAN cho khớp (20/12): README không còn "để sau" — offline Android = llama.cpp nhúng + tải model trong app; AGENTS.md đã khớp sẵn (mục Offline/Giới hạn)

## GĐ 14 — Sửa lỗi SSL + mic/chat trên Android (20/12/2026)
> User cài APK run #11 và báo 3 lỗi: (1) mic xin quyền OK nhưng không ghi được,
> (2) bấm Tải model báo lỗi, (3) nhập key xong chat vẫn lỗi. Screenshot chứa
> `[SSL: CERTIFICATE_VERIFY_FAILED]`. Chẩn đoán: APK **đã có** certifi 2026.11.20
> trong `libpybundle.so` (p4a tự cài khi build requests) nhưng **`model_fetch`
> dùng `urllib` không đọc certifi** → `ssl.create_default_context()` không có CA
> trên Android → lỗi SSL. (requests/STT/chat tự dùng certifi nên khác nguyên nhân.)
- [x] Fix SSL: set SSL_CERT_FILE + REQUESTS_CA_BUNDLE = certifi.where() o entry xiaozhi.main (guard isfile + fallback CA he thong Android) - **xong**: tls.py + 6 test (toan suite **200 passed**); kiem chung APK co certifi 2026.11.20 trong libpybundle.so + p4a unpackPyBundle bung ra dia
- [x] Chẩn đoán lỗi chat (20/12): user gửi screenshot **chat đã chạy được** ("xin chao" -> tra loi binh thuong tren APK run #11) - loi "ket noi" luc dau la thoang (khi dang test tat mang); chat dung requests + certifi nen khong d loi SSL cua urllib
- [x] Chẩn đoán + fix mic (20/12): screenshot loi "type object android.media.MediaRecorder has no attribute AudioSource" -> pyjnius khong expose lop lung; thay bang hang so nguyen (MIC=1, MPEG_4=2, AAC=3) trong recorder.py - test fake jnius khong co nested class (toan suite **201 passed**)
- [x] `python -m pytest` toàn bộ xanh + commit + push + build APK (20/12): 2 fix GUI SSL (28d5966) + mic (865da52) - run id 50633703528 (head 865da52) SUCCESS, APK 36.3MB da verify chua 2 fix trong private.tar - **201 passed, 1 skipped**
- [x] User cài run #12 → test lại 3 lỗi: tải model, chat, mic — **chờ user xác nhận** — **xong**: user xác nhận tải model OK (run13), mic + chat chạy (screenshot 20/12 run14)

## GĐ 7 — Hoàn thiện
- [x] `README.md`: hướng dẫn cài, lấy API key Gemini, chạy dev, build exe/APK, cấu hình offline, giới hạn đã biết
- [x] Chạy toàn bộ `python -m pytest` lần cuối + thử `python -m xiaozhi --cli --provider mock "mở google.com"` có gọi tool — **115 passed, 1 skipped; CLI gọi `open_url` thật, exit 0 (2026-12-18)**
- [x] Rà lại AGENTS.md cho khớp thực tế (bỏ "chưa có mã nguồn", cập nhật TTS Android, entry point, yêu cầu copy buildozer.spec)

---

## GĐ 15 — Chọn giọng nói của AI (20/12/2026)
> User test thành công tải model (SSL v2 OK) và yêu cầu mới: **chọn được giọng nói của AI**.
> Hiện tại: PC = ô free-text → edge-tts (2 giọng vi); **Android bỏ qua tên giọng hoàn toàn**
> (chỉ đặt Locale "vi" — không thể chọn nữ/nam hay giọng khác của TTS hệ thống).
- [x] `tts.list_voices()` đa nền tảng: PC = `edge_tts.list_voices()` lọc locale `vi` (lỗi/offline → `VOICE_FALLBACK` 2 tên mặc định); Android = `TextToSpeech.getVoices()` lọc locale vi (lỗi → fallback) — test: fake edge_tts (vi+en → chỉ vi), lỗi → fallback; Android fake TTS — **xong**: PC+Android, test fake edge_tts/fake TTS
- [x] Android nói theo giọng đã chọn: `_speak_android_text(text, block, voice)` → tra Voice theo tên qua `getVoices()` → `setVoice()` (không khớp → giữ Locale vi); `speak()` truyền `voice` xuống nhánh Android — test: khớp tên → setVoice đúng; không khớp → vẫn nói; speak truyền voice — **xong**: setVoice theo ten, truyen voice tu speak() (toan suite **209 passed**)
- [x] UI Cài đặt: đổi ô "Giọng nói (TTS)" TextInput → **Spinner** (id giữ `tts_voice_input` → load/save code không đổi) + `_start_voice_populate()` nạp list giọng bằng thread khi mở Cài đặt (giữ text đang lưu; lỗi → không crash) — test UI: `_apply_voice_values` set values; populate lỗi không ném; Spinner tồn tại — **xong**: Spinner id tts_voice_input + _start_voice_populate (thread)
- [x] Cập nhật README (hàng "Giọng nói") + AGENTS.md (mục Giọng nói) cho khớp tính năng mới — **xong**: README + AGENTS.md
- [x] `python -m pytest` toàn bộ xanh → commit + push → build APK (Actions) — **xong** (toan suite **215 passed**, push GD 15/16)
- [ ] User test: Android đổi giọng TTS hệ thống được, PC spinner có giọng vi — **chờ user**


## GĐ 16 — Sửa gõ tiếng Việt trên Android (20/12/2026)
> User: "trên điện thoại chưa nhập tiếng việt được" — Gboard telex/VNI, hiện tượng **gõ phím dấu ra
> thêm chữ** (gõ a+f ra "af", không ra "á"); app khác gõ được → lỗi do app.
> Chẩn đoán: Kivy 2.1+ đổi default `input_type` = 'null' → Android chạy IME chế độ "generate key
> events" (không compose/preedit → từng phím thành chữ thô). p4a pin SDL 2.30.11 (đủ xử lý
> SDL_TEXTEDITING) + Kivy render preedit qua `window_on_textedit` → fix = bật `input_type: 'text'`.
- [x] Set `input_type: 'text'` cho TextInput tiếng Việt (ô chat + ô nhắc việc; ô phút `input_filter:int` giữ nguyên) — test: 2 ô = 'text' — **xong**: chat + ô nhắc việc = 'text', 6 test moi
- [x] Chạy `python -m pytest` toàn bộ xanh → commit + push (Actions build APK mới) — **xong** (**215 passed**) — build APK cho user test
- [x] User test: gõ telex a+f thấy "á" (compose) hoặc tối thiểu từ hoàn thành có dấu — **chờ user** — **xong**: user go duoc cau tieng Viet co dau tren APK run14 (screenshot 23:23)


## GĐ 17 — Sửa 3 lỗi từ screenshot run14 (20/12/2026)
> Screenshot 23:23: (1) "Không nạp được backend CPU: undefined symbol: ggml_backend_load_all",
> (2) "llama.cpp không nạp được model" (2 lần), (3) TTS không đọc trả lời + chế độ "Đọc trả lời"
> tự tắt sau khi Lưu.
- [x] Chẩn đoán backend (20/12): kiểm thật — ggml.dll Windows CÓ symbol, ggml-base.dll KHÔNG; parse
  ELF dynsym .so trong APK run14: `libggml.so` CÓ `ggml_backend_load_all`+`_from_path`,
  `libggml-base.so` KHÔNG → code Android hardcode libggml-base sai; lỗi (2) do `_lib` cache ngay cả khi
  nạp backend lỗi → lần sau bỏ qua bước nạp backend → model load thất bại
- [x] `_load_backends` Android: bỏ hardcode libggml-base — vòng thử `libggml.so` → `libggml-base.so` — **xong**: 3 test fake CDLL (dung lib/thu lai/bao loi)
  lấy symbol `ggml_backend_load_all` (đúng nơi symbol sống) — test: fake CDLL symbol ở libggml.so →
  gọi đúng; libggml.so OSError → fallback base; cả 2 thiếu → LLMError rõ
- [x] `load_library` chỉ gán `_lib` SAU khi nạp backend thành công (thất bại → lần sau thử lại hết, — **xong**: bien local `lib`, cache sau backend OK (integration Windows xanh)
  hết trạng thái "đã cache nhưng thiếu backend")
- [x] Fix TTS tự tắt: KV Spinner là 'Bật'/'Tắt' nhưng load ghi "Bat"/"Tat" && save so sánh `== "Bat"` — **xong**: load/save 'Bật'/'Tắt' + test toggle (toan suite **219 passed**)
  → user bấm "Bật" + Lưu → lưu thành False — đổi load sang 'Bật'/'Tắt', save `in ("Bật", "Bat")` —
  test: set 'Bật' → save → enabled True → load lại vẫn 'Bật'
- [x] `python -m pytest` toàn bộ xanh → commit + push → build APK — **xong** (push `738a3da` → run #15 xanh; fix GĐ 17 push `bea7774` → **run #16 `success`**)
- [x] Tải APK run #16 (head `bea7774`) về `dist/xiaozhi-0.1.0-arm64-v8a-debug.apk` + kiểm tra thật (21/12): 36.349.327 byte, sha256 `F7E42F9BEFCF113A`, `zipfile.testzip()` OK, manifest/dex/24 lib (đủ 11 `.so` llama.cpp); **verify 3 fix nằm trong `assets/private.tar`** (grep bytes pyc): `libggml.so`+`ggml_backend_load_all` → `llamacpp.pyc` (backend), `'Bật'` → `kivy_app.pyc` (TTS toggle), `input_type` → `kivy_app.pyc` (gõ tiếng Việt)
- [ ] User test run16: model local nạp + chat local được, TTS đọc, bật/tắt giữ nguyên, gõ tiếng Việt — **chờ user**


## Ghi chú bị chặn / rủi ro
- **GĐ 3 STT offline & Piper/faster-whisper trên PC:** chưa cài (trọng lượng lớn) — import có guard, cài thêm khi cần.
- **GĐ 6 APK:** máy không có Java/WSL/Docker → build bắt buộc qua GitHub Actions; chờ tài khoản GitHub của người dùng.
- **Nhắc việc khi Android tắt app:** cần AlarmManager native — ngoài phạm vi bản đầu (ghi ở AGENTS.md).
