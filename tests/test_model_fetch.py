"""Test tải model GGUF (GĐ 13) — hermetic: HTTP server local trong tiến trình."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from xiaozhi.llm.model_fetch import (
    GGUF_MAGIC,
    MODEL_PRESETS,
    ModelFetchError,
    _filename_from_url,
    download_model,
)

PAYLOAD = GGUF_MAGIC + b"\x03\x00\x00\x00" + b"x" * 5000


class _Handler(BaseHTTPRequestHandler):
    """Phục vụ PAYLOAD; hỗ trợ Range (tùy cờ) để test tải tiếp."""

    payload = PAYLOAD
    support_range = True
    force_status = None  # ép mã trạng thái (test lỗi)

    def log_message(self, *args):  # im lặng
        pass

    def _headers(self, code, extra=None):
        self.send_response(code)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def do_HEAD(self):
        self._headers(200, {"Content-Length": str(len(self.payload))})

    def do_GET(self):
        if self.force_status:
            self._headers(self.force_status)
            return
        rng = self.headers.get("Range")
        if rng and self.support_range:
            start = int(rng.split("=")[1].split("-")[0])
            body = self.payload[start:]
            self._headers(
                206,
                {
                    "Content-Range": f"bytes {start}-{len(self.payload) - 1}/{len(self.payload)}",
                    "Content-Length": str(len(body)),
                },
            )
            self.wfile.write(body)
            return
        self._headers(200, {"Content-Length": str(len(self.payload))})
        self.wfile.write(self.payload)


@pytest.fixture()
def server():
    cls = type("H", (_Handler,), {"payload": PAYLOAD})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), cls)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    port = srv.server_address[1]
    yield lambda: (f"http://127.0.0.1:{port}/model.gguf", cls)
    srv.shutdown()
    srv.server_close()


def test_filename_from_url():
    assert _filename_from_url("https://x/y/z.gguf?a=1") == "z.gguf"
    assert _filename_from_url("https://x/y/z") == "z.gguf"


def test_presets_la_gguf_https():
    assert len(MODEL_PRESETS) >= 3
    for name, url in MODEL_PRESETS.items():
        assert name and url.startswith("https://") and url.endswith(".gguf")


def test_tai_thanh_cong_co_progress(server, tmp_path):
    url, _ = server()
    seen: list[tuple[int, int]] = []
    out = download_model(url, tmp_path, progress=lambda d, t: seen.append((d, t)))
    assert out.is_file() and out.name == "model.gguf"
    assert out.read_bytes() == PAYLOAD
    assert seen and seen[-1][0] == len(PAYLOAD) and seen[-1][1] == len(PAYLOAD)
    assert not list(tmp_path.glob("*.part"))


def test_da_co_file_tra_ve_ngay(server, tmp_path):
    url, _ = server()
    dest = tmp_path / "model.gguf"
    dest.write_bytes(GGUF_MAGIC + b"cu")
    out = download_model(url, tmp_path, progress=lambda *_: pytest.fail("không nên tải lại"))
    assert out == dest


def test_tai_tiep_tu_part(server, tmp_path):
    url, _ = server()
    part = tmp_path / "model.gguf.part"
    part.write_bytes(PAYLOAD[:1000])  # đã tải dở 1000 byte
    out = download_model(url, tmp_path)
    assert out.read_bytes() == PAYLOAD  # đủ byte, không tải lại từ đầu


def test_server_khong_support_range_tai_lai(server, tmp_path):
    url, handler = server()
    handler.support_range = False
    (tmp_path / "model.gguf.part").write_bytes(PAYLOAD[:1000])
    out = download_model(url, tmp_path)
    assert out.read_bytes() == PAYLOAD


def test_sai_magic_xoa_file_bao_loi(server, tmp_path):
    url, handler = server()
    handler.payload = b"KHONG-PHAI-GGUF" + b"y" * 100
    with pytest.raises(ModelFetchError, match="GGUF"):
        download_model(url, tmp_path)
    assert not (tmp_path / "model.gguf").exists()
    assert not list(tmp_path.glob("*.part"))


def test_http_404_bao_loi_ro(server, tmp_path):
    url, handler = server()
    handler.force_status = 404
    with pytest.raises(ModelFetchError, match="404"):
        download_model(url, tmp_path)


def test_cancel_giu_part_de_tiep_tuc(server, tmp_path):
    url, _ = server()
    calls = {"n": 0}

    def cancel() -> bool:
        calls["n"] += 1
        return calls["n"] > 1  # hủy ngay chunk thứ 2

    with pytest.raises(ModelFetchError, match="hủy"):
        download_model(url, tmp_path, cancel=cancel)
    part = tmp_path / "model.gguf.part"
    assert part.is_file() and 0 < part.stat().st_size < len(PAYLOAD)


def test_thieu_dung_luong_bao_loi(server, tmp_path, monkeypatch):
    import shutil

    url, _ = server()
    fake = shutil.disk_usage  # namedtuple(total, used, free)
    monkeypatch.setattr(
        shutil, "disk_usage", lambda _p: fake(_p)._replace(free=10)  # 10 byte trống
    )
    with pytest.raises(ModelFetchError, match="Không đủ dung lượng"):
        download_model(url, tmp_path)


def test_thieu_mang_bao_loi(tmp_path):
    with pytest.raises(ModelFetchError, match="Không kết nối"):
        download_model("http://127.0.0.1:1/khong-ton-tai.gguf", tmp_path)


def test_download_truyen_ssl_context_vao_urlopen(monkeypatch, tmp_path):
    """urlopen phai nhan context= SSLContext voi CA ro rang (GD 14 v2):
    neu chi set env SSL_CERT_FILE ma Android khong doc thi van loi SSL."""
    import ssl

    from xiaozhi.llm import model_fetch

    seen = {}

    def fake_urlopen(req, timeout=None, context=None, **kw):
        seen["context"] = context
        raise model_fetch.urllib.error.URLError("dung cho test")

    monkeypatch.setattr(model_fetch.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ModelFetchError):
        download_model("https://vi-du.example/m.gguf", tmp_path)
    assert isinstance(seen["context"], ssl.SSLContext)
    assert seen["context"].get_ca_certs()  # context phai co chung chi (certifi)
