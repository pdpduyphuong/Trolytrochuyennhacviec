"""LLM local nhúng llama.cpp qua ctypes (Windows: llama.dll, Android: libllama.so).

Không phụ thuộc Ollama — nạp thẳng thư viện chia sẻ và file GGUF:

- Windows: llama.dll cạnh các ggml-*.dll (bản build cpu-x64 của upstream).
- Android: libllama.so đóng trong APK (recipe p4a `llamacpp` đưa vào jniLibs),
  ctypes dlopen theo tên — không cần giải nén.

API dùng theo llama.h bản b13494 (đã đối chiếu examples/simple-chat.cpp):
llama_backend_init → llama_model_load_from_file → llama_init_from_model →
llama_batch_ext + llama_process + llama_sampler_sample.

Prompt dùng chat template của model (llama_chat_apply_template) và chỉ gửi
phần MỚI so với lượt trước (giữ KV cache — mẫu simple-chat).
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any

from xiaozhi.llm.base import (
    BaseLLMClient,
    ChatReply,
    LLMError,
    Message,
)

log = logging.getLogger(__name__)

LLAMA_DEFAULT_SEED = 0xFFFFFFFF
LLAMA_PROCESS_TYPE_DECODE = 1

# Tên thư viện theo nền tảng
def _lib_filename() -> str:
    if os.name == "nt":
        return "llama.dll"
    if sys.platform == "darwin":
        return "libllama.dylib"
    return "libllama.so"


# -- Struct đối chiếu llama.h (b13494) ----------------------------------------
class LlamaModelParams(ctypes.Structure):
    _fields_ = [
        ("devices", ctypes.c_void_p),
        ("tensor_buft_overrides", ctypes.c_void_p),
        ("n_gpu_layers", ctypes.c_int32),
        ("split_mode", ctypes.c_int),
        ("load_mode", ctypes.c_int),
        ("lazy_mode", ctypes.c_int),
        ("main_gpu", ctypes.c_int32),
        ("tensor_split", ctypes.c_void_p),
        ("progress_callback", ctypes.c_void_p),
        ("progress_callback_user_data", ctypes.c_void_p),
        ("kv_overrides", ctypes.c_void_p),
        ("vocab_only", ctypes.c_bool),
        ("check_tensors", ctypes.c_bool),
        ("use_extra_bufts", ctypes.c_bool),
        ("no_host", ctypes.c_bool),
        ("no_alloc", ctypes.c_bool),
        ("load_mtp", ctypes.c_bool),
    ]


class LlamaContextParams(ctypes.Structure):
    _fields_ = [
        ("n_ctx", ctypes.c_uint32),
        ("n_batch", ctypes.c_uint32),
        ("n_ubatch", ctypes.c_uint32),
        ("n_seq_max", ctypes.c_uint32),
        ("n_rs_seq", ctypes.c_uint32),
        ("n_outputs_max", ctypes.c_uint32),
        ("n_outputs_max_per_seq", ctypes.c_uint32),
        ("n_threads", ctypes.c_int32),
        ("n_threads_batch", ctypes.c_int32),
        ("ctx_type", ctypes.c_int),
        ("rope_scaling_type", ctypes.c_int),
        ("pooling_type", ctypes.c_int),
        ("attention_type", ctypes.c_int),
        ("flash_attn_type", ctypes.c_int),
        ("rope_freq_base", ctypes.c_float),
        ("rope_freq_scale", ctypes.c_float),
        ("yarn_ext_factor", ctypes.c_float),
        ("yarn_attn_factor", ctypes.c_float),
        ("yarn_beta_fast", ctypes.c_float),
        ("yarn_beta_slow", ctypes.c_float),
        ("yarn_orig_ctx", ctypes.c_uint32),
        ("cb_eval", ctypes.c_void_p),
        ("cb_eval_user_data", ctypes.c_void_p),
        ("type_k", ctypes.c_int),
        ("type_v", ctypes.c_int),
        ("moe_cache_size", ctypes.c_size_t),
        ("moe_cache_cpu_share", ctypes.c_float),
        ("abort_callback", ctypes.c_void_p),
        ("abort_callback_data", ctypes.c_void_p),
        ("embeddings", ctypes.c_bool),
        ("offload_kqv", ctypes.c_bool),
        ("no_perf", ctypes.c_bool),
        ("op_offload", ctypes.c_bool),
        ("swa_full", ctypes.c_bool),
        ("kv_unified", ctypes.c_bool),
        ("samplers", ctypes.c_void_p),
        ("n_samplers", ctypes.c_size_t),
        ("ctx_other", ctypes.c_void_p),
    ]


class LlamaSamplerChainParams(ctypes.Structure):
    _fields_ = [("no_perf", ctypes.c_bool)]


class LlamaChatMessage(ctypes.Structure):
    _fields_ = [("role", ctypes.c_char_p), ("content", ctypes.c_char_p)]


# -- Nạp thư viện (một lần / process) -----------------------------------------
lib: ctypes.CDLL | None = None
_lib: ctypes.CDLL | None = None
_lib_dir_loaded: str = ""
_backend_inited = False
_backends_loaded = False
_lib_lock = threading.Lock()

# Callback log giữ global (ctypes không giữ reference → GC sẽ crash)
_LOG_CB = None
_GGML_LOG_LEVEL_WARN = 3
_GGML_LOG_LEVEL_ERROR = 4


def _log_callback(level: int, text: ctypes.c_char_p, _user: ctypes.c_void_p) -> None:
    """Chỉ đẩy log WARN/ERROR của llama.cpp vào logging — INFO rất ồn (dump metadata)."""
    if level >= _GGML_LOG_LEVEL_WARN:
        msg = (text or b"").decode("utf-8", errors="replace").strip()
        # bỏ rác tiến trình dạng ".", "\r 45%"...
        if msg and msg.strip(".%\r\n\t "):
            log.warning("llama.cpp: %s", msg)


def find_lib_dir(cfg: dict[str, Any] | None = None) -> Path | None:
    """Tìm thư mục chứa llama.dll/libllama.so (Android: None = dlopen theo tên)."""
    cfg = cfg or {}
    if sys.platform == "android":
        return None  # .so nằm trong APK, dlopen("libllama.so") là đủ
    name = _lib_filename()
    candidates: list[Path] = []
    if str(cfg.get("lib_dir") or "").strip():
        candidates.append(Path(str(cfg["lib_dir"])).expanduser())
    if str(cfg.get("model") or "").strip():
        candidates.append(Path(str(cfg["model"])).expanduser().parent)
    candidates.append(Path(sys.executable).parent)  # bản PyInstaller
    candidates.append(Path(__file__).resolve().parent)  # dev (bỏ .so cạnh code)
    candidates.append(Path.cwd())
    for d in candidates:
        try:
            if (d / name).is_file():
                return d
        except OSError:
            continue
    return None


def load_library(cfg: dict[str, Any] | None = None) -> ctypes.CDLL:
    """Nạp llama lib (cache theo process). Ném LLMError nếu thiếu file."""
    global _lib, _lib_dir_loaded, _backend_inited, _backends_loaded, _LOG_CB
    with _lib_lock:
        if _lib is not None:
            return _lib
        name = _lib_filename()
        if sys.platform == "android":
            try:
                lib = ctypes.CDLL(name, mode=getattr(ctypes, "RTLD_GLOBAL", 0))
            except OSError as exc:
                raise LLMError(f"Không nạp được {name}: {exc}") from exc
        else:
            lib_dir = find_lib_dir(cfg)
            if lib_dir is None:
                raise LLMError(
                    f"Không thấy {name} — đặt cạnh file chương trình hoặc cấu hình lib_dir"
                )
            if os.name == "nt" and hasattr(os, "add_dll_directory"):
                # cho phép nạp ggml-base.dll/llama-common.dll cùng thư mục
                try:
                    os.add_dll_directory(str(lib_dir))
                except OSError:
                    pass
            try:
                lib = ctypes.CDLL(str(lib_dir / name))
            except OSError as exc:
                raise LLMError(f"Không nạp được {lib_dir / name}: {exc}") from exc
            _lib_dir_loaded = str(lib_dir)
        _bind(lib)
        if not _backend_inited:
            # log_set NGAY sau khi bind (nếu không, ggml in thẳng ra stderr)
            _LOG_CB = ctypes.CFUNCTYPE(
                None, ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p
            )(_log_callback)
            lib.llama_log_set(_LOG_CB, None)
            lib.llama_backend_init()
            _backend_inited = True
        _load_backends(cfg)
        _lib = lib  # chỉ cache SAU khi backend nạp OK — lỗi → lần sau load lại thử
        return _lib


def _load_backends(cfg: dict[str, Any]) -> None:
    """llama.cpp b13494 KHÔNG tự nạp backend CPU — phải gọi
    ggml_backend_load_all[_from_path] từ ggml-base trước khi load model."""
    global _backends_loaded
    if _backends_loaded:
        return
    try:
        if sys.platform == "android":
            # GD 17: symbol song o libggml.so (da verify tren DLL Windows + ELF
            # dynsym .so trong APK run14) — libggml-base.so KHONG co; thu theo thu tu.
            last_err: Exception | None = None
            fn = None
            for ggml_name in ("libggml.so", "libggml-base.so"):
                try:
                    ggml = ctypes.CDLL(ggml_name, mode=getattr(ctypes, "RTLD_GLOBAL", 0))
                except OSError as exc:
                    last_err = exc
                    continue
                try:
                    fn = getattr(ggml, "ggml_backend_load_all")
                except AttributeError as exc:
                    last_err = exc
                    continue
                break
            if fn is None:
                raise LLMError(f"Không nạp được backend CPU của llama.cpp: {last_err}")
            fn.argtypes = []
            fn.restype = None
            fn()
        else:
            lib_dir = find_lib_dir(cfg) or Path(_lib_dir_loaded)
            if os.name == "nt":
                ggml_names = ("ggml-base.dll", "ggml.dll")
            elif sys.platform == "darwin":
                ggml_names = ("libggml-base.dylib", "libggml.dylib")
            else:
                ggml_names = ("libggml-base.so", "libggml.so")
            fn = None
            arg_path = False
            last_err: Exception | None = None
            for ggml_name in ggml_names:
                try:
                    ggml = ctypes.CDLL(str(lib_dir / ggml_name))
                except OSError as exc:
                    last_err = exc
                    continue
                for sym in ("ggml_backend_load_all_from_path", "ggml_backend_load_all"):
                    try:
                        fn = getattr(ggml, sym)
                    except AttributeError:
                        continue
                    arg_path = sym.endswith("_path")
                    break
                if fn:
                    break
            if fn is None:
                raise LLMError(f"Không nạp được backend CPU của llama.cpp: {last_err}")
            if arg_path:
                fn.argtypes = [ctypes.c_char_p]
                fn.restype = None
                fn(str(lib_dir).encode("utf-8"))
            else:
                fn.argtypes = []
                fn.restype = None
                fn()
    except (OSError, AttributeError) as exc:
        raise LLMError(f"Không nạp được backend CPU của llama.cpp: {exc}") from exc
    _backends_loaded = True


def _bind(lib: ctypes.CDLL) -> None:
    """Khai báo argtypes/restype — thiếu bước này struct by-value sẽ sai."""
    P = ctypes.c_void_p
    B = ctypes.c_bool
    I32 = ctypes.c_int32
    F = ctypes.c_float

    lib.llama_backend_init.argtypes = []
    lib.llama_backend_init.restype = None
    lib.llama_backend_free.argtypes = []
    lib.llama_backend_free.restype = None
    lib.llama_log_set.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    lib.llama_log_set.restype = None

    lib.llama_model_default_params.argtypes = []
    lib.llama_model_default_params.restype = LlamaModelParams
    lib.llama_context_default_params.argtypes = []
    lib.llama_context_default_params.restype = LlamaContextParams
    lib.llama_sampler_chain_default_params.argtypes = []
    lib.llama_sampler_chain_default_params.restype = LlamaSamplerChainParams

    lib.llama_model_load_from_file.argtypes = [ctypes.c_char_p, LlamaModelParams]
    lib.llama_model_load_from_file.restype = P
    lib.llama_model_free.argtypes = [P]
    lib.llama_model_free.restype = None
    lib.llama_init_from_model.argtypes = [P, LlamaContextParams]
    lib.llama_init_from_model.restype = P
    lib.llama_free.argtypes = [P]
    lib.llama_free.restype = None
    lib.llama_n_ctx.argtypes = [P]
    lib.llama_n_ctx.restype = ctypes.c_uint32

    lib.llama_model_get_vocab.argtypes = [P]
    lib.llama_model_get_vocab.restype = P
    lib.llama_model_chat_template.argtypes = [P, ctypes.c_char_p]
    lib.llama_model_chat_template.restype = ctypes.c_char_p
    lib.llama_vocab_is_eog.argtypes = [P, I32]
    lib.llama_vocab_is_eog.restype = B

    lib.llama_get_memory.argtypes = [P]
    lib.llama_get_memory.restype = P
    lib.llama_memory_seq_pos_max.argtypes = [P, I32]
    lib.llama_memory_seq_pos_max.restype = I32

    lib.llama_tokenize.argtypes = [
        P, ctypes.c_char_p, I32, ctypes.POINTER(I32), I32, B, B
    ]
    lib.llama_tokenize.restype = I32
    lib.llama_token_to_piece.argtypes = [P, I32, ctypes.c_char_p, I32, I32, B]
    lib.llama_token_to_piece.restype = I32

    lib.llama_chat_apply_template.argtypes = [
        ctypes.c_char_p, ctypes.POINTER(LlamaChatMessage),
        ctypes.c_size_t, B, ctypes.c_char_p, I32,
    ]
    lib.llama_chat_apply_template.restype = I32

    lib.llama_batch_ext_init.argtypes = [P]
    lib.llama_batch_ext_init.restype = P
    lib.llama_batch_ext_free.argtypes = [P]
    lib.llama_batch_ext_free.restype = None
    lib.llama_batch_ext_clear.argtypes = [P]
    lib.llama_batch_ext_clear.restype = None
    lib.llama_batch_ext_add_token.argtypes = [P, I32, I32]
    lib.llama_batch_ext_add_token.restype = I32
    lib.llama_batch_ext_set_pos.argtypes = [P, I32, ctypes.POINTER(I32)]
    lib.llama_batch_ext_set_pos.restype = B
    lib.llama_batch_ext_set_output_logits.argtypes = [P, I32, B]
    lib.llama_batch_ext_set_output_logits.restype = B
    lib.llama_process.argtypes = [P, ctypes.c_int, P]
    lib.llama_process.restype = I32

    lib.llama_sampler_chain_init.argtypes = [LlamaSamplerChainParams]
    lib.llama_sampler_chain_init.restype = P
    lib.llama_sampler_chain_add.argtypes = [P, P]
    lib.llama_sampler_chain_add.restype = None
    lib.llama_sampler_init_greedy.argtypes = []
    lib.llama_sampler_init_greedy.restype = P
    lib.llama_sampler_init_temp.argtypes = [F]
    lib.llama_sampler_init_temp.restype = P
    lib.llama_sampler_init_min_p.argtypes = [F, ctypes.c_size_t]
    lib.llama_sampler_init_min_p.restype = P
    lib.llama_sampler_init_dist.argtypes = [ctypes.c_uint32]
    lib.llama_sampler_init_dist.restype = P
    lib.llama_sampler_sample.argtypes = [P, P, I32]
    lib.llama_sampler_sample.restype = I32
    lib.llama_sampler_free.argtypes = [P]
    lib.llama_sampler_free.restype = None


# -- Client --------------------------------------------------------------------
class LlamaCppClient(BaseLLMClient):
    """Chat local qua llama.cpp (cfg: lib_dir, model, n_ctx, n_threads,
    temperature, max_tokens)."""

    name = "llamacpp"

    def __init__(self, cfg: dict[str, Any] | None = None):
        cfg = cfg or {}
        self.cfg = dict(cfg)
        self.model_path = str(cfg.get("model") or "").strip()
        self.n_ctx = int(cfg.get("n_ctx") or 4096)
        self.n_batch = int(cfg.get("n_batch") or self.n_ctx)
        cpu = os.cpu_count() or 2
        self.n_threads = int(cfg.get("n_threads") or min(4, max(1, cpu)))
        self.temperature = float(cfg.get("temperature", 0.7))
        self.max_tokens = int(cfg.get("max_tokens") or 512)
        # Qwen3 (và nhiều model khác) mặc định "suy nghĩ" → lộ reasoning ra câu
        # trả lời và tốn token. "/no_think" là lệnh model đã huấn luyện (đã test thật).
        self.no_think = bool(cfg.get("no_think", True))

        self._lock = threading.Lock()
        self._model: Any = None
        self._vocab: Any = None
        self._ctx: Any = None
        self._batch: Any = None
        self._smpl: Any = None
        self._ctx_params: LlamaContextParams | None = None
        self._prev: bytes = b""  # prompt đã đưa vào KV cache (add_ass=False)

    # -- Vòng đời -----------------------------------------------------------
    def _ensure_loaded(self) -> None:
        if self._ctx is not None:
            return
        if not self.model_path:
            raise LLMError("Chưa cấu hình file model GGUF cho llama.cpp")
        model_file = Path(self.model_path).expanduser()
        if not model_file.is_file():
            raise LLMError(f"Không thấy file model local: {model_file}")

        lib = load_library(self.cfg)
        mp = lib.llama_model_default_params()
        mp.n_gpu_layers = 0  # CPU (bản android-arm64 là cpu build)
        model = lib.llama_model_load_from_file(str(model_file).encode("utf-8"), mp)
        if not model:
            raise LLMError(f"llama.cpp không nạp được model: {model_file.name}")

        cp = lib.llama_context_default_params()
        cp.n_ctx = self.n_ctx
        cp.n_batch = self.n_batch
        cp.n_threads = self.n_threads
        cp.n_threads_batch = self.n_threads
        ctx = lib.llama_init_from_model(model, cp)
        if not ctx:
            lib.llama_model_free(model)
            raise LLMError("llama.cpp không tạo được context (RAM không đủ?)")

        self._model = model
        self._ctx_params = cp
        self._vocab = lib.llama_model_get_vocab(model)
        self._ctx = ctx
        self._batch = lib.llama_batch_ext_init(ctx)

        sparams = lib.llama_sampler_chain_default_params()
        smpl = lib.llama_sampler_chain_init(sparams)
        if self.temperature > 0:
            lib.llama_sampler_chain_add(smpl, lib.llama_sampler_init_min_p(0.05, 1))
            lib.llama_sampler_chain_add(smpl, lib.llama_sampler_init_temp(self.temperature))
            lib.llama_sampler_chain_add(smpl, lib.llama_sampler_init_dist(LLAMA_DEFAULT_SEED))
        else:
            lib.llama_sampler_chain_add(smpl, lib.llama_sampler_init_greedy())
        self._smpl = smpl
        log.info("llamacpp: đã nạp %s (n_ctx=%d)", model_file.name, self.n_ctx)

    def _reset_context(self) -> None:
        """Tạo lại context (mất KV cache) — dùng khi tràn context / prompt lệch."""
        lib = load_library(self.cfg)
        lib.llama_batch_ext_free(self._batch)
        lib.llama_free(self._ctx)
        ctx = lib.llama_init_from_model(self._model, self._ctx_params)
        if not ctx:
            raise LLMError("llama.cpp không tạo lại được context")
        self._ctx = ctx
        self._batch = lib.llama_batch_ext_init(ctx)
        self._prev = b""

    def close(self) -> None:
        with self._lock:
            if self._ctx is None:
                return
            lib = load_library(self.cfg)
            lib.llama_batch_ext_free(self._batch)
            lib.llama_sampler_free(self._smpl)
            lib.llama_free(self._ctx)
            lib.llama_model_free(self._model)
            self._ctx = self._model = self._batch = self._smpl = None

    # -- Prompt / tokenize ----------------------------------------------------
    def _format(self, msgs: list[tuple[str, str]], add_ass: bool) -> bytes:
        """Gắn chat template của model. msgs = [(role, content)]."""
        lib = load_library(self.cfg)
        tmpl = lib.llama_model_chat_template(self._model, None)
        if not tmpl:
            raise LLMError("Model GGUF không có chat template")
        arr = (LlamaChatMessage * len(msgs))(
            *[LlamaChatMessage(r.encode(), c.encode()) for r, c in msgs]
        )
        size = 4096
        for _ in range(3):
            buf = ctypes.create_string_buffer(size)
            n = lib.llama_chat_apply_template(tmpl, arr, len(msgs), add_ass, buf, size)
            if n < 0:
                raise LLMError("llama_chat_apply_template lỗi (template không hỗ trợ?)")
            if n <= size:
                return buf.raw[:n]
            size = n  # buffer nhỏ → cấp lại rồi áp dụng lần nữa
        raise LLMError("Không tạo được prompt từ chat template")

    def _tokenize(self, text: bytes, add_special: bool) -> list[int]:
        lib = load_library(self.cfg)
        need = lib.llama_tokenize(
            self._vocab, text, len(text), None, 0, add_special, True
        )
        if need > 0:
            raise LLMError("Không tokenize được prompt")
        n = -need
        if n == 0:
            return []
        buf = (ctypes.c_int32 * n)()
        got = lib.llama_tokenize(self._vocab, text, len(text), buf, n, add_special, True)
        if got < 0:
            raise LLMError("Không tokenize được prompt (buffer thiếu)")
        return list(buf[:got])

    def _piece(self, token: int) -> str:
        lib = load_library(self.cfg)
        size = 256
        for _ in range(3):
            buf = ctypes.create_string_buffer(size)
            n = lib.llama_token_to_piece(self._vocab, token, buf, size, 0, True)
            if n >= 0:
                return buf.raw[:n].decode("utf-8", errors="replace")
            size = -n  # buffer nhỏ
        return ""

    def _ctx_used(self) -> int:
        lib = load_library(self.cfg)
        mem = lib.llama_get_memory(self._ctx)
        return lib.llama_memory_seq_pos_max(mem, 0) + 1  # rỗng -> 0

    # -- Chat -----------------------------------------------------------------
    def chat(self, messages: list[Message], tools: list[Any] | None = None) -> ChatReply:
        # tools: LlamaCppClient không gọi function calling thật — router bọc
        # PromptToolsClient (prompt JSON) nên ở đây tools luôn None.
        msgs = _normalize(messages)
        if not msgs:
            raise LLMError("Không có tin nhắn nào để gửi")
        if self.no_think:
            # "/no_think" phát huy effect tốt nhất ở TIN NHẮN USER CUỐI (mỗi lượt)
            for i in range(len(msgs) - 1, -1, -1):
                if msgs[i][0] == "user":
                    msgs[i] = ("user", msgs[i][1] + " /no_think")
                    break
            else:
                msgs.insert(0, ("system", "/no_think"))

        with self._lock:
            self._ensure_loaded()

            full = self._format(msgs, add_ass=True)
            if self._prev and not full.startswith(self._prev):
                # prompt không còn khớp KV cache (tin nhắn bị sửa/ template đổi)
                self._reset_context()
            prompt = full[len(self._prev):] if self._prev else full

            try:
                # prompt = phần mới (dùng KV cache cũ); full = dự phòng khi tràn
                reply = self._generate(prompt, full)
            except LLMError:
                raise
            except Exception as exc:  # pragma: no cover - phòng hụt ctypes
                raise LLMError(f"llama.cpp lỗi khi sinh nội dung: {exc}") from exc

            # ghi nhận prefix cho lượt sau
            try:
                msgs2 = msgs + [("assistant", reply)]
                self._prev = self._format(msgs2, add_ass=False)
            except LLMError:
                self._prev = b""
            return ChatReply(text=reply)

    def _generate(self, prompt: bytes, full: bytes | None = None) -> str:
        lib = load_library(self.cfg)
        is_first = self._ctx_used() == 0
        tokens = self._tokenize(prompt, add_special=is_first)
        if not tokens:
            raise LLMError("Prompt rỗng sau tokenize")

        def fits(ts: list[int]) -> bool:
            return self._ctx_used() + len(ts) <= self.n_ctx

        if not fits(tokens):
            # tràn: tạo lại context rồi gửi TOÀN BỘ prompt (full) chứ không delta
            self._reset_context()
            tokens = self._tokenize(full if full is not None else prompt, add_special=True)
            if not tokens or not fits(tokens):
                raise LLMError(
                    f"Lịch sử trò chuyện quá dài cho model local (>{self.n_ctx} token) "
                    "— hãy bắt đầu cuộc trò chuyện mới."
                )

        out: list[str] = []
        n_gen = 0
        while n_gen < self.max_tokens:
            pos0 = self._ctx_used()
            lib.llama_batch_ext_clear(self._batch)
            for i, t in enumerate(tokens):
                idx = lib.llama_batch_ext_add_token(self._batch, 0, t)
                if idx < 0:
                    raise LLMError(f"Batch đầy (llama_batch_ext_add_token={idx})")
                pos = ctypes.c_int32(pos0 + i)
                lib.llama_batch_ext_set_pos(self._batch, idx, ctypes.byref(pos))
            lib.llama_batch_ext_set_output_logits(self._batch, len(tokens) - 1, True)

            ret = lib.llama_process(self._ctx, LLAMA_PROCESS_TYPE_DECODE, self._batch)
            if ret != 0:
                raise LLMError(f"llama_process lỗi {ret} (decode thất bại)")

            tok = lib.llama_sampler_sample(self._smpl, self._ctx, -1)
            if lib.llama_vocab_is_eog(self._vocab, tok):
                break
            out.append(self._piece(tok))
            n_gen += 1
            tokens = [tok]
            if self._ctx_used() >= self.n_ctx:
                break
        return _strip_think("".join(out)).strip()

    # -- Kiểm tra -------------------------------------------------------------
    def ping(self) -> tuple[bool, str]:
        """Kiểm tra nhanh (không nạp model — nạp mất vài giây): file lib + GGUF."""
        try:
            if not self.model_path:
                return False, "chưa cấu hình file model GGUF"
            if not Path(self.model_path).expanduser().is_file():
                return False, f"không thấy file model: {self.model_path}"
            if sys.platform != "android" and find_lib_dir(self.cfg) is None:
                return False, f"thiếu {_lib_filename()} (chưa cài bản local?)"
            return True, f"OK (model {Path(self.model_path).name}, chưa nạp RAM)"
        except Exception as exc:  # pragma: no cover
            return False, str(exc)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<LlamaCppClient model={self.model_path!r}>"


def _strip_think(text: str) -> str:
    """Cắt phần suy nghĩ (thought) của Qwen3 — chỉ giữ câu trả lời cuối."""
    for open_tag, close_tag in (
        ("<think>", "</think>"),
        ("<think>", "</｜end▁of▁think｜>"),
    ):
        if open_tag in text:
            text = text.split(open_tag)[-1]
        if close_tag in text:
            text = text.split(close_tag)[-1]
    return text.strip()


def _normalize(messages: list[Message]) -> list[tuple[str, str]]:
    """Chuyển messages OpenAI-style -> [(role, content)] cho chat template.

    - content dạng list [{type:text,...}] -> gộp text
    - role "tool" -> "user" có tiền tố (template llama.cpp không nhận role tool)
    - assistant rỗng (chỉ có tool_calls) -> bỏ qua
    """
    out: list[tuple[str, str]] = []
    for m in messages:
        role = str(m.get("role") or "").strip().lower()
        content = m.get("content")
        if isinstance(content, list):
            parts = [
                p.get("text", "")
                for p in content
                if isinstance(p, dict) and p.get("type") in (None, "text")
            ]
            content = "\n".join(p for p in parts if p)
        text = str(content or "").strip()
        if role == "tool":
            name = str(m.get("name") or "")
            label = f"[Kết quả công cụ {name}] " if name else "[Kết quả công cụ] "
            out.append(("user", label + text))
            continue
        if role in ("system", "user", "assistant") and text:
            out.append((role, text))
    return out
