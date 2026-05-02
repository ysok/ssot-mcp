"""Tests for ``dotenv_ui_credentials`` merge (UI operator fields in ``.env``)."""

from __future__ import annotations

import pytest

from ssot_mcp.services.dotenv_ui_credentials import merge_ui_credentials_dotenv_file


def test_merge_ui_credentials_preserves_unrelated_lines(tmp_path) -> None:
    p = tmp_path / ".env"
    p.write_text("FOO=1\n# keep me\nBAR=two\n", encoding="utf-8")
    bcrypt_hash = "$2b$12$N5EEUvR97E32Og2TntNZz.kZi7RixPLIXMDcTeo83fJc59.r/NTOm"
    jwt = "j" * 32
    merge_ui_credentials_dotenv_file(
        p,
        username="operator1",
        password_bcrypt=bcrypt_hash,
        jwt_secret=jwt,
    )
    text = p.read_text(encoding="utf-8")
    assert "FOO=1" in text
    assert "# keep me" in text
    assert "BAR=two" in text
    assert "SSOT_MCP_UI_USERNAME=operator1" in text
    assert "SSOT_MCP_UI_PASSWORD_BCRYPT=" in text
    assert bcrypt_hash in text
    assert "SSOT_MCP_UI_PASSWORD=" in text
    assert "SSOT_MCP_UI_JWT_SECRET=" in text
    assert jwt in text


def test_merge_ui_credentials_quotes_hash_with_special_chars(tmp_path) -> None:
    p = tmp_path / ".env"
    bcrypt_hash = "$2b$12$N5EEUvR97E32Og2TntNZz.kZi7RixPLIXMDcTeo83fJc59.r/NTOm"
    merge_ui_credentials_dotenv_file(
        p,
        username="u",
        password_bcrypt=bcrypt_hash,
        jwt_secret="x" * 32,
    )
    line = next(
        ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.startswith("SSOT_MCP_UI_PASSWORD_BCRYPT=")
    )
    assert line.startswith('SSOT_MCP_UI_PASSWORD_BCRYPT="')


def test_merge_ui_credentials_replaces_prior_managed_block(tmp_path) -> None:
    p = tmp_path / ".env"
    p.write_text(
        "SSOT_MCP_UI_USERNAME=old\nSSOT_MCP_UI_PASSWORD_BCRYPT=oldhash\nOTHER=z\n",
        encoding="utf-8",
    )
    merge_ui_credentials_dotenv_file(
        p,
        username="newuser",
        password_bcrypt="newhash",
        jwt_secret="y" * 32,
    )
    text = p.read_text(encoding="utf-8")
    assert text.count("SSOT_MCP_UI_USERNAME") == 1
    assert "SSOT_MCP_UI_USERNAME=newuser" in text
    assert "SSOT_MCP_UI_USERNAME=old" not in text
    assert "OTHER=z" in text
    assert "newhash" in text


def test_merge_ui_credentials_rejects_short_jwt(tmp_path) -> None:
    p = tmp_path / ".env"
    with pytest.raises(ValueError, match="16"):
        merge_ui_credentials_dotenv_file(
            p,
            username="u",
            password_bcrypt="h",
            jwt_secret="short",
        )
