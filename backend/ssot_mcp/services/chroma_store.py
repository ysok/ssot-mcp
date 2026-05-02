from __future__ import annotations

import json
import logging
import os
import random
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, TypeVar

import chromadb
from chromadb.config import Settings as ChromaSettings
from tenacity import (
    Retrying,
    RetryCallState,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from ssot_mcp.paths import chroma_path_default, collection_name
from ssot_mcp.services.embed_model import (
    get_embed_batch_size,
    get_sentence_transformer,
    is_likely_cuda_oom_error,
    log_encode_timing,
    sentence_transformer_encode,
)

T = TypeVar("T")
_logger = logging.getLogger(__name__)

# Chroma rust bindings cap upsert batch (~5461); stay well under for version drift.
_CHROMA_UPSERT_BATCH = max(1, int(os.environ.get("CHROMA_UPSERT_BATCH", "4000")))

_chroma_init_thread_lock = threading.Lock()


def is_chroma_sqlite_lock_error(exc: BaseException) -> bool:
    """True when Chroma's embedded SQLite reports busy/locked (multi-process same CHROMA_PATH)."""
    try:
        import sqlite3

        if isinstance(exc, sqlite3.OperationalError):
            low = str(exc).lower()
            return "locked" in low or "busy" in low
    except Exception:  # noqa: BLE001
        pass
    low = str(exc).lower()
    if "database is locked" in low:
        return True
    if "(code: 5)" in str(exc) and "database" in low:
        return True
    return False


def _chroma_before_sleep(logger: logging.Logger, what: str):
    def _log(retry_state: RetryCallState) -> None:
        n = retry_state.attempt_number
        if n != 1 and n % 10 != 0:
            return
        exc = retry_state.outcome.exception() if retry_state.outcome and retry_state.outcome.failed else None
        en = type(exc).__name__ if exc else "?"
        logger.warning(f"{what}: sqlite busy/locked ({en}); attempt {n}")

    return _log


def chromadb_call_with_retry(
    fn: Callable[[], T],
    *,
    logger: logging.Logger | None = None,
    what: str = "chroma",
) -> T:
    """Run a zero-arg Chroma/SQLite call; retry on transient ``database is locked`` / busy."""
    retries = max(1, int(os.environ.get("SSOT_MCP_CHROMA_LOCK_RETRIES", "30")))
    base = float(os.environ.get("SSOT_MCP_CHROMA_LOCK_SLEEP_SEC", "0.08"))
    emit = logger or _logger
    r = Retrying(
        stop=stop_after_attempt(retries),
        wait=wait_exponential(multiplier=base, exp_base=2, min=base, max=2.5),
        retry=retry_if_exception(is_chroma_sqlite_lock_error),
        before_sleep=_chroma_before_sleep(emit, what),
        reraise=True,
    )
    return r(fn)


@contextmanager
def _chroma_dir_init_lock(chroma_dir: Path):
    """Serialize ``PersistentClient`` startup across processes (fcntl; no-op on Windows)."""
    if sys.platform == "win32":
        yield
        return
    import fcntl

    lock_path = chroma_dir / ".ssot_mcp_chroma_init.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    timeout = float(os.environ.get("SSOT_MCP_CHROMA_INIT_LOCK_TIMEOUT_SEC", "180"))
    with open(lock_path, "a+b") as lock_f:
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            try:
                fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.05 + random.random() * 0.05)
        else:
            raise TimeoutError(
                f"Chroma init lock wait exceeded {timeout}s ({lock_path}). "
                "Another process may be stuck opening CHROMA_PATH; try lower WORKFLOW_CONCURRENCY "
                "or SSOT_MCP_EMBED_CONCURRENCY_SLOTS=1."
            )
        try:
            yield
        finally:
            try:
                fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass


def estimate_embed_wall_seconds(num_texts: int, total_text_chars: int) -> float:
    """Ballpark seconds for model load + encode + Chroma upsert after the manifest is parsed.

    Used for log lines only (not scheduling). Throughput varies with GPU, batch size, and
    model; tune with ``SSOT_MCP_EMBED_ESTIMATE_MODEL_LOAD_SEC``,
    ``SSOT_MCP_EMBED_ESTIMATE_CHUNKS_PER_SEC``, ``SSOT_MCP_EMBED_ESTIMATE_UPSERT_CHUNKS_PER_SEC``.
    """
    if num_texts <= 0:
        return 0.0
    load = float(os.environ.get("SSOT_MCP_EMBED_ESTIMATE_MODEL_LOAD_SEC", "35"))
    enc_cps = float(os.environ.get("SSOT_MCP_EMBED_ESTIMATE_CHUNKS_PER_SEC", "25"))
    up_cps = float(os.environ.get("SSOT_MCP_EMBED_ESTIMATE_UPSERT_CHUNKS_PER_SEC", "8000"))
    enc_cps = max(0.5, enc_cps)
    up_cps = max(100.0, up_cps)
    encode_s = num_texts / enc_cps
    upsert_s = num_texts / up_cps
    avg = total_text_chars / num_texts
    # Longer average chunks → fewer effective batches per GPU step → nudge encode time up.
    if avg > 6000:
        encode_s *= 1.0 + min(2.0, (avg - 6000) / 12000.0)
    total = load + encode_s + upsert_s
    return max(8.0, total)


def estimate_embed_from_manifest_bytes(manifest_bytes: int) -> float:
    """Order-of-magnitude ETA *before* parsing JSON (log hint only).

    Uses ``SSOT_MCP_EMBED_ESTIMATE_BYTES_PER_CHUNK`` (default 1400): manifest file bytes /
    that value ≈ chunk count. Total chars approximated as ``bytes * 0.72`` (JSON keys + text).
    """
    if manifest_bytes <= 0:
        return 0.0
    bpc = float(os.environ.get("SSOT_MCP_EMBED_ESTIMATE_BYTES_PER_CHUNK", "1400"))
    bpc = max(400.0, bpc)
    approx_n = max(1, int(manifest_bytes / bpc))
    approx_chars = int(manifest_bytes * 0.72)
    return estimate_embed_wall_seconds(approx_n, approx_chars)


_client_singleton: Any = None
_client_path: str | None = None


def get_chroma_client() -> Any:
    """Persistent Chroma client; directory is created if missing.

    ``PersistentClient`` uses SQLite under the same ``CHROMA_PATH``. Multiple Prefect worker
    subprocesses opening it at once causes ``database is locked``; we take a short cross-process
    flock during construction and retry on transient SQLite errors (see ``chromadb_call_with_retry``).
    """
    global _client_singleton, _client_path
    path = os.environ.get("CHROMA_PATH", str(chroma_path_default()))
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    path_resolved = str(p.resolve())

    with _chroma_init_thread_lock:
        if _client_path is not None and _client_path != path_resolved:
            _client_singleton = None
        if _client_singleton is not None and _client_path == path_resolved:
            return _client_singleton

        def _make_client() -> Any:
            return chromadb.PersistentClient(
                path=path_resolved,
                settings=ChromaSettings(anonymized_telemetry=False),
            )

        with _chroma_dir_init_lock(p):
            if _client_singleton is not None and _client_path == path_resolved:
                return _client_singleton
            client = chromadb_call_with_retry(
                _make_client,
                logger=_logger,
                what="Chroma PersistentClient",
            )
        _client_singleton = client
        _client_path = path_resolved
        return _client_singleton


def reset_chroma_client_cache() -> None:
    global _client_singleton, _client_path
    _client_singleton = None
    _client_path = None


def _encode_texts_resilient(
    model: Any,
    texts: list[str],
    *,
    log: logging.Logger | None = None,
    emit_encode_done_line: bool = True,
) -> Any:
    """Run ``model.encode``; on CUDA OOM, halve batch until 1."""
    emit = log or _logger
    batch = get_embed_batch_size()
    while True:
        try:
            t0 = time.perf_counter()
            embeddings = sentence_transformer_encode(
                model, texts, batch_size=batch, show_progress_bar=False
            )
            if emit_encode_done_line:
                log_encode_timing(
                    len(texts), model, time.perf_counter() - t0, batch_size=batch, logger=log
                )
            return embeddings
        except Exception as exc:
            if not is_likely_cuda_oom_error(exc) or batch <= 1:
                raise
            try:
                import torch

                torch.cuda.empty_cache()
            except Exception:  # noqa: BLE001
                pass
            prev = batch
            batch = max(1, batch // 2)
            emit.warning(f"embedding encode OOM at batch_size={prev}; retrying with batch_size={batch}")


def _concat_embedding_batches(parts: list[Any]) -> Any:
    """Concatenate slice outputs from ``model.encode`` (torch or numpy)."""
    import numpy as np
    import torch

    if not parts:
        raise ValueError("empty embedding parts")
    p0 = parts[0]
    if isinstance(p0, np.ndarray):
        return np.concatenate(parts, axis=0)
    if isinstance(p0, torch.Tensor):
        return torch.cat(parts, dim=0)
    return np.concatenate(parts, axis=0)


def _encode_texts_with_progress(
    model: Any,
    texts: list[str],
    *,
    log: logging.Logger,
    org: str,
    repo: str,
    slice_size: int,
) -> Any:
    """Encode in slices so Prefect logs show steady progress on multi-million-chunk repos."""
    n = len(texts)
    total_slices = (n + slice_size - 1) // slice_size
    log.info(
        f"chroma embed: {org}/{repo} encoding in {total_slices} slice(s), up to {slice_size} texts each "
        f"(SSOT_MCP_EMBED_ENCODE_PROGRESS_SLICE; one SentenceTransformer.encode per slice)"
    )
    parts: list[Any] = []
    t_all = time.perf_counter()
    for si, start in enumerate(range(0, n, slice_size), start=1):
        end = min(start + slice_size, n)
        chunk = texts[start:end]
        t0 = time.perf_counter()
        emb = _encode_texts_resilient(model, chunk, log=log, emit_encode_done_line=False)
        parts.append(emb)
        slice_wall = time.perf_counter() - t0
        done = end
        elapsed_all = time.perf_counter() - t_all
        rate = done / elapsed_all if elapsed_all > 1e-6 else 0.0
        remaining = n - done
        eta = remaining / rate if rate > 0 else 0.0
        pct = 100.0 * done / n
        log.info(
            f"chroma embed: {org}/{repo} encode progress slice {si}/{total_slices} "
            f"texts {start}–{end - 1} ({done}/{n} {pct:.1f}%) slice_wall={slice_wall:.1f}s "
            f"cumulative={elapsed_all:.1f}s throughput~{rate:.0f} texts/s ETA_remaining~{eta:.0f}s"
        )
    out = _concat_embedding_batches(parts)
    log_encode_timing(
        n,
        model,
        time.perf_counter() - t_all,
        batch_size=get_embed_batch_size(),
        logger=log,
    )
    return out


def reset_model_cache() -> None:
    """Test hook: release in-memory model and Chroma client handle."""
    from ssot_mcp.services.embed_model import reset_sentence_transformer_cache

    reset_sentence_transformer_cache()
    reset_chroma_client_cache()


def embed_chunks_file(
    org: str,
    repo: str,
    chunks_path: Path,
    *,
    git_provider: str = "github",
    run_logger: logging.Logger | None = None,
) -> int:
    """Embed JSONL chunk manifest into Chroma.

    Pass ``run_logger`` (e.g. Prefect ``get_run_logger()``) so progress and ETA lines appear
    in the task run UI; otherwise messages go to the standard ``ssot_mcp.services.chroma_store`` logger.
    """
    log = run_logger or _logger
    if not chunks_path.is_file():
        raise FileNotFoundError(str(chunks_path))
    try:
        mf_sz = chunks_path.stat().st_size
    except OSError:
        mf_sz = -1
    if mf_sz > 0:
        pre_eta = estimate_embed_from_manifest_bytes(mf_sz)
        bpc = (os.environ.get("SSOT_MCP_EMBED_ESTIMATE_BYTES_PER_CHUNK") or "1400").strip() or "1400"
        log.info(
            f"chroma embed: {org}/{repo} pre-parse rough ETA ~{pre_eta:.0f}s from manifest size {mf_sz} bytes "
            f"(encode+load+upsert ballpark; refine after JSON parse; SSOT_MCP_EMBED_ESTIMATE_BYTES_PER_CHUNK={bpc})"
        )
    t_read = time.perf_counter()
    chunks: list[dict] = []
    with chunks_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            chunks.append(json.loads(line))
    parse_s = time.perf_counter() - t_read
    log.info(
        f"chroma embed: {org}/{repo} parse manifest: {len(chunks)} JSON objects from {chunks_path} "
        f"in {parse_s:.2f}s (bytes={mf_sz}) — "
        "often slow on huge repos due to disk I/O + json.loads per line"
    )
    if not chunks:
        return 0
    t_norm = time.perf_counter()
    texts: list[str] = []
    ids: list[str] = []
    metadatas: list[dict] = []
    for c in chunks:
        tid = c.get("chunk_id")
        txt = c.get("text")
        if not isinstance(tid, str) or not tid.strip():
            continue
        if not isinstance(txt, str):
            continue
        ids.append(tid)
        texts.append(txt)
        metadatas.append(
            {
                "org": org,
                "repo": repo,
                "file": str(c.get("relative_path", "")),
                "language": str(c.get("language", "")),
                "start_line": int(c.get("start_line", 0) or 0),
                "end_line": int(c.get("end_line", 0) or 0),
            }
        )
    log.info(
        f"chroma embed: {org}/{repo} build id/text/metadata lists in {time.perf_counter() - t_norm:.2f}s "
        f"({len(ids)} rows kept of {len(chunks)} parsed)"
    )
    if not ids:
        return 0
    n = len(ids)
    total_chars = sum(len(t) for t in texts)
    rough_eta_s = estimate_embed_wall_seconds(n, total_chars)
    t_phase0 = time.perf_counter()
    log.info(
        f"chroma embed: {org}/{repo} refined rough ETA ~{rough_eta_s:.0f}s from now (model load + encode + upsert; "
        f"chunks={n}, {total_chars / 1000.0:.1f}K text chars, batch_size={get_embed_batch_size()}; "
        "tune SSOT_MCP_EMBED_ESTIMATE_*)"
    )
    t_model = time.perf_counter()
    model = get_sentence_transformer()
    dev = getattr(model, "device", "?")
    slice_raw = (os.environ.get("SSOT_MCP_EMBED_ENCODE_PROGRESS_SLICE") or "65536").strip()
    try:
        enc_slice = max(4096, int(slice_raw))
    except ValueError:
        enc_slice = 65536
    log.info(
        f"chroma embed: {org}/{repo} model ready device={dev} in {time.perf_counter() - t_model:.2f}s; "
        f"encoding {n} texts (progress every {enc_slice} texts if larger)…"
    )
    t_enc = time.perf_counter()
    if n <= enc_slice:
        embeddings = _encode_texts_resilient(model, texts, log=log)
    else:
        embeddings = _encode_texts_with_progress(
            model, texts, log=log, org=org, repo=repo, slice_size=enc_slice
        )
    enc_wall = time.perf_counter() - t_enc
    log.info(
        f"chroma embed: {org}/{repo} SentenceTransformer.encode wall {enc_wall:.2f}s "
        "(usually dominant vs upsert on GPU; slower on CPU or if SSOT_MCP_EMBED_ENCODE_PARALLEL blocked other threads)"
    )
    client = get_chroma_client()
    coll_nm = collection_name(org, repo, git_provider=git_provider)
    coll = chromadb_call_with_retry(
        lambda: client.get_or_create_collection(name=coll_nm),
        logger=log,
        what=f"Chroma get_or_create_collection {coll_nm}",
    )
    t_tolist = time.perf_counter()
    emb_list = embeddings.tolist()
    log.info(
        f"chroma embed: {org}/{repo} embeddings.tolist() in {time.perf_counter() - t_tolist:.2f}s "
        f"({n} vectors) — upserting into Chroma…"
    )
    nb = (n + _CHROMA_UPSERT_BATCH - 1) // _CHROMA_UPSERT_BATCH
    log.info(
        f"chroma embed: {org}/{repo} collection={coll_nm} upsert {n} vectors in {nb} batch(es) "
        f"of up to {_CHROMA_UPSERT_BATCH}"
    )
    t_up = time.perf_counter()
    upsert_log_every = max(1, nb // 25) if nb > 25 else 1
    for bi, start in enumerate(range(0, n, _CHROMA_UPSERT_BATCH), start=1):
        end = start + _CHROMA_UPSERT_BATCH
        s, e = start, end

        def _upsert_slice(s: int = s, e: int = e) -> None:
            coll.upsert(
                ids=ids[s:e],
                documents=texts[s:e],
                metadatas=metadatas[s:e],
                embeddings=emb_list[s:e],
            )

        chromadb_call_with_retry(
            _upsert_slice,
            logger=log,
            what=f"Chroma upsert {coll_nm} rows {s}-{e - 1}",
        )
        rows_done = min(end, n)
        if bi == 1 or bi == nb or nb <= 12 or bi % upsert_log_every == 0:
            elapsed = time.perf_counter() - t_up
            rate = rows_done / elapsed if elapsed > 1e-6 else 0.0
            eta = (n - rows_done) / rate if rate > 0 else 0.0
            log.info(
                f"chroma embed: {org}/{repo} upsert batch {bi}/{nb} rows {start}–{rows_done - 1} "
                f"({rows_done}/{n} {100.0 * rows_done / n:.1f}%) cumulative={elapsed:.1f}s ETA~{eta:.0f}s"
            )
    log.info(f"chroma embed: {org}/{repo} upsert finished in {time.perf_counter() - t_up:.2f}s ({n} vectors)")
    phase_wall = time.perf_counter() - t_phase0
    log.info(
        f"chroma embed: {org}/{repo} load+encode+upsert+tolist wall {phase_wall:.1f}s vs refined rough ETA "
        f"{rough_eta_s:.0f}s (pre-parse ETA used manifest bytes only)"
    )
    return n
