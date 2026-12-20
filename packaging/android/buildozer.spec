# Buildozer spec — Xiaozhi APK (Android)
#
# CHÚ Ý: buildozer chỉ đọc `buildozer.spec` trong thư mục hiện tại (cwd),
# nên khi build phải copy file này về thư mục gốc dự án:
#     copy packaging\android\buildozer.spec .      (Windows)
#     cp packaging/android/buildozer.spec .        (Linux/macOS)
#     buildozer -v android debug
# (CI trong .github/workflows/android.yml đã làm bước copy này.)
#
# Các khoá đã đối chiếu với default.spec của buildozer 1.6.0 (không đoán mò).
# requirements: chỉ đưa package có recipe trong python-for-android
# (đã kiểm tra danh sách recipe: kivy, numpy, openssl, sqlite3, pyjnius có;
#  requests/plyer/apscheduler là pure-python → buildozer cài bằng pip tự động).

[app]

title = Xiaozhi
package.name = xiaozhi
package.domain = org.xiaozhi

# Nguồn: src/ chứa main.py (entry point của p4a) + package xiaozhi/
source.dir = src
source.include_exts = py

version = 0.1.0

# python3 + kivy (p4a tự kéo sdl2 qua recipe của kivy);
# numpy: ghi âm/tính toán; openssl+sqlite3: https + history.db;
# pyjnius: gọi API Android (TTS, mở app, thông báo);
# requests: gọi API LLM/STT; plyer: thông báo nhắc việc; apscheduler: hẹn giờ nhắc
requirements = python3,kivy,numpy,openssl,sqlite3,pyjnius,requests,plyer,apscheduler,llamacpp
# recipe local trong repo (llamacpp: .so llama.cpp nhúng — xem packaging/android/recipes/)
p4a.local_recipes = packaging/android/recipes

orientation = portrait
fullscreen = 0

# arm64-v8a cho điện thoại/tablet hiện đại (đẩy nhanh CI).
# Muốn thêm máy cũ 32-bit: android.archs = arm64-v8a, armeabi-v7a
android.archs = arm64-v8a

# INTERNET buildozer tự thêm; mic cho push-to-talk; notify cho nhắc việc (Android 13+)
android.permissions = android.permission.INTERNET, android.permission.RECORD_AUDIO, android.permission.POST_NOTIFICATIONS, android.permission.VIBRATE

android.allow_backup = True

# <queries> để mở app/web trên Android 11+ (xem extra_manifest.xml)
android.extra_manifest_xml = packaging/android/extra_manifest.xml

# API/NDK: để trống = dùng mặc định của buildozer (api 33, ndk 23b) — đã test cùng bản buildozer

# Tự chấp nhận license SDK: CI không có stdin để gõ "y" nên sdkmanager sẽ
# bỏ qua build-tools;37.0.0 → "Aidl not found" → build chết (PLAN GĐ 9)
android.accept_sdk_license = True
