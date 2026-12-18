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
