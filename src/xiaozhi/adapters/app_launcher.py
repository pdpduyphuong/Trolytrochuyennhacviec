"""Bộ khởi chạy ứng dụng theo nền tảng.

- Windows: tìm file thực thi (shutil.which / đường dẫn thường gặp) rồi `os.startfile`.
- Android: jnius Intent (chỉ chạy khi nhúng trong app Kivy) — cần `<queries>`
  trong manifest cho Android 11+ (xem packaging/android/buildozer.spec).
- Linux: xdg-open.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

log = logging.getLogger(__name__)


def is_android() -> bool:
    return sys.platform == "android"


# -- Windows -----------------------------------------------------------------
_ALIASES = {
    "notepad": ["notepad.exe"],
    "calc": ["calc.exe"],
    "calculator": ["calc.exe"],
    "cmd": ["cmd.exe"],
    "powershell": ["powershell.exe"],
    "explorer": ["explorer.exe"],
    "edge": ["msedge.exe"],
    "msedge": ["msedge.exe"],
    "chrome": ["chrome.exe", "google-chrome.exe"],
    "google chrome": ["chrome.exe"],
    "firefox": ["firefox.exe"],
    "word": ["winword.exe"],
    "excel": ["excel.exe"],
    "powerpoint": ["powerpnt.exe"],
    "vscode": ["Code.exe"],
    "code": ["Code.exe"],
}

_COMMON_PATHS: dict[str, list[str]] = {
    "chrome": [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
               r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"],
    "google chrome": [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                      r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"],
    "edge": [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
             r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"],
    "msedge": [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
               r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"],
    "vscode": [r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"],
    "code": [r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"],
}


def resolve_windows(name: str) -> str | None:
    """Trả đường dẫn thực thi của app, None nếu không tìm thấy."""
    key = name.strip().lower().removesuffix(".exe")
    # 1) đường dẫn đầy đủ người dùng gõ
    candidate = Path(os.path.expandvars(name)).expanduser()
    if candidate.suffix and candidate.exists():
        return str(candidate)
    # 2) alias thường gặp
    for exe in _ALIASES.get(key, [key + ".exe"]):
        found = shutil.which(exe)
        if found:
            return found
    # 3) đường dẫn cài đặt phổ biến — CHỈ cho app đã biết (không gán bừa app lạ)
    for pattern in _COMMON_PATHS.get(key, []):
        path = Path(os.path.expandvars(pattern))
        if path.exists():
            return str(path)
    # 4) đã nằm trong PATH với tên khác (vd: python)
    found = shutil.which(name)
    return found


def launch(name: str, dry_run: bool = False) -> str:
    """Khởi chạy app theo tên (tên file, alias, hoặc nhãn trên Android)."""
    name = str(name).strip()
    if not name:
        raise ValueError("Tên ứng dụng rỗng")

    if is_android():
        return _launch_android(name, dry_run)

    if os.name == "nt":
        resolved = resolve_windows(name)
        if not resolved:
            raise FileNotFoundError(
                f"Không tìm thấy ứng dụng '{name}'. Thử tên file (vd: notepad, chrome)."
            )
        if dry_run:
            return f"[dry_run] sẽ chạy {resolved}"
        os.startfile(resolved)  # type: ignore[attr-defined]
        log.info("Đã khởi chạy %s", resolved)
        return f"Đã khởi chạy {name} ({resolved})"

    # Linux / macOS
    resolved = shutil.which(name) or shutil.which("xdg-open")
    if not resolved:
        raise FileNotFoundError(f"Không tìm thấy '{name}'")
    if dry_run:
        return f"[dry_run] sẽ chạy {resolved}"
    import subprocess

    subprocess.Popen([resolved], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Đã khởi chạy {name}"


# -- Android ------------------------------------------------------------------
_ANDROID_PACKAGES = {
    "youtube": "com.google.android.youtube",
    "chrome": "com.android.chrome",
    "gmail": "com.google.android.gm",
    "maps": "com.google.android.apps.maps",
    "settings": "com.android.settings",
    "cài đặt": "com.android.settings",
    "camera": "com.android.camera2",
    "máy ảnh": "com.android.camera2",
}


def _launch_android(name: str, dry_run: bool = False) -> str:
    try:
        from jnius import autoclass  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("Chỉ khởi chạy app được trên Android (thiếu jnius)") from exc

    Intent = autoclass("android.content.Intent")
    PythonActivity = autoclass("org.kivy.android.PythonActivity")

    key = name.strip().lower()
    # 1) mở URL nếu người dùng đưa link
    if key.startswith(("http://", "https://", "www.")):
        Uri = autoclass("android.net.Uri")
        intent = Intent(Intent.ACTION_VIEW, Uri.parse(name))
        PythonActivity.currentActivity.startActivity(intent)
        return f"Đã mở {name}"

    # 2) package quen thuộc
    package = _ANDROID_PACKAGES.get(key)
    # 3) tìm theo nhãn app trong launcher (cần <queries> ở manifest)
    if not package:
        pm = PythonActivity.currentActivity.getPackageManager()
        intent = Intent(Intent.ACTION_MAIN)
        intent.addCategory(Intent.CATEGORY_LAUNCHER)
        for info in pm.queryIntentActivities(intent, 0):
            label = str(pm.getApplicationLabel(info.activityInfo.applicationInfo)).lower()
            pkg = str(info.activityInfo.packageName).lower()
            if key in label or key in pkg:
                package = str(info.activityInfo.packageName)
                break
    if not package:
        raise FileNotFoundError(f"Không tìm thấy ứng dụng '{name}' trên máy")

    if dry_run:
        return f"[dry_run] sẽ mở package {package}"
    launch_intent = pm.getLaunchIntentForPackage(package)
    if launch_intent is None:
        raise FileNotFoundError(f"'{package}' không có Activity khởi chạy")
    PythonActivity.currentActivity.startActivity(launch_intent)
    return f"Đã khởi chạy {name} ({package})"
