"""Recipe p4a: đưa .so llama.cpp vào APK (bản prebuilt android-arm64 upstream).

Không build bằng NDK — dùng thẳng `llama-<version>-bin-android-arm64.tar.gz`
của ggml-org/llama.cpp (đã kiểm tra DT_NEEDED: chỉ phụ thuộc system/libggml,
không cần libc++_shared).

Cơ chế: Recipe.unpack giải nén rồi đổi tên thư mục gốc `llama-<version>` thành
tên recipe (`llamacpp`) → built_libraries trỏ rel_path rỗng; build.py gọi
`install_libraries()` LUÔN (kể cả khi should_build False) → copy vào
ctx.get_libs_dir(arch) → SDL bootstrap distribute_libs → libs/<arch>/ → APK.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from pythonforandroid.recipe import Recipe


class LlamaCppRecipe(Recipe):
    name = "llamacpp"
    version = "b13494"
    url = (
        "https://github.com/ggml-org/llama.cpp/releases/download/{version}/"
        "llama-{version}-bin-android-arm64.tar.gz"
    )

    # .so mà ctypes nạp (llamacpp.py): libllama → ggml → ggml-base;
    # backend CPU dlopen lúc chạy (ggml_backend_load_all) — giữ đủ 8 biến thể
    # armv + rpc (đúng như máy dev Windows đã load thật).
    built_libraries = {
        "libllama.so": "",
        "libggml.so": "",
        "libggml-base.so": "",
        "libggml-rpc.so": "",
        "libggml-cpu-android_armv8.0_1.so": "",
        "libggml-cpu-android_armv8.2_1.so": "",
        "libggml-cpu-android_armv8.2_2.so": "",
        "libggml-cpu-android_armv8.6_1.so": "",
        "libggml-cpu-android_armv9.0_1.so": "",
        "libggml-cpu-android_armv9.2_1.so": "",
        "libggml-cpu-android_armv9.2_2.so": "",
    }

    def install_libraries(self, arch) -> None:
        """Copy .so vào ctx libs — tự kiểm tra file sau unpack (lỗi rõ nếu thiếu)."""
        arch_name = getattr(arch, "arch", arch)
        build_dir = Path(self.get_build_dir(arch_name))
        libs_dir = Path(self.ctx.get_libs_dir(arch_name))
        libs_dir.mkdir(parents=True, exist_ok=True)
        missing = []
        for name in self.built_libraries:
            src = build_dir / name
            if not src.is_file():
                missing.append(name)
                continue
            shutil.copy2(src, libs_dir / name)
        if missing:
            raise RuntimeError(
                f"llamacpp: thiếu .so sau unpack trong {build_dir}: {missing}"
            )


recipe = LlamaCppRecipe()
