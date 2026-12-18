# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec cho Xiaozhi (Windows, cửa sổ GUI, không có console).

Build:  python -m PyInstaller packaging/windows/xiaozhi.spec --noconfirm
Kết quả: dist/Xiaozhi/Xiaozhi.exe (onedir — nhanh khi mở, dễ đóng gói Inno Setup)
"""

from pathlib import Path

ROOT = Path(SPECPATH).parents[1]  # thư mục gốc dự án
ENTRY = str(ROOT / "packaging" / "windows" / "entry.py")

hidden_imports = [
    # Lõi
    "xiaozhi",
    "xiaozhi.main",
    "xiaozhi.app.kivy_app",
    # Giọng nói
    "edge_tts",
    "sounddevice",
    "pygame",
    # Nhắc việc + thông báo (plyer nạp plugin dạng động)
    "apscheduler.schedulers.background",
    "apscheduler.triggers.interval",
    "plyer",
    "plyer.platforms",
    "plyer.platforms.windows",
]

a = Analysis(
    [ENTRY],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc_data"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Xiaozhi",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # app GUI — không hiện cửa sổ console
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Xiaozhi",
)
