"""Logging tập trung: console + file xoay trong thư mục dữ liệu."""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from xiaozhi.config import default_data_dir

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(level: int = logging.INFO, data_dir: Path | None = None) -> Path:
    """Cấu hình logging idempotent. Trả về đường dẫn file log."""
    data_dir = data_dir or default_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = data_dir / "xiaozhi.log"

    root = logging.getLogger("xiaozhi")
    root.setLevel(logging.DEBUG)
    if any(getattr(h, "_xiaozhi", False) for h in root.handlers):
        return log_path  # đã cấu hình rồi

    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(logging.Formatter(_FORMAT))
    console._xiaozhi = True  # type: ignore[attr-defined]
    root.addHandler(console)

    file_handler = logging.handlers.RotatingFileHandler(
        log_path, maxBytes=512_000, backupCount=2, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(_FORMAT))
    file_handler._xiaozhi = True  # type: ignore[attr-defined]
    root.addHandler(file_handler)

    root.propagate = False
    return log_path
