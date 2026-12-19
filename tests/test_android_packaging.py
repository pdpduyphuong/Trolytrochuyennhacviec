"""Test các bước GĐ 6 (chuẩn bị build Android): dữ liệu Android, TTS hệ thống,
entry point, buildozer.spec, extra_manifest, workflow CI.

Chưa build được APK thật (cần GitHub Actions) — ở đây kiểm tất cả thứ kiểm
được trên máy: cú pháp, cấu hình và nhánh code Android (giả lập jnius).
"""

from __future__ import annotations

import importlib.util
import os
import sys
import threading
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from xiaozhi import config as cfg_mod
from xiaozhi.voice import tts

ROOT = Path(__file__).resolve().parents[1]
SRC_MAIN = ROOT / "src" / "main.py"
SPEC_FILE = ROOT / "packaging" / "android" / "buildozer.spec"
EXTRA_MANIFEST = ROOT / "packaging" / "android" / "extra_manifest.xml"
WORKFLOW = ROOT / ".github" / "workflows" / "android.yml"


# ---------------------------------------------------------------- config: Android
def test_data_dir_android_uses_private_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("XIAOZHI_DATA_DIR", raising=False)
    monkeypatch.setenv("ANDROID_PRIVATE", str(tmp_path / "files"))
    monkeypatch.setattr(sys, "platform", "android")
    assert cfg_mod.default_data_dir() == tmp_path / "files" / "xiaozhi"


def test_data_dir_android_fallback_cwd(monkeypatch, tmp_path):
    monkeypatch.delenv("XIAOZHI_DATA_DIR", raising=False)
    monkeypatch.delenv("ANDROID_PRIVATE", raising=False)
    monkeypatch.delenv("ANDROID_ARGUMENT", raising=False)
    monkeypatch.setattr(sys, "platform", "android")
    monkeypatch.chdir(tmp_path)
    assert cfg_mod.default_data_dir() == tmp_path / "xiaozhi"


def test_data_dir_env_wins_on_android(monkeypatch, tmp_path):
    monkeypatch.setenv("XIAOZHI_DATA_DIR", str(tmp_path / "custom"))
    monkeypatch.setattr(sys, "platform", "android")
    assert cfg_mod.default_data_dir() == tmp_path / "custom"


# ---------------------------------------------------------------- TTS: hệ thống Android
class _FakeTTS:
    def __init__(self, context, listener):
        self.context = context
        self.spoken: list[str] = []
        listener.onInit(0)  # mô phỏng engine sẵn sàng ngay

    def setLanguage(self, locale) -> None:  # noqa: N802 - tên API Java
        self.locale = locale

    def speak(self, text, mode, params, rate) -> int:
        self.spoken.append(text)
        return 0

    def isSpeaking(self) -> bool:
        return False


def _fake_jnius() -> types.ModuleType:
    mod = types.ModuleType("jnius")

    class PythonJavaClass:  # chỉ cần tồn tại — test không qua JVM
        pass

    def java_method(*_args, **_kwargs):
        def deco(fn):
            return fn

        return deco

    class _Locale:
        def __init__(self, *args):
            self.args = args

    class _ActivityHolder:
        mActivity = object()

    classes = {
        "org.kivy.android.PythonActivity": _ActivityHolder,
        "android.speech.tts.TextToSpeech": _FakeTTS,
        "java.util.Locale": _Locale,
    }

    def autoclass(name: str):
        return classes[name]

    mod.PythonJavaClass = PythonJavaClass
    mod.java_method = java_method
    mod.autoclass = autoclass
    return mod


@pytest.fixture
def android_env(monkeypatch):
    """Giả lập Android + reset singleton TTS giữa các test."""
    monkeypatch.setattr(sys, "platform", "android")
    monkeypatch.setattr(tts, "_ANDROID_TTS", None, raising=False)
    monkeypatch.setattr(tts, "_ANDROID_LISTENER", None, raising=False)
    monkeypatch.setattr(tts, "_ANDROID_READY", threading.Event(), raising=False)
    yield monkeypatch


def test_speak_android_uses_system_tts(android_env):
    fake = _fake_jnius()
    android_env.setitem(sys.modules, "jnius", fake)

    result = tts.speak("xin chào từ hệ thống", block=False)

    assert result is None  # không sinh file MP3 — không cần edge-tts
    assert tts._ANDROID_TTS is not None
    assert tts._ANDROID_TTS.spoken == ["xin chào từ hệ thống"]


def test_speak_android_without_jnius_raises(android_env):
    android_env.setitem(sys.modules, "jnius", None)  # import jnius → ImportError

    with pytest.raises(tts.TTSError, match="TTS hệ thống"):
        tts.speak("xin chào", block=False)

    assert tts._ANDROID_TTS is None


def test_speak_desktop_unchanged(android_env):
    # Trên PC (không phải android) thì vẫn đi đường edge-tts + pygame
    android_env.setattr(sys, "platform", "win32")
    calls = []

    def fake_synth(text, voice=None, out_path=None):
        calls.append(("synth", text))
        return Path("dummy.mp3")

    def fake_play(path, block=True):
        calls.append(("play", path))

    android_env.setattr(tts, "synthesize", fake_synth)
    android_env.setattr(tts, "play", fake_play)

    out = tts.speak("bản thử", block=False)

    assert out == Path("dummy.mp3")
    assert [c[0] for c in calls] == ["synth", "play"]


# ---------------------------------------------------------------- entry point Android
def _load_android_entry():
    spec = importlib.util.spec_from_file_location("xiaozhi_android_entry", SRC_MAIN)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_entry_sets_kivy_no_args(monkeypatch):
    monkeypatch.delenv("KIVY_NO_ARGS", raising=False)
    mod = _load_android_entry()
    assert os.environ.get("KIVY_NO_ARGS") == "1"
    assert callable(mod.main_android)


def test_entry_main_truncates_argv(monkeypatch):
    import xiaozhi.main as xz_main

    monkeypatch.setattr(xz_main, "main", lambda: 0)
    monkeypatch.setattr(sys, "argv", ["main.py", "--weird-android-arg", "x"])
    mod = _load_android_entry()

    assert mod.main_android() == 0
    assert sys.argv == ["main.py"]


# ---------------------------------------------------------------- buildozer.spec
def test_buildozer_spec_keys():
    import configparser

    parser = configparser.ConfigParser()
    read = parser.read(SPEC_FILE, encoding="utf-8")
    assert read, "không đọc được buildozer.spec"
    app = parser["app"]

    assert app["source.dir"] == "src"
    assert (ROOT / "src" / "main.py").exists(), "thiếu entry src/main.py"
    reqs = [r.strip() for r in app["requirements"].split(",")]
    # bắt buộc có: kivy, sqlite3 (history.db), requests (gọi API), pyjnius (Android)
    for needed in ("python3", "kivy", "sqlite3", "requests", "pyjnius", "plyer", "apscheduler"):
        assert needed in reqs, f"thiếu requirement {needed}"
    # thư viện desktop-only không được có trên Android
    for banned in ("sounddevice", "pygame", "edge-tts", "faster-whisper", "piper"):
        assert banned not in reqs, f"{banned} không chạy được trên Android"

    perms = app["android.permissions"]
    assert "RECORD_AUDIO" in perms  # mic push-to-talk
    assert "POST_NOTIFICATIONS" in perms  # nhắc việc Android 13+
    assert "INTERNET" in perms

    manifest_key = app["android.extra_manifest_xml"]
    assert (ROOT / manifest_key).exists(), "extra_manifest_xml không tồn tại"

    # GĐ 9: CI không gõ được "y" cho license SDK → sdkmanager sẽ bỏ qua
    # build-tools → "Aidl not found" → build chết
    assert app.getboolean("android.accept_sdk_license") is True


def test_extra_manifest_is_queries_only():
    tree = ET.parse(EXTRA_MANIFEST)
    root = tree.getroot()
    # buildozer nhúng nội dung file vào THẺ <manifest> có sẵn → root phải là
    # <queries>; nếu ai đó bọc thêm <manifest> ngoài cùng thì root sẽ là "manifest" → fail
    assert root.tag == "queries"
    assert any(child.tag == "intent" for child in root)


# ---------------------------------------------------------------- workflow CI
def test_workflow_yaml_valid():
    import yaml

    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert "jobs" in data
    steps = data["jobs"]["build-apk"]["steps"]
    assert steps, "workflow không có step nào"

    commands = " ".join(str(s.get("run", "")) for s in steps)
    assert "buildozer" in commands
    assert "packaging/android/buildozer.spec" in commands  # copy về gốc trước khi build

    uploads = [s for s in steps if "upload-artifact" in str(s.get("uses", ""))]
    assert uploads, "thiếu bước upload APK"
    assert uploads[0]["with"]["path"] == "bin/*.apk"

    # runner phải có JDK (gradle/AGP cần Java 17+)
    java_steps = [s for s in steps if "setup-java" in str(s.get("uses", ""))]
    assert java_steps, "thiếu setup-java"


def test_workflow_chay_patch_buildozer_sau_khi_cai_buildozer():
    """GĐ 9: vá buildozer TRƯỚC khi build, SAU khi pip install buildozer."""
    import yaml

    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = data["jobs"]["build-apk"]["steps"]
    names_runs = [
        (str(s.get("name", "")), str(s.get("run", ""))) for s in steps
    ]

    patch_idx = next(
        (i for i, (_, r) in enumerate(names_runs) if "patch_buildozer.py" in r),
        None,
    )
    assert patch_idx is not None, "workflow chưa chạy packaging/android/patch_buildozer.py"

    install_idx = next(
        (i for i, (_, r) in enumerate(names_runs) if "pip install buildozer" in r),
        None,
    )
    build_idx = next(
        (i for i, (_, r) in enumerate(names_runs) if "android debug" in r),
        None,
    )
    assert install_idx is not None, "thiếu bước cài buildozer"
    assert build_idx is not None, "thiếu bước build APK"
    assert install_idx < patch_idx < build_idx, (
        "patch phải chạy sau khi cài buildozer và trước khi build "
        f"(install={install_idx}, patch={patch_idx}, build={build_idx})"
    )


def test_patch_script_nam_trong_repo():
    """Script vá phải tồn tại trong repo để CI chạy được."""
    patch = ROOT / "packaging" / "android" / "patch_buildozer.py"
    assert patch.is_file()
    src = patch.read_text(encoding="utf-8")
    assert "is_prerelease" in src
    assert "build_tools_versions.append(parse(version))" in src


def test_workflow_cai_libltdl_cho_recipe_libffi():
    """GĐ 9: recipe libffi của p4a cần macro LT_SYS_SYMBOL_USCORE
    (p4a ghi rõ trong docstring: `libltdl-dev` định nghĩa macro đó)."""
    import yaml

    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = data["jobs"]["build-apk"]["steps"]
    apt_run = next(
        (str(s.get("run", "")) for s in steps if "apt-get install" in str(s.get("run", ""))),
        "",
    )
    assert apt_run, "workflow thiếu bước apt-get install"
    assert "libltdl-dev" in apt_run, "thiếu libltdl-dev → recipe libffi fail (LT_SYS_SYMBOL_USCORE)"
    # các phụ thuộc autoreconf mà recipe libffi yêu cầu
    for pkg in ("autoconf", "automake", "libtool"):
        assert pkg in apt_run, f"thiếu {pkg}"


def test_workflow_clone_p4a_va_patch_truoc_khi_build():
    """GĐ 9 run #4: p4a phải được clone + vá TRƯỚC khi buildozer chạy
    (buildozer tự clone p4a trong lúc build → không kịp vá)."""
    import yaml

    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    steps = data["jobs"]["build-apk"]["steps"]
    runs = [str(s.get("run", "")) for s in steps]

    p4a_idx = next((i for i, r in enumerate(runs) if "patch_p4a.py" in r), None)
    assert p4a_idx is not None, "workflow chưa chạy packaging/android/patch_p4a.py"
    # phải clone đúng nơi buildozer tìm p4a (URL/branch khớp để buildozer không xóa)
    p4a_run = runs[p4a_idx]
    assert "python-for-android" in p4a_run
    assert "-b master" in p4a_run
    # buildozer dùng .buildozer TRONG thư mục dự án (không phải ~/.buildozer)
    assert ".buildozer/android/platform/python-for-android" in p4a_run
    assert "$HOME/.buildozer" not in p4a_run, (
        "p4a phải nằm trong .buildozer của dự án, không phải ~/.buildozer"
    )

    build_idx = next((i for i, r in enumerate(runs) if "android debug" in r), None)
    assert build_idx is not None, "thiếu bước build APK"
    assert p4a_idx < build_idx, "patch p4a phải chạy trước khi build"
