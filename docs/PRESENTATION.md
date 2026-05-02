---
marp: true
theme: default
paginate: true
title: SSOT-MCP
description: Single Source of Truth for code search via MCP
style: |
  section {
    --footer-pad: 12px;
    --icon-size: 38.4px;
    --icon-gap: 10px;
    --side-margin: 48px;
    --footer-rail: calc(var(--footer-pad) + var(--icon-size) / 2);
    --footer-block: calc(var(--side-margin) + var(--icon-size) + var(--icon-gap) + 4rem);
    padding-bottom: 56px !important;
    background-image:
      url('assets/redhat-icon.png'),
      linear-gradient(to right, #ee0000, #ee0000);
    background-size:
      var(--icon-size) auto,
      calc(100% - var(--side-margin) - var(--footer-block)) 1px;
    background-position:
      right var(--side-margin) bottom var(--footer-pad),
      var(--side-margin) calc(100% - var(--footer-rail));
    background-repeat: no-repeat, no-repeat;
  }
  section[data-marpit-pagination]::after {
    right: calc(var(--side-margin) + var(--icon-size) + var(--icon-gap));
    bottom: var(--footer-pad);
    height: var(--icon-size);
    line-height: var(--icon-size);
    display: flex;
    align-items: center;
  }
---

# SSOT-MCP
## Single Source of Truth — Model Context Protocol

**One indexer. Many Git hosts. Shared search for the whole team.**

MIT · Open source · Self-hosted on your LAN

---

## The problem

- Code lives across **many repos** and **many Git providers**
- AI assistants (Cursor, etc.) need **real search**, not ad-hoc greps on whatever happens to be cloned locally
- Each developer cloning **every org repo** does not scale

**Goal:** Turn scattered project code into a **searchable knowledge base** — semantic *and* lexical — without copying repos to every laptop.

---

## Why not existing products?

| Product class | Examples | Why we built SSOT-MCP instead |
|---------------|----------|-------------------------------|
| Enterprise code search | Sourcegraph, etc. | **Commercial** — licensing, seat limits, free-tier caps |
| Hosted / SaaS bots | Sourcebot, similar | **Not fully under your control**; cost and policy risk |
| Per-machine tooling | Clone + grep locally | **No shared index**; heavy disk and token use on laptops |

**Our choice:** **Open source (MIT)** · **self-hosted** · **predictable cost** · **no vendor lock-in**

---

## What SSOT-MCP gives you

1. **Full control** — You own data, models, tokens, and deployment
2. **Simple operations** — Dashboard to add orgs, URLs, or local trees; retry/delete per repo
3. **Multi-provider Git** — GitHub, GitLab, Gitea, Bitbucket, custom HTTPS roots, **local disk**
4. **Dual search** — **Semantic** (Chroma + embeddings) + **lexical** (Zoekt)
5. **Team MCP on the LAN** — One server indexes once; **many IDEs** connect — **no clone on dev machines**

---

## Indexing pipeline (per repo)

**clone → chunk → embed → index → cross-deps**

| Step | Output |
|------|--------|
| Clone | Git tree under server `DATA_ROOT` |
| Chunk | Bounded text chunks + manifest |
| Embed | Vectors in **Chroma** (GPU recommended) |
| Index | **Zoekt** shards for symbols / exact text |
| Cross-deps | Links across repos for dependency-aware queries |

Orchestrated by **Prefect**; status visible in the dashboard (WebSocket).

---

## Search modes

| Mode | Engine | Best for |
|------|--------|----------|
| **Semantic** | Chroma + sentence-transformers | “How does auth work?” “Where is retry logic?” |
| **Lexical** | Zoekt | Exact symbols, paths, strings |

Same scope keys everywhere: **`git_provider` + `org` + `repo`**

---

## MCP tools (IDE integration)

- `list_organizations` / `list_repositories`
- `semantic_search` / `lexical_search`
- `repository_metadata` — pipeline state
- `fetch_file_chunks` — indexed file segments
- `dependency_information` / `org_repository_edges`

**stdio** (local process → API) or **HTTP** `http://<server>:8080/v1/mcp` (shared on LAN)

Optional: `SSOT_MCP_SECRET` for team-wide bearer auth

---

## Deployment model

| Role | Typical setup |
|------|----------------|
| **Operator** | One `podman-compose` host (GPU for embed) |
| **Developers** | Cursor MCP → LAN URL; **no** full org clone |
| **Data** | `./data/app` — sources, Chroma, Zoekt, SQLite catalog |

**Stack:** FastAPI · React dashboard · Prefect · Postgres (Prefect only) · nginx

---

## Compared to “clone everything locally”

| | Local clones | SSOT-MCP |
|---|--------------|----------|
| Disk per dev | Full tree × N people | One server copy |
| Index freshness | Per machine | Central pipeline |
| Cross-repo search | Manual / fragmented | One API + MCP |
| MCP context quality | Whatever is open in workspace | Whole registered catalog |

---

## When SSOT-MCP is the right fit

**Good fit**

- Team on **Cursor** (or any MCP client) querying **many repos**
- Mix of **GitHub + GitLab + self-managed** hosts
- Want **OSS**, **LAN**, and **operator-controlled** indexing

**Less ideal**

- Need full Sourcegraph-style code navigation UI at enterprise scale out of the box
- Zero ops — you still run compose, tokens, and GPU for serious embed throughput

---

## Quick start (reminder)

```bash
git clone https://github.com/ysok/ssot-mcp.git
cd ssot-mcp && cp .env.example .env
# GITHUB_TOKEN or GITLAB_TOKEN, HF_TOKEN, GPU settings
podman-compose up --build
```

- Dashboard: `http://localhost:8080`
- API docs: `http://localhost:8000/docs`
- MCP: dashboard **“Cursor MCP”** modal or [docs/README.md](README.md)

---

## Summary

**SSOT-MCP** = free, self-hosted **single source of truth** for code knowledge:

- **Why:** Avoid commercial lock-in; own the stack
- **How:** Central index (semantic + lexical) + **shared MCP**
- **Who wins:** Teams with many repos, multiple Git providers, MCP-first workflows
