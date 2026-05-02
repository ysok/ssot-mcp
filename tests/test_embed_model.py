"""Unit tests for embedding helpers (no model download)."""

from __future__ import annotations

import threading
import time

import pytest


def test_get_embed_batch_size_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SSOT_MCP_EMBED_BATCH_SIZE", raising=False)
    from ssot_mcp.services import embed_model

    assert embed_model.get_embed_batch_size() == 64


def test_get_embed_batch_size_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_BATCH_SIZE", "32")
    from ssot_mcp.services import embed_model

    assert embed_model.get_embed_batch_size() == 32


def test_get_embed_batch_size_clamped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_BATCH_SIZE", "99999")
    from ssot_mcp.services import embed_model

    assert embed_model.get_embed_batch_size() == 2048


def test_is_likely_cuda_oom_error_message() -> None:
    from ssot_mcp.services.embed_model import is_likely_cuda_oom_error

    class AcceleratorError(Exception):
        pass

    exc = AcceleratorError("CUDA error: out of memory")
    assert is_likely_cuda_oom_error(exc) is True


def test_is_likely_cuda_oom_error_negative() -> None:
    from ssot_mcp.services.embed_model import is_likely_cuda_oom_error

    assert is_likely_cuda_oom_error(ValueError("not oom")) is False


def test_sentence_transformer_encode_runs_forward(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SSOT_MCP_EMBED_ENCODE_PARALLEL", raising=False)
    from ssot_mcp.services import embed_model

    class M:
        def encode(self, sentences, **kwargs):
            assert kwargs.get("show_progress_bar") is False
            return [[1.0, 2.0]]

    out = embed_model.sentence_transformer_encode(M(), ["hi"], show_progress_bar=False)
    assert out == [[1.0, 2.0]]


def test_sentence_transformer_encode_serializes_concurrent_threads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression: overlapping encode must not run without lock (default)."""
    monkeypatch.delenv("SSOT_MCP_EMBED_ENCODE_PARALLEL", raising=False)
    from ssot_mcp.services import embed_model

    class SlowModel:
        _depth_lock = threading.Lock()
        inside = 0
        max_inside = 0

        def encode(self, sentences, **kwargs):
            with SlowModel._depth_lock:
                SlowModel.inside += 1
                SlowModel.max_inside = max(SlowModel.max_inside, SlowModel.inside)
            time.sleep(0.04)
            with SlowModel._depth_lock:
                SlowModel.inside -= 1
            return [[0.0, 0.0, 0.0] for _ in sentences]

    SlowModel.inside = 0
    SlowModel.max_inside = 0
    m = SlowModel()
    errors: list[BaseException] = []

    def run() -> None:
        try:
            embed_model.sentence_transformer_encode(m, ["x"], show_progress_bar=False)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30.0)
    assert not errors, errors
    assert SlowModel.max_inside == 1


def test_sentence_transformer_encode_parallel_env_skips_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SSOT_MCP_EMBED_ENCODE_PARALLEL", "1")
    from ssot_mcp.services import embed_model

    class SlowModel:
        _depth_lock = threading.Lock()
        inside = 0
        max_inside = 0

        def encode(self, sentences, **kwargs):
            with SlowModel._depth_lock:
                SlowModel.inside += 1
                SlowModel.max_inside = max(SlowModel.max_inside, SlowModel.inside)
            time.sleep(0.04)
            with SlowModel._depth_lock:
                SlowModel.inside -= 1
            return [[0.0] for _ in sentences]

    SlowModel.inside = 0
    SlowModel.max_inside = 0
    m = SlowModel()
    threads = [threading.Thread(target=lambda: embed_model.sentence_transformer_encode(m, ["y"])) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30.0)
    assert SlowModel.max_inside > 1


def test_get_sentence_transformer_loads_once_under_threads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression: double-checked locking — only one load for concurrent first callers."""
    monkeypatch.setenv("SSOT_MCP_TORCH_DEVICE", "cpu")
    from ssot_mcp.services import embed_model

    embed_model.reset_sentence_transformer_cache()
    load_count = {"n": 0}

    class Dummy:
        device = "cpu"

        def eval(self) -> None:
            pass

    shared = Dummy()

    def counting_load(device: str) -> Dummy:
        load_count["n"] += 1
        time.sleep(0.05)
        return shared

    monkeypatch.setattr(embed_model, "_load_sentence_transformer_on_device", counting_load)
    models: list[object] = []
    lock = threading.Lock()
    errors: list[BaseException] = []

    def run() -> None:
        try:
            model = embed_model.get_sentence_transformer()
            with lock:
                models.append(model)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60.0)
    assert not errors, errors
    assert load_count["n"] == 1
    assert len(models) == 10
    assert all(m is models[0] for m in models)
    embed_model.reset_sentence_transformer_cache()
