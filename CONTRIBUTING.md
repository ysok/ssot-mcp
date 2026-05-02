# Contributing to SSOT-MCP

Thank you for your interest in this project. This document explains how to get a development environment running, how we expect changes to be proposed, and where to get help.

## Code of conduct

Everyone participating is expected to follow the **[Code of Conduct](CODE_OF_CONDUCT.md)**. Reports go through the channels described there and in **[SECURITY.md](SECURITY.md)** when appropriate.

## Before you open a PR

- **Search existing issues and PRs** to avoid duplicate work.
- **Prefer small, focused changes** that are easy to review (one logical concern per PR when possible).
- **Do not commit secrets**: use a local `.env` (gitignored). Extend **`.env.example`** with new variables and document them in **`docs/README.md`** when behavior changes.

## Canonical repository

The upstream repository is **[https://github.com/ysok/ssot-mcp](https://github.com/ysok/ssot-mcp)**. PyPI and docs links in `pyproject.toml` point there.

## Development setup

### Python (API, worker, tests)

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev,mcp]"
pytest
```

For API work without a full Prefect stack locally, use the environment variables described in **[docs/README.md](docs/README.md)** (for example `SSOT_MCP_NO_PREFECT=1`).

### Frontend (dashboard)

```bash
cd frontend
npm ci
npm run dev    # local dev server
npm run build  # production build (also run in CI)
```

### Full stack

See **[docs/README.md](docs/README.md)** and **`podman-compose.yml`** for container-based development and GPU-related notes.

## Tests and CI

- **`pytest`** and **`pytest-cov`** — backend tests; coverage is reported for `ssot_mcp` and must stay **≥ 70%** (`fail_under` in `pyproject.toml`). Reaching **100%** would require heavy mocks for Prefect deployments, Chroma, Zoekt CLI, and GPU embedding paths; increase coverage when you touch those areas.
- **Frontend**: `npm run build` must succeed if you change `frontend/`.
- GitHub Actions runs **`.github/workflows/ci.yml`** on pushes and pull requests to `main` / `master`.

## Style and conventions

- Match existing patterns in nearby code (naming, typing, error handling).
- Prefer clear operator-facing messages for configuration and startup errors.
- Keep user-facing copy in the UI professional and concise.

## Licensing

By contributing, you agree that your contributions are licensed under the **same terms as the project** (see [LICENSE](LICENSE)). Third-party attribution lives in [NOTICE](NOTICE); update it when you add a major runtime dependency or change how binaries are shipped.
