"""Điểm vào chính: CLI chat, kiểm tra kết nối, và khởi động GUI.

Ví dụ:
    python -m xiaozhi --cli "xin chào"           # một lượt, dùng preset mặc định
    python -m xiaozhi --cli --provider mock      # demo offline không cần key
    python -m xiaozhi --check                    # kiểm tra kết nối các provider
    python -m xiaozhi                            # mở giao diện đồ hoạ (Kivy)
"""

from __future__ import annotations

import argparse
import logging
import sys

from xiaozhi import __version__
from xiaozhi.config import MODE_AUTO, MODE_OFFLINE, MODE_ONLINE, AppConfig
from xiaozhi.logging_setup import setup_logging
from xiaozhi.tls import setup_ca_bundle

log = logging.getLogger("xiaozhi.main")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="xiaozhi", description="Trợ lý AI Xiaozhi (Windows + Android)"
    )
    p.add_argument("text", nargs="*", help="Câu hỏi/tác vụ cần thực hiện (bỏ trống = chat tương tác)")
    p.add_argument("--cli", action="store_true", help="Chạy trong terminal thay vì giao diện đồ hoạ")
    p.add_argument("--provider", help="Bắt buộc dùng provider này (vd: mock, gemini, ollama)")
    p.add_argument("--mode", choices=[MODE_AUTO, MODE_ONLINE, MODE_OFFLINE],
                   help="Ghi đè chế độ mạng của lần chạy này")
    p.add_argument("--check", action="store_true", help="Kiểm tra kết nối/key các provider rồi thoát")
    p.add_argument("--tools", action="store_true", help="Liệt kê các công cụ rồi thoát")
    p.add_argument("--gui", action="store_true", help="Mở giao diện đồ hoạ")
    p.add_argument("--version", action="version", version=f"xiaozhi {__version__}")
    return p


def _load_config(args: argparse.Namespace) -> AppConfig:
    config = AppConfig.load()
    if args.mode:
        config.mode = args.mode
    if args.provider:
        # Chạy đúng 1 provider: chuyển sang chế độ online và trỏ vào nó
        config.online_provider = args.provider
        if args.provider != "mock" and config.mode == MODE_AUTO:
            config.mode = MODE_ONLINE
        elif args.provider == "mock":
            config.mode = MODE_ONLINE
    return config


def cmd_check(config: AppConfig, router) -> int:
    results = router.check_connection()
    all_ok = True
    for name, (ok, reason) in results.items():
        mark = "OK " if ok else "LỖI"
        print(f"[{mark}] {name}: {reason}")
        all_ok = all_ok and ok
    return 0 if all_ok else 1


def cmd_tools(registry) -> int:
    if registry is None:
        print("Chưa có công cụ nào.")
        return 0
    for spec in registry.specs():
        print(f"- {spec.name}: {spec.description}")
    return 0


def _make_registry(config, conn):
    """Registry công cụ (mở web, mở app, nhắc việc...)."""
    from xiaozhi.tools import build_default_registry

    return build_default_registry(config, conn)


def cmd_cli(config, router, registry, conn, texts: list[str]) -> int:
    from xiaozhi.core.assistant import Assistant

    assistant = Assistant(config, router, registry, conn)

    def handle(user_text: str) -> bool:
        """Trả True nếu chat thành công (dùng cho exit code)."""
        result = assistant.ask(user_text)
        for ev in result.tool_events:
            print(f"  [công cụ] {ev.name}({ev.arguments}) -> {ev.result[:100]}")
        if result.error:
            print(f"[Lỗi] {result.error}", file=sys.stderr)
            return False
        if result.provider:
            print(f"  ({result.provider}) {result.text}")
        else:
            print(result.text)
        return True

    if texts:
        # exit code ≠ 0 khi chat lỗi (key sai, mất mạng...) để script/CI phát hiện
        return 0 if handle(" ".join(texts)) else 1

    print("Xiaozhi CLI — gõ 'thoát' để thoát.")
    while True:
        try:
            user_text = input("Bạn > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_text:
            continue
        if user_text.lower() in ("thoát", "exit", "quit"):
            break
        handle(user_text)
    return 0


def launch_gui(config: AppConfig, router) -> int:
    try:
        from xiaozhi.app.kivy_app import run_app
    except ImportError as exc:
        print(f"Không khởi động được giao diện đồ hoạ ({exc}).", file=sys.stderr)
        print("Dùng thử: python -m xiaozhi --cli --provider mock", file=sys.stderr)
        return 2
    return run_app(config, router)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(logging.WARNING)
    setup_ca_bundle()  # HTTPS can CA - Android khong co CA he thong (GD 14)

    config = _load_config(args)

    # Lười tạo router/registry để lệnh --version/--help không cần import nặng
    # (--version/--help đã thoát từ parse_args → tới đây là cần chạy app).
    # CHÚ Ý: phải tạo router cho CẢ nhánh không có tham số — trước đây router
    # chỉ tạo trong nhánh có tham số nên `launch_gui(config, router)` ở cuối
    # ném UnboundLocalError → exe Windows báo lỗi, APK Android chết sau
    # màn hình loading (PLAN.md GĐ 10).
    from xiaozhi.llm.router import LLMRouter

    router = LLMRouter(config)
    registry = None
    conn = None
    if args.tools or args.cli or args.text:
        from xiaozhi.storage import db

        conn = db.connect(config.path.parent / "history.db")
        registry = _make_registry(config, conn)

    if args.check:
        return cmd_check(config, router)
    if args.tools:
        return cmd_tools(registry)
    if args.cli or args.text:
        return cmd_cli(config, router, registry, conn, args.text)
    # --gui hoặc chạy không tham số: mở giao diện đồ hoạ
    return launch_gui(config, router)


if __name__ == "__main__":
    raise SystemExit(main())
