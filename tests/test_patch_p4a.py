"""Test vá p4a (GĐ 9): bước cài pure-python phải có --platform android.

Xem PLAN.md GĐ 9 run #4: requirements.txt chứa URL wheel android nhưng
lệnh pip cài cuối thiếu --platform → "is not a supported wheel".
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PATCH_PATH = ROOT / "packaging" / "android" / "patch_p4a.py"

# Đoạn code THẬT của p4a master (pythonforandroid/build.py,
# run_pymodules_install) — nếu p4a đổi code thì anchor sẽ lệch → CI báo lỗi.
REAL_SNIPPET = """\
        # Install the manually specified requirements first:
        if not modules:
            info('There are no Python modules to install, skipping')
        else:
            shprint(sh.bash, '-c', (
                "venv/bin/pip " +
                "install -v --target '{0}' --no-deps -r requirements.txt"
            ).format(ctx.get_site_packages_dir(arch).replace("'", "'\\"\\"'")),
                    _env=copy.copy(env))
"""
# Bọc thành module Python hợp lệ để `compile()` được (indent 8/12 giữ nguyên
# vì anchor của p4a nằm ở đúng độ sâu đó)
WRAPPED = "def _run(ctx, arch, modules, shprint, sh, copy, info):\n" + REAL_SNIPPET


def _load_patch_module():
    spec = importlib.util.spec_from_file_location("patch_p4a", PATCH_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


patch_p4a = _load_patch_module()


def test_patch_script_ton_tai():
    assert PATCH_PATH.is_file()
    src = PATCH_PATH.read_text(encoding="utf-8")
    assert "get_wheel_platform_tags" in src
    assert "--only-binary=:all:" in src
    assert "is not a supported" in src  # mô tả đúng bug


def test_patch_source_vao_doan_code_that():
    patched, changed = patch_p4a.patch_source(WRAPPED)
    assert changed is True
    assert patch_p4a.MARK in patched
    # cờ đã được thêm vào đúng lệnh pip cài cuối
    assert "--platform=" in patched
    assert "_xiaozhi_flags" in patched
    assert "requirements.txt \" + _xiaozhi_flags" in patched
    # vẫn là một file Python hợp lệ
    compile(patched, "build.py", "exec")
    # idempotent
    again, changed2 = patch_p4a.patch_source(patched)
    assert changed2 is False
    assert again == patched


def test_coi_dung_bo_coc_cua_p4a():
    """Flags phải giống hệt bước resolve của p4a (đã test thật với pip 26.3.1)."""
    patched, _ = patch_p4a.patch_source(WRAPPED)
    assert "--python-version" in patched
    assert "ctx.python_recipe.major_minor_version_string" in patched
    # PyProjectRecipe đã là tên p4a dùng trong build.py → không import thêm
    assert "PyProjectRecipe.get_wheel_platform_tags(arch.arch, ctx)" in patched


def test_patch_file_idempotent(tmp_path: Path):
    fake = tmp_path / "build.py"
    fake.write_text(WRAPPED, encoding="utf-8")
    assert patch_p4a.patch_file(fake) is True
    first = fake.read_text(encoding="utf-8")
    assert patch_p4a.MARK in first
    assert patch_p4a.patch_file(fake) is False
    assert fake.read_text(encoding="utf-8") == first


def test_thieu_anchor_bao_loi_ro():
    with pytest.raises(SystemExit):
        patch_p4a.patch_source("khong co anchor o day\n")
    dup = WRAPPED + WRAPPED
    with pytest.raises(SystemExit):
        patch_p4a.patch_source(dup)


def test_find_p4a_build_py_thieu_thi_bao_loi(tmp_path: Path):
    with pytest.raises(SystemExit):
        patch_p4a.find_p4a_build_py(str(tmp_path / "khong-ton-tai"))
    # truyền thẳng file build.py thì nhận được
    f = tmp_path / "build.py"
    f.write_text(REAL_SNIPPET, encoding="utf-8")
    assert patch_p4a.find_p4a_build_py(str(f)) == f.resolve()
    # truyền thư mục gốc p4a thì tự nối pythonforandroid/build.py
    p4a_root = tmp_path / "python-for-android"
    (p4a_root / "pythonforandroid").mkdir(parents=True)
    (p4a_root / "pythonforandroid" / "build.py").write_text(
        REAL_SNIPPET, encoding="utf-8"
    )
    assert patch_p4a.find_p4a_build_py(str(p4a_root)) == (
        p4a_root / "pythonforandroid" / "build.py"
    ).resolve()


def test_find_p4a_build_py_tim_theo_cwd_truoc(tmp_path: Path, monkeypatch):
    """buildozer đặt p4a trong .buildozer CỦA DỰ ÁN (run #5 vá nhầm
    ~/.buildozer → code chưa vá nên vẫn lỗi) → phải dò cwd trước."""
    proj = tmp_path / "du-an"
    p4a = proj / ".buildozer" / "android" / "platform" / "python-for-android"
    (p4a / "pythonforandroid").mkdir(parents=True)
    (p4a / "pythonforandroid" / "build.py").write_text(
        REAL_SNIPPET, encoding="utf-8"
    )
    monkeypatch.chdir(proj)
    found = patch_p4a.find_p4a_build_py(None)
    assert found == (p4a / "pythonforandroid" / "build.py").resolve()
    # ưU tiên bản trong dự án ngay cả khi ~/.buildozer cũng có
    home_p4a = (
        tmp_path / "home" / ".buildozer" / "android" / "platform"
        / "python-for-android"
    )
    (home_p4a / "pythonforandroid").mkdir(parents=True)
    (home_p4a / "pythonforandroid" / "build.py").write_text(
        REAL_SNIPPET, encoding="utf-8"
    )
    monkeypatch.setattr(
        patch_p4a.Path, "home", staticmethod(lambda: tmp_path / "home")
    )
    assert patch_p4a.find_p4a_build_py(None) == found
    # danh sách 2 ứng viên đúng thứ tự: dự án trước, home sau
    cands = patch_p4a.candidate_dirs(proj)
    assert cands[0] == p4a
    assert cands[1] == home_p4a
