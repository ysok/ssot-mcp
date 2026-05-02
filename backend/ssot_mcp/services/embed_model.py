"""Shared SentenceTransformer cache; use ``sentence_transformer_encode()`` for thread-safe encode."""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

EMBED_MODEL_NAME = "BAAI/bge-small-en-v1.5"
_DEFAULT_EMBED_BATCH_SIZE = 64

_logger = logging.getLogger(__name__)

_model = None
_model_init_lock = threading.Lock()
_encode_lock = threading.Lock()


def get_embed_batch_size() -> int:
    """Encode batch size; lower if GPU OOM during ``model.encode`` (env ``SSOT_MCP_EMBED_BATCH_SIZE``)."""
    raw = (os.environ.get("SSOT_MCP_EMBED_BATCH_SIZE") or "").strip()
    if not raw:
        return _DEFAULT_EMBED_BATCH_SIZE
    try:
        return max(1, min(int(raw), 2048))
    except ValueError:
        return _DEFAULT_EMBED_BATCH_SIZE


def is_likely_cuda_oom_error(exc: BaseException) -> bool:
    """True for CUDA / accelerator OOM (load or encode); used for fallback and retries."""
    import torch

    for attr in ("OutOfMemoryError", "CudaOutOfMemoryError"):
        typ = getattr(torch, attr, None)
        if typ is not None and isinstance(exc, typ):
            return True
    cud = getattr(torch, "cuda", None)
    if cud is not None:
        coom = getattr(cud, "OutOfMemoryError", None)
        if coom is not None and isinstance(exc, coom):
            return True
    if "outofmemory" in type(exc).__name__.lower():
        return True
    low = str(exc).lower()
    if "out of memory" in low or "outofmemory" in low.replace(" ", ""):
        return True
    if "cuda" in str(exc).lower() and "memory" in str(exc).lower():
        if "allocation" in str(exc).lower() or "oom" in str(exc).lower():
            return True
    return False


def _cuda_oom_fallback_to_cpu_enabled() -> bool:
    v = (os.environ.get("SSOT_MCP_EMBED_CUDA_OOM_FALLBACK") or "1").strip().lower()
    return v not in ("0", "false", "no", "off")


def _embed_encode_parallel_allowed() -> bool:
    """If true, do not take the encode lock (caller guarantees single-threaded encode)."""
    v = (os.environ.get("SSOT_MCP_EMBED_ENCODE_PARALLEL") or "").strip().lower()
    return v in ("1", "true", "yes", "on")


def sentence_transformer_encode(model: Any, sentences: Any, **encode_kwargs: Any) -> Any:
    """
    Thread-safe ``model.encode`` for the shared singleton.

    Overlapping GPU forwards from multiple threads can corrupt CUDA state or OOM; this serializes
    them. Ingest (Prefect) is usually single-threaded per process; the API can hit this concurrently.
    Set ``SSOT_MCP_EMBED_ENCODE_PARALLEL=1`` only if you know all callers are serialized elsewhere.
    """
    import torch

    def _forward() -> Any:
        return model.encode(sentences, **encode_kwargs)

    if _embed_encode_parallel_allowed():
        with torch.inference_mode():
            return _forward()
    with _encode_lock:
        with torch.inference_mode():
            return _forward()


def describe_torch_embedding_environment() -> str:
    """Lightweight diagnostics (no model download). Safe to call from Prefect tasks."""
    import torch

    cuda_built = torch.version.cuda is not None
    avail = torch.cuda.is_available()
    parts = [
        f"torch={torch.__version__}",
        f"cuda_built_in_wheel={cuda_built}",
        f"cuda_available={avail}",
    ]
    if avail:
        parts.append(f"device0={torch.cuda.get_device_name(0)!r}")
    elif cuda_built:
        # CUDA-enabled wheel but driver/device not visible (common in containers).
        cvd = os.environ.get("CUDA_VISIBLE_DEVICES")
        parts.append(f"CUDA_VISIBLE_DEVICES={cvd!r}")
        try:
            parts.append(f"cuda_device_count={torch.cuda.device_count()}")
        except Exception as exc:  # noqa: BLE001
            parts.append(f"cuda_device_count_err={type(exc).__name__}")
        parts.append(
            "hint=no GPU visible to this process (pass GPU into the worker container, "
            "nvidia-container-toolkit / CDI, or unset empty CUDA_VISIBLE_DEVICES); "
            "not a CPU-only torch wheel"
        )
    else:
        parts.append(
            "hint=torch wheel has no CUDA (pip default is often CPU-only); "
            "install a +cu* wheel; see README GPU / SSOT_MCP_TORCH_DEVICE"
        )
    return " | ".join(parts)


def _resolve_torch_device() -> str:
    """
    Pick SentenceTransformer device.

    SSOT_MCP_TORCH_DEVICE: ``auto`` (default), ``cuda``, or ``cpu``.
    ``cuda`` falls back to CPU with a warning if this PyTorch build has no CUDA or no GPU.
    """
    raw = (os.environ.get("SSOT_MCP_TORCH_DEVICE") or "auto").strip().lower()
    import torch

    if raw == "cpu":
        return "cpu"
    if raw == "cuda":
        if torch.cuda.is_available():
            return "cuda"
        _logger.warning(
            "SSOT_MCP_TORCH_DEVICE=cuda but torch.cuda.is_available() is False; using CPU. "
            f"{describe_torch_embedding_environment()}"
        )
        return "cpu"
    # auto
    return "cuda" if torch.cuda.is_available() else "cpu"


def _load_sentence_transformer_on_device(device: str):
    import torch
    from sentence_transformers import SentenceTransformer

    if device == "cuda":
        try:
            torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass
    t0 = time.perf_counter()
    model = SentenceTransformer(EMBED_MODEL_NAME, device=device)
    try:
        model.eval()
    except Exception:  # noqa: BLE001
        pass
    elapsed = time.perf_counter() - t0
    dev = getattr(model, "device", device)
    _logger.info(
        f"SentenceTransformer loaded model={EMBED_MODEL_NAME} device={dev} load_s={elapsed:.2f} "
        f"env={describe_torch_embedding_environment()}"
    )
    return model


def get_sentence_transformer():
    global _model
    if _model is not None:
        return _model

    with _model_init_lock:
        if _model is not None:
            return _model

        import torch

        # Under many concurrent Prefect runs, default intra-op thread pools can hit cgroup EAGAIN.
        try:
            torch.set_num_threads(
                int(os.environ.get("TORCH_NUM_THREADS", os.environ.get("OMP_NUM_THREADS", "1")))
            )
            torch.set_num_interop_threads(int(os.environ.get("TORCH_NUM_INTEROP_THREADS", "1")))
        except RuntimeError:
            pass

        device = _resolve_torch_device()
        if device != "cuda":
            _model = _load_sentence_transformer_on_device(device)
            return _model

        try:
            _model = _load_sentence_transformer_on_device("cuda")
        except Exception as exc:  # noqa: BLE001
            if not (_cuda_oom_fallback_to_cpu_enabled() and is_likely_cuda_oom_error(exc)):
                raise
            _logger.warning(
                f"SentenceTransformer failed to load on CUDA (treating as OOM); retrying on CPU. err={exc}"
            )
            try:
                torch.cuda.empty_cache()
            except Exception:  # noqa: BLE001
                pass
            _model = _load_sentence_transformer_on_device("cpu")
        return _model


def log_encode_timing(
    text_count: int,
    model: Any,
    seconds: float,
    batch_size: int | None = None,
    *,
    logger: logging.Logger | None = None,
) -> None:
    """Log one line after embedding.encode (helps separate GPU vs Chroma slowness)."""
    dev = getattr(model, "device", "?")
    bs = batch_size if batch_size is not None else get_embed_batch_size()
    emit = logger or _logger
    emit.info(
        f"embedding encode done texts={text_count} device={dev} batch_size={bs} wall_s={seconds:.2f}"
    )


def reset_sentence_transformer_cache() -> None:
    global _model
    _model = None  # type: ignore[assignment]
