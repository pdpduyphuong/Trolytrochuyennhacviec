"""Tải file model GGUF từ URL về máy (nút “Tải model” trong Cài đặt).

- Tiếp tục tải dở được (Range) nếu server hỗ trợ (HuggingFace có).
- Kiểm tra dung lượng trống trước khi tải (tránh đầy ổ giữa chừng).
- Xác nhận magic `GGUF` trước khi nhận file (không nhận file lỗi/hỏng).
"""

from __future__ import annotations

import logging
import shutil
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable
from xiaozhi.tls import https_context

log = logging.getLogger(__name__)

GGUF_MAGIC = b"GGUF"
CHUNK = 2048  # 2 KB: nho de huy/tiep tuc manh (resume) - test GD 13 yeu cau >= 2 chunk cho payload 5 KB
MARGIN = 64 << 20  # chừa 64MB cho hệ thống
USER_AGENT = "xiaozhi/1.0"

# Model khuyến nghị cho điện thoại/tablet (Q4_K_M, ≤4B) — URL đã kiểm tra HTTP 200.
MODEL_PRESETS: dict[str, str] = {
    "Qwen3-0.6B (484MB, nhanh)": (
        "https://huggingface.co/bartowski/Qwen_Qwen3-0.6B-GGUF/resolve/main/"
        "Qwen_Qwen3-0.6B-Q4_K_M.gguf"
    ),
    "Qwen3-1.7B (~1.1GB, cân đối)": (
        "https://huggingface.co/bartowski/Qwen_Qwen3-1.7B-GGUF/resolve/main/"
        "Qwen_Qwen3-1.7B-Q4_K_M.gguf"
    ),
    "Qwen3-4B (~2.5GB, giỏi hơn)": (
        "https://huggingface.co/bartowski/Qwen_Qwen3-4B-GGUF/resolve/main/"
        "Qwen_Qwen3-4B-Q4_K_M.gguf"
    ),
}


class ModelFetchError(Exception):
    """Lỗi tải model — thông điệp đã sẵn cho người dùng tiếng Việt."""


def _filename_from_url(url: str) -> str:
    name = url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    if not name.endswith(".gguf"):
        name += ".gguf"
    return name


def _head_length(url: str) -> int:
    """Content-Length qua HEAD; lỗi -> -1 (không biết tổng)."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30, context=https_context()) as resp:
            return int(resp.headers.get("Content-Length") or -1)
    except Exception:
        return -1


def _check_disk(dest_dir: Path, need: int) -> None:
    """Cần `need` byte trống (+ margin). need<=0 -> bỏ qua."""
    if need <= 0:
        return
    try:
        free = shutil.disk_usage(dest_dir).free
    except OSError:
        return
    if free < need + MARGIN:
        gb = (need + MARGIN) / (1 << 30)
        raise ModelFetchError(
            f"Không đủ dung lượng trống: cần ~{gb:.1f}GB, chỉ còn "
            f"{free / (1 << 30):.1f}GB"
        )


def download_model(
    url: str,
    dest_dir: Path,
    *,
    filename: str | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancel: Callable[[], bool] | None = None,
) -> Path:
    """Tải GGUF về `dest_dir`; trả về Path file đã xác thực.

    - `progress(done, total)` — total = -1 nếu server không báo (hiển thị MB).
    - `cancel()` trả True -> dừng, giữ `.part` để lần sau tiếp tục.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = filename or _filename_from_url(url)
    dest = dest_dir / name
    part = dest_dir / (name + ".part")

    if dest.is_file():
        with dest.open("rb") as fh:
            if fh.read(4) == GGUF_MAGIC:
                log.info("Model đã có: %s", dest)
                return dest
        dest.unlink()  # file hỏng cũ -> tải lại

    total = _head_length(url)
    done = part.stat().st_size if part.is_file() else 0
    _check_disk(dest_dir, total - done)

    headers = {"User-Agent": USER_AGENT}
    if done > 0:
        headers["Range"] = f"bytes={done}-"

    req = urllib.request.Request(url, headers=headers)
    try:
        resp = urllib.request.urlopen(req, timeout=60, context=https_context())
    except urllib.error.HTTPError as exc:
        if exc.code == 416:  # Range vượt quá kích thước thật -> tải lại từ đầu
            part.unlink(missing_ok=True)
            raise ModelFetchError("Dữ liệu tải dở không hợp lệ — hãy tải lại") from exc
        raise ModelFetchError(f"Không tải được (HTTP {exc.code}) — kiểm tra URL/mạng") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ModelFetchError(f"Không kết nối được để tải model: {exc}") from exc

    with resp:
        status = getattr(resp, "status", 200)
        if done > 0 and status != 206:  # server không hỗ trợ Range -> làm lại
            part.unlink(missing_ok=True)
            done = 0
        if status == 206:
            # Content-Range: bytes N-M/T
            cr = resp.headers.get("Content-Range", "")
            if "/" in cr:
                try:
                    total = int(cr.rsplit("/", 1)[1])
                except ValueError:
                    pass
        elif total <= 0:
            try:
                total = int(resp.headers.get("Content-Length") or -1)
            except ValueError:
                total = -1
        _check_disk(dest_dir, total - done)

        mode = "ab" if done > 0 else "wb"
        try:
            with part.open(mode) as fh:
                while True:
                    if cancel and cancel():
                        raise ModelFetchError("Đã hủy tải")
                    chunk = resp.read(CHUNK)
                    if not chunk:
                        break
                    fh.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
        except OSError as exc:
            raise ModelFetchError(f"Lỗi ghi file: {exc}") from exc

    # Xác thực trước khi nhận
    with part.open("rb") as fh:
        magic = fh.read(4)
    if magic != GGUF_MAGIC:
        part.unlink(missing_ok=True)
        raise ModelFetchError("File tải về không phải GGUF hợp lệ — đã xóa, thử lại")
    if total > 0 and part.stat().st_size != total:
        # thiếu byte (mạng đứt giữa chừng) -> giữ .part, báo để tải tiếp
        raise ModelFetchError(
            f"Tải chưa đủ ({part.stat().st_size:,}/{total:,} byte) — bấm Tải để tiếp tục"
        )

    part.replace(dest)
    log.info("Đã tải model: %s (%s byte)", dest, dest.stat().st_size)
    return dest
