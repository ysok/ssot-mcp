"""Apply token env vars to the running API process after updating ``.env``."""

from __future__ import annotations

import os

from ssot_mcp.config import get_settings
from ssot_mcp.services.dotenv_tokens import TOKEN_KEYS
from ssot_mcp.services.embed_model import reset_sentence_transformer_cache


def apply_token_values_to_process_env(merged: dict[str, str]) -> None:
    """Set ``os.environ`` for known token keys, reload settings cache, reset HF embed cache."""
    for k in TOKEN_KEYS:
        os.environ[k] = merged.get(k, "") or ""
    get_settings.cache_clear()
    reset_sentence_transformer_cache()
