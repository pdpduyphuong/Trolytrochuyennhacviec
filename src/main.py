"""Entry point cho build Android (python-for-android yêu cầu `main.py` trong source.dir).

Khác với `packaging/windows/entry.py` (PyInstaller): file này nằm trong `src/`
để buildozer với `source.dir = src` sao chép luôn package `xiaozhi`.

Lưu ý thứ tự:
1. Đặt `KIVY_NO_ARGS` TRƯỚC khi import bất kỳ module nào của kivy
   (kivy đọc biến này lúc import — nếu để sau, argv của Android bị kivy đọc nhầm).
2. Cắt `sys.argv` về đúng 1 phần tử: p4a có thể truyền thêm đối số lạ từ Intent.
"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("KIVY_NO_ARGS", "1")


def main_android() -> int:
    """Cắt argv rồi chạy app (GUI trên Android — không có --cli)."""
    sys.argv = sys.argv[:1]
    from xiaozhi.main import main

    return main()


if __name__ == "__main__":
    raise SystemExit(main_android())
