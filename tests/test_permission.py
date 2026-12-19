"""Test quyền mic Android (giả lập module android.permissions của p4a)."""

from __future__ import annotations

import sys
import types

from xiaozhi.voice import permission


def _fake_android(monkeypatch, granted: bool, request_cb=None):
    """Giả lập package `android.permissions` (đúng API p4a đã đọc source)."""
    state = {"checked": 0, "requested": []}

    def check_permission(perm):
        state["checked"] += 1
        return granted if request_cb is None else state.get("granted_now", granted)

    def request_permissions(perms, callback=None):
        state["requested"].append(list(perms))
        if request_cb is not None:
            request_cb(callback, state)  # test tự quyết định kết quả

    pkg = types.ModuleType("android")
    pkg.__path__ = []  # cho phép import con
    mod = types.ModuleType("android.permissions")
    mod.check_permission = check_permission
    mod.request_permissions = request_permissions
    monkeypatch.setitem(sys.modules, "android", pkg)
    monkeypatch.setitem(sys.modules, "android.permissions", mod)
    return state


def test_pc_luon_co_quyen(monkeypatch):
    monkeypatch.setattr(permission, "is_android", lambda: False)
    assert permission.has_permission() is True
    seen = []
    permission.request_permission(seen.append)
    assert seen == [True]


def test_android_da_cap_quyen_ngay_lap_tuc(monkeypatch):
    monkeypatch.setattr(permission, "is_android", lambda: True)
    state = _fake_android(monkeypatch, granted=True)
    assert permission.has_permission() is True
    seen = []
    permission.request_permission(seen.append)
    assert seen == [True]
    assert state["requested"] == []  # không xin lại khi đã có


def test_android_xin_quyen_user_dong_y(monkeypatch):
    monkeypatch.setattr(permission, "is_android", lambda: True)

    def grant(callback, state):
        state["granted_now"] = True
        callback(["android.permission.RECORD_AUDIO"], [True])

    _fake_android(monkeypatch, granted=False, request_cb=grant)
    seen = []
    permission.request_permission(seen.append)
    assert seen == [True]


def test_android_user_tu_choi(monkeypatch):
    monkeypatch.setattr(permission, "is_android", lambda: True)

    def deny(callback, state):
        callback(["android.permission.RECORD_AUDIO"], [False])

    _fake_android(monkeypatch, granted=False, request_cb=deny)
    seen = []
    permission.request_permission(seen.append)
    assert seen == [False]


def test_android_khong_nhan_duoc_ket_qua_check_lai(monkeypatch):
    """Callback rỗng (bị ngắt) → check lại quyền thật."""
    monkeypatch.setattr(permission, "is_android", lambda: True)

    def interrupted(callback, state):
        state["granted_now"] = True  # user đã cấp ở dialog nhưng result rỗng
        callback([], [])

    _fake_android(monkeypatch, granted=False, request_cb=interrupted)
    seen = []
    permission.request_permission(seen.append)
    assert seen == [True]


def test_thieu_module_quyen_van_chay(monkeypatch):
    """Môi trường không có android.permissions → không crash (coi như cho
    phép để tự thử ghi âm, lỗi thật sẽ do recorder báo)."""
    monkeypatch.setattr(permission, "is_android", lambda: True)
    monkeypatch.setitem(sys.modules, "android", None)  # ép import lỗi
    monkeypatch.delitem(sys.modules, "android.permissions", raising=False)
    seen = []
    permission.request_permission(seen.append)
    assert seen == [True]
