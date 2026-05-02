# SSOT-MCP — setup & reference

Operator guide for configuration, MCP, and troubleshooting. For system design and diagrams, see **[ARCHITECTURE.md](ARCHITECTURE.md)**.

## GPU for embedding

The **embed** step uses a transformer model. On CPU, large repos are impractically slow; use a GPU for production.

1. **Host:** NVIDIA driver + [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html). Quick check:  
   `podman run --rm --device nvidia.com/gpu=all docker.io/nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi`
2. **Compose:** Keep `devices: [nvidia.com/gpu=all]` on **api** and **worker** in `podman-compose.yml`. Remove those blocks only if you intentionally run CPU-only.
3. **PyTorch:** Default `deploy/app.Dockerfile` builds may install **CPU-only** `torch`. For CUDA, rebuild with a matching wheel, e.g.  
   `pip install 'torch>=2.2' --index-url https://download.pytorch.org/whl/cu124`  
   ([PyTorch install guide](https://pytorch.org/get-started/locally/)).
4. **Env:** `SSOT_MCP_TORCH_DEVICE=auto` (default). For one shared GPU and many flows, see `SSOT_MCP_EMBED_CONCURRENCY_*` in `.env.example`.

Confirm in Prefect logs for `task_embed`: device should show `cuda`.

## Configure `.env`

Copy **`.env.example`** to **`.env`** in the repo root before `podman-compose up --build`.

| Variable | Purpose |
|----------|---------|
| `GITHUB_TOKEN` / `GITLAB_TOKEN` | At least one required for Git imports and clones |
| `HF_TOKEN` | Download embedding model `BAAI/bge-small-en-v1.5` |
| `SSOT_MCP_POSTGRES_UID` / `SSOT_MCP_POSTGRES_GID` | Match `id -u` / `id -g` for `./data/postgres` |
| `PREFECT_API_URL` | In compose: `http://prefect:4200/api` |
| `DATABASE_URL` | Default SQLite under `/data/app` in containers |
| `WORKFLOW_CONCURRENCY` | Parallel repo flows (lower on SQLite or weak hardware) |
| `SSOT_MCP_SECRET` | Optional bearer for HTTP MCP (`/v1/mcp`) |
| `SSOT_MCP_UI_*` | Optional dashboard JWT login — see `.env.example` |

All variables are documented in **`.env.example`**.

## Data directories

Compose bind-mounts **`./data/`**:

- **`data/postgres/`** — Prefect server database
- **`data/app/`** — git clones, SQLite app DB, Chroma, Zoekt shards, manifests

The **`init-data-dirs`** service creates these paths and verifies `.env` exists. Both trees are gitignored.

Under `DATA_ROOT`, the API also uses `sources/`, `semantic/`, `index/`, `cross_deps/`, and `chroma/`.

## MCP (Cursor, etc.)

The MCP process calls the **API** over HTTP (`SSOT_MCP_API_URL`); it does not run the indexer.

- **stdio:** `pip install -e ".[mcp]"` then  
  `PYTHONPATH=backend SSOT_MCP_API_URL=http://127.0.0.1:8000 python -m ssot_mcp.mcp.server`
- **HTTP MCP:** `SSOT_MCP_HTTP_ENABLED=1`, URL `http://<host>:8080/v1/mcp` (via nginx) or `:8000/v1/mcp`

If `SSOT_MCP_SECRET` is set, use the same value in Cursor headers (`Authorization: Bearer …` or `X-SSOT-MCP-Key`). The dashboard MCP modal shows JSON examples.

## LAN access

Compose publishes on `0.0.0.0`. Use the server IP instead of `localhost`. Open firewall ports **8080**, **8000**, **4200** if needed.

## Local development (no full stack)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,mcp]"
export DATA_ROOT=/tmp/ssot-data CHROMA_PATH=/tmp/ssot-chroma \
  DATABASE_URL=sqlite:////tmp/ssot_mcp.db PREFECT_API_URL=http://127.0.0.1:4200/api \
  SSOT_MCP_NO_PREFECT=1
mkdir -p "$DATA_ROOT" "$CHROMA_PATH"
uvicorn ssot_mcp.api.main:app --reload --app-dir backend
```

Frontend: `cd frontend && npm install && npm run dev` (Vite proxies `/api` and `/ws`).

## Troubleshooting

| Symptom | What to check |
|---------|----------------|
| GPU / CDI errors | NVIDIA Container Toolkit; or remove GPU `devices` blocks for CPU-only |
| SQLite locked / stuck flows | Lower `WORKFLOW_CONCURRENCY`; consider PostgreSQL for `DATABASE_URL` |
| Prefect deployment 404 | Worker registered; `PREFECT_DEPLOYMENT_NAME` matches worker (default `process_repository/process-repository`) |
| Slow chunk/embed | CPU-only PyTorch or GPU not visible in container — see [GPU](#gpu-for-embedding) |
| MCP 404 on `/v1/mcp` | `SSOT_MCP_HTTP_ENABLED=1` and API built with `.[mcp]` |

## API

Interactive OpenAPI: **http://localhost:8000/docs** when the API is running.

Representative areas: health/auth, git providers and import routes, repository lifecycle, `POST /search`, dashboard `WebSocket /ws/status`, settings tokens, optional `/v1/mcp`, and internal debug routes under `/internal/...`.
