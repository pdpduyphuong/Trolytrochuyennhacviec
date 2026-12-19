"""Test CLI thật bằng subprocess (chạy `python -m xiaozhi`)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_cli(args, tmp_path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env["XIAOZHI_DATA_DIR"] = str(tmp_path)  # cách ly config của người dùng thật
    # cách ly key thật trên máy dev/CI — test không được phụ thuộc env ngoài
    for key in list(env):
        if key.startswith("XIAOZHI_API_KEY") or key in ("GEMINI_API_KEY", "OPENAI_API_KEY"):
            env.pop(key)
    return subprocess.run(
        [sys.executable, "-m", "xiaozhi", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=120,
        cwd=str(ROOT),
    )


def test_version(tmp_path):
    proc = run_cli(["--version"], tmp_path)
    assert proc.returncode == 0
    assert "0.1.0" in proc.stdout


def test_cli_mock_single_turn(tmp_path):
    proc = run_cli(["--cli", "--provider", "mock", "xin chào"], tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "mock" in proc.stdout
    assert "Xiaozhi" in proc.stdout


def test_cli_mock_tool_call(tmp_path):
    proc = run_cli(["--cli", "--provider", "mock", "mở google.com"], tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "open_url" in proc.stdout  # có in sự kiện công cụ


def test_check_mock(tmp_path):
    proc = run_cli(["--check", "--provider", "mock"], tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout and "mock" in proc.stdout


def test_tools_list(tmp_path):
    proc = run_cli(["--tools"], tmp_path)
    assert proc.returncode == 0
    assert "open_url" in proc.stdout and "open_app" in proc.stdout
    assert "add_reminder" in proc.stdout


def test_history_db_created_after_cli(tmp_path):
    run_cli(["--cli", "--provider", "mock", "xin chào"], tmp_path)
    assert (tmp_path / "history.db").exists()


def test_cli_loi_tra_exit_code_khac_0(tmp_path):
    """Chat lỗi (gemini không có key trong config tạm → bỏ qua hết → LLMError)
    phải exit ≠ 0 — bug cũ: cmd_cli luôn return 0 dù lỗi.
    """
    proc = run_cli(["--cli", "--provider", "gemini", "xin chào"], tmp_path)
    assert proc.returncode == 1, (proc.returncode, proc.stdout, proc.stderr)
    assert "[Lỗi]" in proc.stderr


# ------------------------------------------------- mở app không tham số (GĐ 10)
def test_main_khong_tham_so_van_mo_gui(tmp_path, monkeypatch):
    """Chạy `main()` KHÔNG có đối số (đúng như entry Windows và Android)
    phải tạo router rồi mở GUI — bug cũ: `router` chưa tồn tại ở dòng cuối
    → UnboundLocalError → exe báo hộp thoại, APK chết sau màn hình loading.
    """
    import xiaozhi.main as xz_main
    from xiaozhi.llm.router import LLMRouter

    monkeypatch.setenv("XIAOZHI_DATA_DIR", str(tmp_path))
    # không đụng logging thật (idempotent theo process → làm nhiễu test logging)
    monkeypatch.setattr(xz_main, "setup_logging", lambda *a, **k: tmp_path)
    seen = {}

    def fake_gui(config, router):
        seen["router"] = router
        return 42

    monkeypatch.setattr(xz_main, "launch_gui", fake_gui)

    rc = xz_main.main([])  # trước đây ném UnboundLocalError
    assert rc == 42
    assert isinstance(seen["router"], LLMRouter)


def test_main_cot_gui_van_mo_duoc_gui(tmp_path, monkeypatch):
    import xiaozhi.main as xz_main
    from xiaozhi.llm.router import LLMRouter

    monkeypatch.setenv("XIAOZHI_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(xz_main, "setup_logging", lambda *a, **k: tmp_path)
    seen = {}

    def fake_gui(config, router):
        seen["r"] = router
        return 7

    monkeypatch.setattr(xz_main, "launch_gui", fake_gui)
    assert xz_main.main(["--gui"]) == 7
    assert isinstance(seen["r"], LLMRouter)


def test_main_check_va_tools_khong_bi_anh_huong(tmp_path, monkeypatch):
    """Các nhánh có tham số phải chạy đúng như cũ (không mở GUI)."""
    import xiaozhi.main as xz_main

    monkeypatch.setenv("XIAOZHI_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(xz_main, "setup_logging", lambda *a, **k: tmp_path)
    called = []
    monkeypatch.setattr(
        xz_main, "launch_gui", lambda *a: called.append(a) or 0
    )
    assert xz_main.main(["--check", "--provider", "mock"]) == 0
    assert xz_main.main(["--tools"]) == 0
    assert called == [], "check/tools không được mở GUI"
