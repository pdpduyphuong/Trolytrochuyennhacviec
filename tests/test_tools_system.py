"""Test công cụ mở web / mở app / giờ ngày (chạy thật, không mở cửa sổ)."""

from __future__ import annotations

import os
from datetime import datetime

import pytest

from xiaozhi.adapters import app_launcher
from xiaozhi.tools.apps import open_app
from xiaozhi.tools.registry import ToolError
from xiaozhi.tools.system import get_date, get_time
from xiaozhi.tools.web import normalize_url, open_url


# -- open_url ----------------------------------------------------------------
def test_normalize_url_adds_scheme():
    assert normalize_url("www.google.com") == "https://www.google.com"
    assert normalize_url("https://a.vn/x?a=1") == "https://a.vn/x?a=1"


@pytest.mark.parametrize("bad", ["", "ftp://x.vn", "javascript:alert(1)", "file:///c:/x"])
def test_normalize_url_rejects_bad(bad):
    with pytest.raises(ToolError):
        normalize_url(bad)


def test_open_url_dry_run():
    out = open_url({"url": "https://google.com"}, dry_run=True)
    assert "[dry_run]" in out and "google.com" in out


def test_open_url_real_run_returns_message():
    # webbrowser.open với URL http chuẩn sẽ không ném lỗi (mở tab nền, có thể
    # cửa sổ trình duyệt chưa hiện ngay) — kiểm tra thông báo trả về.
    out = open_url({"url": "https://example.com"})
    assert "Đã mở" in out


# -- open_app ----------------------------------------------------------------
@pytest.mark.skipif(os.name != "nt", reason="test Windows")
def test_resolve_windows_finds_notepad():
    resolved = app_launcher.resolve_windows("notepad")
    assert resolved and resolved.lower().endswith("notepad.exe")


@pytest.mark.skipif(os.name != "nt", reason="test Windows")
def test_open_app_dry_run():
    out = open_app({"name": "notepad"}, dry_run=True)
    assert "[dry_run]" in out and "notepad" in out.lower()


def test_open_app_unknown_raises_tool_error():
    with pytest.raises(ToolError) as exc:
        open_app({"name": "ung-dung-khong-ton-tai-xyz123"}, dry_run=True)
    assert "Không tìm thấy" in str(exc.value)


def test_open_app_empty_name():
    with pytest.raises(ToolError):
        open_app({"name": "   "}, dry_run=True)


@pytest.mark.skipif(os.name == "nt", reason="chỉ chạy trên Android")
def test_open_app_android_without_jnius():
    with pytest.raises(ToolError) as exc:
        open_app({"name": "youtube"})
    assert "Android" in str(exc.value)


# -- giờ/ngày ----------------------------------------------------------------
def test_get_time_format():
    out = get_time({})
    assert out.startswith("Bây giờ là") and "giờ" in out
    datetime.strptime(out.split("ngày ")[1], "%d/%m/%Y")  # không ném = đúng định dạng


def test_get_date_format():
    out = get_date({})
    assert out.startswith("Hôm nay là")
    assert any(w in out for w in ["Thứ", "Chủ Nhật"])
