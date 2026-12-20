"""Test thiết lập CA bundle (GĐ 14 — lỗi SSL CERTIFICATE_VERIFY_FAILED)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from xiaozhi import tls

ROOT = Path(__file__).resolve().parents[1]
ENV_VARS = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "SSL_CERT_DIR")


def _clean_env(monkeypatch) -> None:
    for v in ENV_VARS:
        monkeypatch.delenv(v, raising=False)


def test_setup_dung_certifi_khi_file_co(monkeypatch, tmp_path):
    """certifi có file → trỏ cả SSL_CERT_FILE lẫn REQUESTS_CA_BUNDLE."""
    _clean_env(monkeypatch)
    pem = tmp_path / "cacert.pem"
    pem.write_text("-----BEGIN CERTIFICATE-----", encoding="utf-8")
    monkeypatch.setattr("certifi.where", lambda: str(pem))
    assert tls.setup_ca_bundle() == str(pem)
    assert os.environ["SSL_CERT_FILE"] == str(pem)
    assert os.environ["REQUESTS_CA_BUNDLE"] == str(pem)


def test_setup_bo_qua_khi_file_thieu(monkeypatch, tmp_path):
    """certifi.where() trỏ file không tồn tại → không set gì, trả None."""
    _clean_env(monkeypatch)
    monkeypatch.setattr("certifi.where", lambda: str(tmp_path / "khong_ton_tai.pem"))
    assert tls.setup_ca_bundle() is None
    assert "SSL_CERT_FILE" not in os.environ
    assert "REQUESTS_CA_BUNDLE" not in os.environ


def test_setup_thieu_certifi_het(monkeypatch):
    """Không import được certifi (giả lập APK thiếu) → vẫn không crash."""
    _clean_env(monkeypatch)
    monkeypatch.setitem(sys.modules, "certifi", None)  # import → ImportError
    assert tls.setup_ca_bundle() is None
    assert "SSL_CERT_FILE" not in os.environ


def test_setup_giu_env_da_set(monkeypatch, tmp_path):
    """Env đã có giá trị từ trước (setdefault) → không ghi đè."""
    _clean_env(monkeypatch)
    pem = tmp_path / "cacert.pem"
    pem.write_text("x", encoding="utf-8")
    monkeypatch.setattr("certifi.where", lambda: str(pem))
    monkeypatch.setenv("SSL_CERT_FILE", "/gia_tri_cu")
    tls.setup_ca_bundle()
    assert os.environ["SSL_CERT_FILE"] == "/gia_tri_cu"
    assert os.environ["REQUESTS_CA_BUNDLE"] == str(pem)


def test_setup_idempotent(monkeypatch, tmp_path):
    """Gọi 2 lần → kết quả như nhau, không lỗi."""
    _clean_env(monkeypatch)
    pem = tmp_path / "cacert.pem"
    pem.write_text("x", encoding="utf-8")
    monkeypatch.setattr("certifi.where", lambda: str(pem))
    assert tls.setup_ca_bundle() == str(pem)
    assert tls.setup_ca_bundle() == str(pem)


def test_main_goi_setup_ca_bundle():
    """xiaozhi.main (entry GUI/CLI/Android) phải gọi setup trước khi chạy app."""
    src = (ROOT / "src" / "xiaozhi" / "main.py").read_text(encoding="utf-8")
    assert "setup_ca_bundle" in src


def test_https_context_co_chung_chi():
    """https_context() tra SSLContext da nap cert tu certifi (khong rong)."""
    import ssl

    ctx = tls.https_context()
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.get_ca_certs(), "context phai co chung chi"
