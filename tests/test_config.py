"""Test cấu hình: nạp/lưu, mặc định, đổi thư mục dữ liệu, key từ môi trường."""

from __future__ import annotations

import json

import pytest

from xiaozhi.config import (
    CONFIG_FILE_NAME,
    MODE_AUTO,
    MODE_OFFLINE,
    MODE_ONLINE,
    AppConfig,
    default_data_dir,
)


def test_load_defaults_when_no_file(tmp_path):
    cfg = AppConfig.load(tmp_path / CONFIG_FILE_NAME)
    assert cfg.mode == MODE_AUTO
    assert cfg.online_provider == "gemini"
    assert cfg.provider("gemini")["base_url"].startswith("https://")
    assert not cfg.path.exists()  # chưa lưu thì chưa tạo file


def test_save_and_reload_roundtrip(tmp_path):
    path = tmp_path / CONFIG_FILE_NAME
    cfg = AppConfig.load(path)
    cfg.mode = MODE_OFFLINE
    cfg.set_provider_field("gemini", api_key="TEST-KEY-123")
    cfg.save()

    assert path.exists()
    reloaded = AppConfig.load(path)
    assert reloaded.mode == MODE_OFFLINE
    assert reloaded.provider("gemini")["api_key"] == "TEST-KEY-123"
    # khoá mới vẫn giữ khoá mặc định cũ
    assert reloaded.provider("ollama")["base_url"].startswith("http://localhost:11434")


def test_corrupt_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / CONFIG_FILE_NAME
    path.write_text("{hỏng", encoding="utf-8")
    cfg = AppConfig.load(path)
    assert cfg.mode == MODE_AUTO


def test_unknown_keys_from_file_are_kept(tmp_path):
    path = tmp_path / CONFIG_FILE_NAME
    path.write_text(json.dumps({"mode": MODE_ONLINE, "khong_biet": 1}), encoding="utf-8")
    cfg = AppConfig.load(path)
    assert cfg.mode == MODE_ONLINE
    assert cfg.as_dict()["khong_biet"] == 1


def test_invalid_mode_rejected(tmp_path):
    cfg = AppConfig.load(tmp_path / CONFIG_FILE_NAME)
    with pytest.raises(ValueError):
        cfg.mode = "bat-ky"


def test_env_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XIAOZHI_DATA_DIR", str(tmp_path))
    assert default_data_dir() == tmp_path
    cfg = AppConfig.load()  # không truyền path -> dùng XIAOZHI_DATA_DIR
    assert cfg.path == tmp_path / CONFIG_FILE_NAME


def test_api_key_env_override(tmp_path, monkeypatch):
    cfg = AppConfig.load(tmp_path / CONFIG_FILE_NAME)
    cfg.set_provider_field("gemini", api_key="tu-file")
    monkeypatch.setenv("XIAOZHI_API_KEY_GEMINI", "tu-moi-truong")
    assert cfg.api_key_for("gemini") == "tu-moi-truong"
    monkeypatch.delenv("XIAOZHI_API_KEY_GEMINI")
    assert cfg.api_key_for("gemini") == "tu-file"
