"""Quyền runtime trên Android (đặc biệt RECORD_AUDIO cho nút mic).

Android 6+ yêu cầu xin quyền lúc chạy dù manifest đã khai — thiếu bước này
MediaRecorder sẽ ném SecurityException ("Permission denied").
Module `android.permissions` do python-for-android cung cấp (đã đối chiếu
source p4a: check_permission / request_permissions(list, callback)).
"""

from __future__ import annotations

import logging
import sys
from typing import Callable

log = logging.getLogger(__name__)

MIC_PERMISSION = "android.permission.RECORD_AUDIO"


def is_android() -> bool:
    return sys.platform == "android"


def has_permission(perm: str = MIC_PERMISSION) -> bool:
    """True nếu đã có quyền. PC luôn True; thiếu module (môi trường dev)
    → True để tự thử ghi âm và báo lỗi thật nếu có."""
    if not is_android():
        return True
    try:
        from android.permissions import check_permission  # type: ignore[import-not-found]
    except Exception:
        return True
    try:
        return bool(check_permission(perm))
    except Exception as exc:  # check lỗi → coi như chưa có, sẽ xin lại
        log.warning("check_permission lỗi: %s", exc)
        return False


def request_permission(
    callback: Callable[[bool], None], perm: str = MIC_PERMISSION
) -> None:
    """Xin quyền; `callback(granted)` được gọi xong khi user trả lời
    (thread callback của Java — caller tự chuyển về main thread nếu cần UI)."""
    if has_permission(perm):
        callback(True)
        return
    try:
        from android.permissions import request_permissions  # type: ignore[import-not-found]
    except Exception as exc:
        log.warning("Không xin được quyền (thiếu android.permissions): %s", exc)
        callback(False)
        return

    def _on_result(permissions, grant_results) -> None:
        # grant_results: list[bool] (p4a đã đổi từ mã PERMISSION_GRANTED)
        ok = bool(grant_results) and all(grant_results)
        if not ok:
            # ngắt giữa chừng có thể trả list rỗng → check lại cho chắc
            ok = has_permission(perm)
        callback(ok)

    try:
        request_permissions([perm], _on_result)
    except Exception as exc:
        log.warning("request_permissions lỗi: %s", exc)
        callback(False)
