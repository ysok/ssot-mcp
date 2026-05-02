# syntax=docker/dockerfile:1
# Multi-target Python image: `api` (FastAPI + optional HTTP MCP) and `worker` (Prefect + Zoekt).
#
#   podman build -f deploy/app.Dockerfile --target api -t ssot-mcp-api .
#   podman build -f deploy/app.Dockerfile --target worker -t ssot-mcp-worker .
#
# MCP stdio (same deps as API, including ``.[mcp]``): reuse the **api** image and override CMD, e.g.
#   podman run --rm -e SSOT_MCP_API_URL=http://api:8000 ssot-mcp-api python -m ssot_mcp.mcp.server
#
# ChromaDB requires SQLite >= 3.35. UBI 10 AppStream ships SQLite 3.46.x; Python 3.12 in
# ``python-312-minimal`` links against it once ``sqlite`` / ``sqlite-libs`` are installed — no
# ``pysqlite3-binary`` or source build. The minimal image’s non-root account is UID **1001**
# (passwd name ``1001``), not ``default``. ``podman-compose.yml`` runs api/worker as **root** so
# bind-mounted ``./data/app`` → ``/data/app`` in the container (see ``podman-compose.yml``); use ``USER 1001`` when you do not need that override.

# Zoekt CLIs (worker only). UBI 10 Go toolset; ``go install`` outputs to ``/opt/app-root/src/go/bin``.
FROM registry.access.redhat.com/ubi10/go-toolset:1.25 AS zoekt
USER 0
ENV GOTOOLCHAIN=auto
RUN go install github.com/sourcegraph/zoekt/cmd/zoekt-git-index@latest \
  && go install github.com/sourcegraph/zoekt/cmd/zoekt@latest

FROM registry.access.redhat.com/ubi10/python-312-minimal:10.1-1777294091 AS pybase
USER 0
RUN microdnf install -y git tzdata sqlite sqlite-libs \
  && microdnf clean all

RUN python -m pip install --upgrade pip setuptools wheel

WORKDIR /app
ENV PYTHONPATH=/app/backend
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_ROOT_USER_ACTION=ignore
ENV TZ=UTC

COPY pyproject.toml README.md /app/
COPY backend /app/backend

FROM pybase AS api
RUN python -m pip install --upgrade pip setuptools wheel \
  && python -m pip install --no-cache-dir ".[mcp]"

EXPOSE 8000
RUN chown -R 1001:root /app
USER 1001
CMD ["uvicorn", "ssot_mcp.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM pybase AS worker
RUN microdnf install -y gcc gcc-c++ make \
  && microdnf clean all

COPY --from=zoekt /opt/app-root/src/go/bin/zoekt-git-index /opt/app-root/src/go/bin/zoekt /usr/local/bin/
ENV ZOEKT_GIT_INDEX_BIN=/usr/local/bin/zoekt-git-index
ENV ZOEKT_SEARCH_BIN=/usr/local/bin/zoekt

COPY worker /app/worker
RUN python -m pip install --upgrade pip setuptools wheel \
  && python -m pip install --no-cache-dir .

RUN chmod +x /app/worker/worker_entrypoint.sh
RUN chown -R 1001:root /app
USER 1001
ENTRYPOINT ["/app/worker/worker_entrypoint.sh"]
