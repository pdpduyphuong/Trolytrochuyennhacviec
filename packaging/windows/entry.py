"""Điểm vào PyInstaller: thêm src/ vào sys.path rồi chạy main.

PyInstaller không biết package được cài bằng pythonpath=src nên cần file này.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from xiaozhi.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
