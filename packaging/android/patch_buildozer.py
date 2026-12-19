"""Vá bug buildozer 1.6.0: tự chọn build-tools bản RC rồi gọi sdkmanager sai tên.

Vấn đề (xem PLAN.md GĐ 9):
- `sdkmanager --list` liệt kê `build-tools;38.0.0-rc2` (bản RC, có dấu `-`).
- buildozer parse bằng PEP 440 rồi stringify → `38.0.0rc2` (mất dấu `-`) →
  gọi `sdkmanager build-tools;38.0.0rc2` → Google báo
  "Failed to find package" → build chết sớm.
- Bản final mới nhất có thật: `37.0.0`.

Cách vá: trong `_android_list_build_tools_versions`, bỏ qua package
pre-release — chỉ lấy bản final. Vá file site-packages của buildozer
(an toàn: chạy lại nhiều lần, đã vá thì báo DA_PATCH và thoát 0).

Chạy:  python packaging/android/patch_buildozer.py
"""

from __future__ import annotations

import sys
from pathlib import Path

MARK = "# xiaozhi-patch"
ANCHOR = "build_tools_versions.append(parse(version))"


def find_android_py() -> Path:
    """Đường dẫn file android.py của buildozer đang cài.

    Không import module (bản Windows chủ động raise NotImplementedError),
    chỉ dò đường dẫn qua package spec.
    """
    import importlib.util

    spec = importlib.util.find_spec("buildozer")
    if spec is None or not spec.submodule_search_locations:
        raise SystemExit("ERROR: buildozer chưa cài (pip install buildozer)")
    root = Path(next(iter(spec.submodule_search_locations)))
    path = root / "targets" / "android.py"
    if not path.is_file():
        raise SystemExit(f"ERROR: không thấy {path}")
    return path.resolve()


def patch_source(src: str) -> tuple[str, bool]:
    """Trả về (nội dung mới, có_thay_đổi). Idempotent: đã vá → giữ nguyên.

    Chèn guard `if parse(version).is_prerelease: continue` ngay trước dòng
    anchor, với indent lấy từ chính dòng anchor (không hardcode).
    """
    if MARK in src:
        return src, False
    if src.count(ANCHOR) != 1:
        raise SystemExit(
            f"ERROR: tìm thấy {src.count(ANCHOR)} anchor (cần đúng 1): {ANCHOR}"
        )
    indent = ""
    for line in src.splitlines(keepends=True):
        if ANCHOR in line:
            if line.strip() != ANCHOR:
                raise SystemExit("ERROR: anchor phải là nguyên một dòng")
            indent = line[: len(line) - len(line.lstrip())]
            break
    guard = (
        f"if parse(version).is_prerelease:\n"
        f"{indent}    continue  {MARK} — chỉ lấy build-tools bản final\n"
        f"{indent}"
    )
    return src.replace(ANCHOR, guard + ANCHOR, 1), True


def patch_file(path: Path) -> bool:
    """Vá file tại `path`. Trả về True nếu có thay đổi."""
    new_src, changed = patch_source(path.read_text(encoding="utf-8"))
    if changed:
        path.write_text(new_src, encoding="utf-8")
    return changed


def main() -> int:
    path = find_android_py()
    changed = patch_file(path)
    print(("PATCHED: " if changed else "DA_PATCH: ") + str(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
