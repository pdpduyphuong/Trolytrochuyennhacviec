"""Test logging: file log được tạo, cấu hình lặp lại không nhân đôi handler."""

from __future__ import annotations

import logging

from xiaozhi.logging_setup import setup_logging


def test_setup_logging_creates_file_and_is_idempotent(tmp_path):
    path1 = setup_logging(data_dir=tmp_path)
    handlers_first = len(logging.getLogger("xiaozhi").handlers)
    path2 = setup_logging(data_dir=tmp_path)
    handlers_second = len(logging.getLogger("xiaozhi").handlers)

    assert path1 == path2 == tmp_path / "xiaozhi.log"
    logging.getLogger("xiaozhi.info").warning("kiểm thử ghi log")
    assert path1.exists()
    assert "kiểm thử ghi log" in path1.read_text(encoding="utf-8")
    assert handlers_first == handlers_second  # không thêm handler lần 2
