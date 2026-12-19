"""Test vá buildozer (GĐ 9): chỉ chọn build-tools bản final, không bản RC.

Xem PLAN.md GĐ 9 — bug: buildozer 1.6.0 stringify `38.0.0-rc2` thành
`38.0.0rc2` rồi gọi sdkmanager sai tên → CI chết sớm.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PATCH_PATH = ROOT / "packaging" / "android" / "patch_buildozer.py"


def _load_patch_module():
    spec = importlib.util.spec_from_file_location("patch_buildozer", PATCH_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


patch_buildozer = _load_patch_module()


def _installed_android_py() -> Path | None:
    try:
        return patch_buildozer.find_android_py()
    except Exception:
        return None


def test_patch_script_ton_tai():
    assert PATCH_PATH.is_file()
    src = PATCH_PATH.read_text(encoding="utf-8")
    assert "_android_list_build_tools_versions" in src
    assert "is_prerelease" in src


def test_patch_source_vao_file_buildozer_that():
    """Vá nội dung file android.py thật của buildozer đang cài."""
    android_py = _installed_android_py()
    if android_py is None:
        pytest.skip("buildozer chưa cài trong môi trường này")
    original = android_py.read_text(encoding="utf-8")

    patched, changed = patch_buildozer.patch_source(original)
    assert changed is True
    assert patch_buildozer.MARK in patched
    # anchor cũ vẫn còn (dòng append không bị mất)
    assert original.count(patch_buildozer.ANCHOR) == 1
    assert patched.count(patch_buildozer.ANCHOR) == 1
    # guard nằm TRƯỚC dòng append (continue phải chặn được)
    assert patched.index("is_prerelease") < patched.index(patch_buildozer.ANCHOR)
    # file vẫn biên dịch được sau khi vá
    compile(patched, "android.py", "exec")
    # idempotent: vá lần 2 → không đổi
    again, changed2 = patch_buildozer.patch_source(patched)
    assert changed2 is False
    assert again == patched


def test_patch_file_idempotent(tmp_path: Path):
    """patch_file vá 1 lần, lần 2 báo DA_PATCH (không vá lại)."""
    fake = tmp_path / "android.py"
    fake.write_text(
        "def f(lines):\n"
        "    build_tools_versions = []\n"
        "    for line in lines:\n"
        "        build_tools_versions.append(parse(version))\n"
        "    return build_tools_versions\n",
        encoding="utf-8",
    )
    assert patch_buildozer.patch_file(fake) is True
    first = fake.read_text(encoding="utf-8")
    assert patch_buildozer.MARK in first
    assert patch_buildozer.patch_file(fake) is False
    assert fake.read_text(encoding="utf-8") == first
    compile(first, "android.py", "exec")


def test_patch_file_that_khong_duoc_sua(tmp_path: Path):
    """File thật (đã có MARK từ trước) → không bị sửa lần nữa."""
    android_py = _installed_android_py()
    if android_py is None:
        pytest.skip("buildozer chưa cài")
    backup = tmp_path / "android_backup.py"
    shutil.copy2(android_py, backup)
    # nếu file thật chưa vá thì vá trên bản copy rồi so sánh idempotent
    patch_buildozer.patch_file(backup)
    content = backup.read_text(encoding="utf-8")
    assert patch_buildozer.MARK in content
    assert patch_buildozer.patch_file(backup) is False
    assert backup.read_text(encoding="utf-8") == content


def test_chi_lay_build_tools_final():
    """Mô phỏng filter của patch: RC bị loại, final giữ lại và tên khớp SDK."""
    from packaging.version import parse

    listed = [
        "35.0.0",
        "36.0.0",
        "37.0.0",
        "38.0.0-rc1",
        "38.0.0-rc2",  # bug cũ: bị chọn rồi stringify sai tên
        "34.0.0-rc3",
    ]
    kept = [v for v in listed if not parse(v).is_prerelease]
    assert kept == ["35.0.0", "36.0.0", "37.0.0"]
    # tên gọi sdkmanager phải là chính xác package name có thật
    for v in kept:
        assert str(parse(v)) == v
    # và trong đó có bản final mới nhất → buildozer sẽ cài được
    assert max(kept, key=parse) == "37.0.0"


def test_khong_thieu_anchor():
    """Guard lỗi rõ ràng nếu upstream đổi code (anchor != 1 lần)."""
    with pytest.raises(SystemExit):
        patch_buildozer.patch_source("khong co anchor o day\n")
    with pytest.raises(SystemExit):
        patch_buildozer.patch_source(
            f"{patch_buildozer.ANCHOR}\n{patch_buildozer.ANCHOR}\n"
        )
