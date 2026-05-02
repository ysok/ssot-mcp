# SSOT-MCP — architecture & tech stack

This document describes how SSOT-MCP is built, what it does, and how operators, the indexer, and IDE clients fit together. For install variables and operations, see **[README.md](README.md)** in this folder.

---

## 1. Product goals

| Goal | How SSOT-MCP addresses it |
|------|---------------------------|
| **Single place for many repos** | One API + database of registered repositories; clones and indexes live under `DATA_ROOT`. |
| **Multiple Git hosts** | Imports from GitHub, GitLab, Gitea, Bitbucket, optional custom HTTPS roots, plus **local disk scan** under `sources/`. |
| **Searchable index** | **Semantic** search (embeddings in **Chroma**) and **lexical** search (**Zoekt** shards) per org/repo. |
| **IDE integration** | **Model Context Protocol (MCP)**: tools proxy the same REST API (`SSOT_MCP_API_URL`), over **stdio** (local) or **Streamable HTTP** (`/v1/mcp` on the API, often fronted by nginx on **:8080**). |

---

## 2. Tech stack

### 2.1 Backend (Python)

| Layer | Technology | Role |
|-------|------------|------|
| **Runtime** | Python **3.11+** (`requires-python` in `pyproject.toml`) | Application code under `backend/ssot_mcp/`. |
| **HTTP API** | **FastAPI**, **Uvicorn** | REST + OpenAPI (`/docs`), WebSocket dashboard, optional MCP mount. |
| **Config** | **Pydantic Settings** | `.env` / environment (`ssot_mcp.config.Settings`). |
| **App DB** | **SQLAlchemy 2** + **SQLite** by default (`DATABASE_URL`) | Repository rows, workflow status, org/repo keys, `git_provider`. |
| **Orchestration** | **Prefect 2.x** (`prefect>=2.19,<3`) | Flow `process_repository`: clone → chunk → embed → index → cross-deps. |
| **Git** | **GitPython**, custom clients (**httpx**) | Clone/pull; GitHub / GitLab / Gitea / Bitbucket APIs for org and URL parsing. |
| **Embeddings** | **sentence-transformers**, **PyTorch**, **ChromaDB** | Vector store for semantic search (`CHROMA_PATH`). |
| **Lexical index** | **Zoekt** (`zoekt-git-index`, `zoekt` binaries on **worker** image) | Fast text/symbol search under `DATA_ROOT/index/`. |
| **MCP** | **`mcp`** package (optional extra **`.[mcp]`**), **FastMCP** | stdio server and Streamable HTTP app mounted at `/v1` when enabled. |
| **Auth** | **PyJWT**, **bcrypt** | Optional dashboard JWT (`SSOT_MCP_UI_*`); optional shared secret on HTTP MCP. |

### 2.2 Frontend (TypeScript)

| Layer | Technology | Role |
|-------|------------|------|
| **Runtime** | **React 18** | SPA under `frontend/src/`. |
| **UI** | **Mantine 7**, **Tabler Icons** | Layout, tables, forms, modals, notifications; PostCSS preset in `frontend/postcss.config.cjs`. |
| **Build** | **Vite 5**, **TypeScript ~5.6** | Dev server, production bundle served by nginx in the **frontend** container. |
| **Routing** | **React Router 6** | Dashboard, import flows, settings, login when UI auth is on. |
| **Server state** | **TanStack Query (React Query) 5** | API calls, caching, mutations for imports and settings. |
| **API** | Typed helpers in `frontend/src/lib/api.ts` | Fetch to `/api/...` in dev (Vite proxy) or same-origin paths in production (see `deploy/nginx/`). |

The UI is intentionally thin: it drives imports and shows pipeline status; **heavy work runs in the worker**, not in the browser.

### 2.3 Infrastructure (compose)

| Service | Image / build | Purpose |
|---------|---------------|---------|
| **init-data-dirs** | Alpine | Creates `./data/app` and `./data/postgres` on the host. |
| **postgres** | `postgres:15` | **Prefect server** metadata only (flow runs, deployments). |
| **prefect** | `prefecthq/prefect:2-latest` | Prefect API/UI on **:4200**. |
| **api** | `deploy/app.Dockerfile` (target **api**) | FastAPI on **:8000**; GPU optional for routes that touch embedding (worker is primary for embed). |
| **worker** | Same Dockerfile (target **worker**) | Prefect agent: runs `process_repository` with GPU recommended for **embed**. |
| **frontend** | `deploy/frontend.Dockerfile` | **nginx** on **:8080** → static UI + reverse proxy to API (`/api/`, `/ws/`, `/v1/`). |

See **`podman-compose.yml`** for environment wiring (tokens, `PREFECT_API_URL`, `WORKFLOW_CONCURRENCY`, NVIDIA devices, etc.).

Container images may use **Red Hat UBI** bases; GPU images may include **NVIDIA** runtime packages. See **[../NOTICE](../NOTICE)** for third-party terms.

---

## 3. Features (capability map)

| Area | Feature | Notes |
|------|---------|------|
| **Import** | **Organization import** | `POST /import-org` (+ parse preview). Supports multiple providers via `git_provider` and normalized org input. |
| **Import** | **Single repo from URL** | `POST /import-repo-from-url`, `POST /import-repo/parse`. |
| **Import** | **Legacy repo body import** | `POST /import-repo` (structured body). |
| **Local** | **Scan `sources/`** | `POST /scan/local-sources` — discovers git trees on server disk. |
| **Local** | **Import selected local repos** | `POST /import/local-repos`. |
| **Catalog** | **Git provider list** | `GET /git-providers` — drives dashboard provider pickers. |
| **Dashboard** | **Live status** | `WebSocket /ws/status` — batch updates for repository pipeline state. |
| **Lifecycle** | **Retry / delete** | `POST /repositories/{repo}/retry`, `DELETE /repositories/{repo}` (query: `org`, `git_provider`). |
| **Search** | **Semantic + lexical** | `POST /search` — org or repo scope, `mode` semantic vs lexical. |
| **MCP** | **Tooling** | list orgs/repos, search, metadata, chunks, dependencies — implemented in `backend/ssot_mcp/mcp/server.py` calling the API over HTTP. |
| **Security** | **Optional UI login** | `GET /auth/config`, `POST /auth/login`, JWT on API routes when enabled. |
| **Security** | **Optional MCP secret** | `Authorization: Bearer` or `X-SSOT-MCP-Key` when `SSOT_MCP_SECRET` is set. |
| **Ops** | **Setup checks** | `GET /auth/setup-status` — dashboard gating for missing tokens. |
| **Ops** | **Token settings** | `GET/PUT /settings/tokens` — persists operator tokens (e.g. to `.env` path in container). |

Internal/debug routes (`/internal/...`) exist for chunks and dependency graphs; MCP and the dashboard use the public API surface where possible.

---

## 4. Logical architecture

High-level containers and data stores:

```mermaid
flowchart TB
  subgraph Clients["Clients"]
    Browser["Browser — dashboard :8080"]
    IDE["IDE — Cursor / MCP client"]
  end

  subgraph Stack["SSOT-MCP stack (typical compose)"]
    Nginx["frontend — nginx :8080"]
    API["api — FastAPI :8000"]
    Worker["worker — Prefect agent"]
    PrefectServer["prefect — Prefect 2 UI/API :4200"]
    PG[("postgres — Prefect DB")]
    AppDB[("SQLite — app repositories / state")]
    Data["Host volume DATA_ROOT — sources, chroma, zoekt index, cross_deps"]
  end

  Browser --> Nginx
  IDE -->|"HTTP MCP (optional)"| Nginx
  IDE -->|"stdio MCP (local process)"| MCPProc["MCP process — python -m ssot_mcp.mcp"]
  Nginx -->|"proxy /api, /ws, /v1"| API
  MCPProc -->|"SSOT_MCP_API_URL"| API
  API --> AppDB
  API --> PrefectServer
  API --> Data
  Worker --> PrefectServer
  Worker --> Data
  PrefectServer --> PG
```

- **Prefect** schedules **flow runs**; the **worker** executes **tasks** (clone, chunk, embed, index, cross-deps).
- The **API** owns HTTP for users and MCP tools; it **triggers** deployments and **reads/writes** SQLite + files under `DATA_ROOT`.

---

## 5. Indexing pipeline (per repository)

After a repository is registered, **one Prefect flow** runs sequentially:

```mermaid
flowchart LR
  A[task_clone] --> B[task_chunk]
  B --> C[task_embed]
  C --> D[task_index]
  D --> E[task_cross_deps]
```

| Step | Responsibility |
|------|----------------|
| **clone** | Materialize or update git checkout under `sources/` (tokens / provider URLs from settings). |
| **chunk** | Produce bounded text chunks + manifest for downstream steps. |
| **embed** | sentence-transformers → vectors stored in **Chroma** (GPU strongly recommended). |
| **index** | **Zoekt** git index → lexical shards under `index/`. |
| **cross_deps** | Cross-repository dependency edges (manifest-driven), stored for graph-style queries. |

Failures are persisted on the repository row (step, error payload); the dashboard can **retry** the flow.

---

## 6. Multi-provider import → shared MCP (diagram for users)

This is the mental model for **operators** (who register repos) and **developers** (who attach Cursor—or any MCP client—to the same server).

```mermaid
flowchart TB
  subgraph GitHosts["Git providers (examples)"]
    GH["GitHub"]
    GL["GitLab"]
    GT["Gitea / Codeberg"]
    BB["Bitbucket"]
    CU["Custom HTTPS roots\n(SSOT_MCP_CUSTOM_GIT_SOURCES)"]
    LOC["Server disk sources/\n(local scan)"]
  end

  subgraph Register["Registration (dashboard or REST)"]
    UI["Dashboard — Import org,\nadd URL, scan local"]
    APIreg["FastAPI — /import-org,\n/import-repo-from-url,\n/scan/local-sources, …"]
  end

  subgraph Index["Indexing (Prefect worker)"]
    PF["Prefect — queue runs"]
    WRK["Worker — process_repository"]
    CH["Chroma — semantic"]
    ZK["Zoekt — lexical"]
  end

  subgraph Consume["IDE consumption"]
    MCP["MCP — stdio or HTTP /v1/mcp"]
    CR["Cursor / other MCP host"]
  end

  GH --> UI
  GL --> UI
  GT --> UI
  BB --> UI
  CU --> UI
  LOC --> UI
  UI --> APIreg
  APIreg --> PF
  PF --> WRK
  WRK --> CH
  WRK --> ZK
  CH --> MCP
  ZK --> MCP
  MCP --> CR
  APIreg -.->|"same API MCP tools call"| MCP
```

**How to read it**

1. **Many sources** — Teams add repos from **different Git hosts** (or from **local clones** on the server) through the **same** import API and UI.
2. **One indexer** — Each repo gets the **same pipeline** (clone → … → cross-deps), regardless of provider; provider-specific logic is confined to clone URL resolution and API listing.
3. **One MCP surface** — After indexing, **every** registered repo is reachable through the **same** MCP tools (`semantic_search`, `lexical_search`, `list_repositories`, …). The MCP server does **not** clone repos itself; it **proxies** `SSOT_MCP_API_URL`.
4. **Cursor** — Configure **Streamable HTTP** to `https://your-server:8080/v1/mcp` (through nginx) **or** run the **stdio** MCP locally with `SSOT_MCP_API_URL` pointing at your API. Use the dashboard **“Cursor MCP”** modal for JSON samples and headers when `SSOT_MCP_SECRET` is enabled.

---

## 7. Repository keys and search scope

Repositories are keyed by **`git_provider` + `org` + `repo` name** in the app database and on disk (see `ssot_mcp.paths` / slug helpers). Imports normalize org and provider so the same logical project does not collide across hosts.

Search and MCP calls carry **`org`** and optional **`git_provider`** so results stay scoped to the correct index shard set.

---

## 8. Security boundaries (short)

| Surface | Mechanism |
|---------|-----------|
| **Dashboard + REST** | Optional JWT middleware (`SSOT_MCP_UI_AUTH_ENABLED`); excludes health, auth, docs, and `/v1/*` MCP routes from UI JWT rules (MCP uses its own secret). |
| **HTTP MCP** | Optional `SSOT_MCP_SECRET` checked in ASGI wrapper; restrict at the network layer for LAN deployments. |
| **Worker** | Receives mirrored token-related env from the API when a deployment is triggered (`prefect_trigger._prefect_flow_env_job_variables`) so clones match dashboard-configured hosts. |

---

## 9. Related files

| Topic | Location |
|-------|----------|
| Compose & ports | `podman-compose.yml` |
| API entry | `backend/ssot_mcp/api/main.py` |
| Import routes | `backend/ssot_mcp/api/routers/repo_import.py` |
| Prefect flow | `backend/ssot_mcp/workflows/process_repository.py` |
| MCP tools | `backend/ssot_mcp/mcp/server.py` |
| Frontend app shell | `frontend/src/app/App.tsx`, `frontend/src/app/Root.tsx` |
| Nginx routing | `deploy/nginx/nginx-frontend.default.d.conf` |
| Third-party licenses | `NOTICE` |
