#!/usr/bin/env sh
# init-data-dirs (podman-compose.yml): repo at /repo (read-only), data at /data.
# Validates host ./.env, then mkdirs ./data/app and ./data/postgres on the host.
# From the host:  REPO=. DATA=./data sh scripts/podman-compose-init.sh
set -eu

REPO="${REPO:-/repo}"
DATA="${DATA:-/data}"

if [ -d "${REPO}/.env" ]; then
  echo "ssot-mcp: ${REPO}/.env must be a regular file, not a directory." >&2
  echo "  Fix: rm -rf .env && cp .env.example .env" >&2
  exit 1
fi
if [ ! -f "${REPO}/.env" ]; then
  echo "ssot-mcp: ${REPO}/.env is missing. Copy .env.example to .env first, then retry podman-compose up --build." >&2
  exit 1
fi

mkdir -p "${DATA}/app" "${DATA}/postgres"
