"""Vá bug python-for-android: bước cài pure-python cuối cùng thiếu --platform.

Vấn đề (PLAN.md GĐ 9, run #4):
- Bước resolve (`process_python_modules`) chạy pip với
  `--platform=android_24_arm64_v8a --python-version 3.14.2 --only-binary=:all:`
  rồi ghi vào requirements.txt **URL wheel android** (vd charset_normalizer).
- Bước cài cuối (`run_pymodules_install`) chạy
  `venv/bin/pip install -v --target ... --no-deps -r requirements.txt`
  **không có --platform** → pip tính tag theo máy host (linux x86_64) →
  báo `charset_normalizer-...-android_24_arm64_v8a.whl is not a supported
  wheel on this platform` → build chết.

Cách vá: thêm đúng bộ cờ của bước resolve vào lệnh pip cài cuối.
Đã kiểm chứng bằng pip 26.3.1 (đúng bản CI đang dùng): có cờ thì cài được
wheel android, không có cờ thì reproduces đúng lỗi trên.

Chạy:  python packaging/android/patch_p4a.py [thư_mục_p4a]
"""

from __future__ import annotations

import sys
from pathlib import Path

MARK = "# xiaozhi-patch"

# 3 dòng đầu của lệnh pip cài cuối trong run_pymodules_install (p4a master)
ANCHOR = (
    "            shprint(sh.bash, '-c', (\n"
    '                "venv/bin/pip " +\n'
    '                "install -v --target \'{0}\' --no-deps -r requirements.txt"\n'
)

INSERT = (
    "            # xiaozhi-patch: bước resolve dùng --platform android nhưng\n"
    "            # bước cài cuối không có → pip từ chối wheel android\n"
    "            _xiaozhi_flags = (\n"
    '                " ".join(\n'
    '                    "--platform=" + _t\n'
    "                    for _t in PyProjectRecipe.get_wheel_platform_tags("
    "arch.arch, ctx)\n"
    "                )\n"
    '                + " --python-version "\n'
    "                + ctx.python_recipe.major_minor_version_string\n"
    '                + " --only-binary=:all:"\n'
    "            )\n"
)

REPLACED_LINE = (
    '                "install -v --target \'{0}\' --no-deps -r requirements.txt "'
    " + _xiaozhi_flags\n"
)


def candidate_dirs(cwd: Path | None = None) -> list[Path]:
    """Các thư mục p4a có thể có: buildozer dùng `.buildozer` NGAY TRONG
    thư mục dự án (platform_dir = buildozer_dir/android/platform), còn
    `~/.buildozer` chỉ chứa SDK/NDK → phải dò cả hai."""
    cwd = Path.cwd() if cwd is None else Path(cwd)
    return [
        cwd / ".buildozer" / "android" / "platform" / "python-for-android",
        Path.home() / ".buildozer" / "android" / "platform" / "python-for-android",
    ]


def find_p4a_build_py(arg: str | None = None) -> Path:
    """Đường dẫn pythonforandroid/build.py của p4a đang dùng trên máy."""
    if arg:
        p = Path(arg).expanduser()
        if p.is_file():
            return p.resolve()
        p = p / "pythonforandroid" / "build.py"
        if not p.is_file():
            raise SystemExit(f"ERROR: không thấy p4a build.py tại {p}")
        return p.resolve()
    for d in candidate_dirs():
        p = d / "pythonforandroid" / "build.py"
        if p.is_file():
            return p.resolve()
    searched = ", ".join(str(d) for d in candidate_dirs())
    raise SystemExit(
        "ERROR: không thấy p4a build.py (đã tìm: "
        f"{searched}). Clone p4a trước: git clone -b master --single-branch "
        "https://github.com/kivy/python-for-android.git "
        "<thu_muc>/.buildozer/android/platform/python-for-android"
    )


def patch_source(src: str) -> tuple[str, bool]:
    """Trả về (nội dung mới, có_thay_đổi). Idempotent: đã vá → giữ nguyên."""
    if MARK in src:
        return src, False
    if src.count(ANCHOR) != 1:
        raise SystemExit(
            f"ERROR: tìm thấy {src.count(ANCHOR)} anchor (cần đúng 1) — "
            "p4a đã đổi code, xem lại patch_p4a.py"
        )
    new_src = src.replace(ANCHOR, INSERT + ANCHOR, 1)
    # đổi riêng dòng requirements.txt để gắn cờ vào lệnh pip
    old_line = (
        '                "install -v --target \'{0}\' --no-deps -r requirements.txt"\n'
    )
    if new_src.count(old_line) != 1:
        raise SystemExit("ERROR: không tìm thấy dòng requirements.txt để vá")
    new_src = new_src.replace(old_line, REPLACED_LINE, 1)
    return new_src, True


def patch_file(path: Path) -> bool:
    """Vá file tại `path`. Trả về True nếu có thay đổi."""
    new_src, changed = patch_source(path.read_text(encoding="utf-8"))
    if changed:
        compile(new_src, str(path), "exec")  # chắc chắn vẫn biên dịch được
        path.write_text(new_src, encoding="utf-8")
    return changed


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    path = find_p4a_build_py(argv[1] if len(argv) > 1 else None)
    changed = patch_file(path)
    print(("PATCHED: " if changed else "DA_PATCH: ") + str(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
