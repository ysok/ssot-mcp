#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/app/backend:${PYTHONPATH:-}"

# Many concurrent flow runs + git index-pack + BLAS/torch default thread pools can exhaust cgroup
# thread/pid limits (EAGAIN / "Resource temporarily unavailable"). Defaults are conservative; raise in
# compose if the host has headroom (see README).
: "${OMP_NUM_THREADS:=1}"
: "${MKL_NUM_THREADS:=1}"
: "${OPENBLAS_NUM_THREADS:=1}"
: "${NUMEXPR_NUM_THREADS:=1}"
: "${VECLIB_MAXIMUM_THREADS:=1}"
: "${RAYON_NUM_THREADS:=1}"
export OMP_NUM_THREADS MKL_NUM_THREADS OPENBLAS_NUM_THREADS NUMEXPR_NUM_THREADS VECLIB_MAXIMUM_THREADS RAYON_NUM_THREADS

POOL="${PREFECT_WORK_POOL:-default}"
API="${PREFECT_API_URL:?PREFECT_API_URL must be set}"
READY="${API%/}/ready"

echo "Waiting for Prefect API readiness: $READY"
for _ in $(seq 1 90); do
  if curl -fsS "$READY" >/dev/null 2>&1; then
    echo "Prefect API is ready."
    break
  fi
  sleep 2
done
curl -fsS "$READY" >/dev/null || {
  echo "Timed out waiting for Prefect at $READY" >&2
  exit 1
}

if prefect work-pool create "$POOL" --type process; then
  echo "Created work pool '$POOL'."
else
  if prefect work-pool inspect "$POOL" >/dev/null 2>&1; then
    echo "Work pool '$POOL' already exists."
  else
    echo "Could not create work pool '$POOL'." >&2
    exit 1
  fi
fi

LIMIT="${WORKFLOW_CONCURRENCY:-8}"
if echo "${DATABASE_URL:-}" | grep -qiE 'sqlite(://)?'; then
  if [ "${LIMIT}" -gt 4 ] 2>/dev/null; then
    echo "WARNING: DATABASE_URL is SQLite — only one writer at a time. WORKFLOW_CONCURRENCY=${LIMIT} lets many flows block in SQL commits (Prefect shows 'running' with ~0% CPU/GPU). Prefer <=4 for SQLite, or use PostgreSQL for DATABASE_URL if you need higher parallelism." >&2
  fi
fi
if prefect work-pool update "$POOL" --concurrency-limit "$LIMIT" 2>/dev/null; then
  echo "Set work pool concurrency limit to $LIMIT."
else
  echo "WARNING: could not set Prefect work pool concurrency via CLI (permissions or Prefect version). Many runs may still be allowed — set the '${POOL}' pool limit to ${LIMIT} in the Prefect UI (Work pools → ${POOL} → concurrency), then restart workers." >&2
fi

# Optional: cap concurrent task_embed (opt-in — default off so task_embed does not sit Pending on a full slot).
if [ "${SSOT_MCP_EMBED_CONCURRENCY_ENABLED:-0}" = "1" ] && [ "${SSOT_MCP_EMBED_CONCURRENCY_BOOTSTRAP:-1}" != "0" ]; then
  EMBED_TAG="${SSOT_MCP_EMBED_CONCURRENCY_TAG:-ssot-mcp-embedding}"
  EMBED_SLOTS="${SSOT_MCP_EMBED_CONCURRENCY_SLOTS:-1}"
  if [ -n "$EMBED_TAG" ]; then
    if prefect concurrency-limit inspect "$EMBED_TAG" >/dev/null 2>&1; then
      echo "Task concurrency limit tag='$EMBED_TAG' already exists (inspect for slot count)."
    else
      if prefect concurrency-limit create "$EMBED_TAG" "$EMBED_SLOTS"; then
        echo "Created task concurrency limit tag='$EMBED_TAG' slots=$EMBED_SLOTS (SSOT_MCP_EMBED_CONCURRENCY_ENABLED=1)."
      else
        echo "WARNING: could not create task concurrency limit '$EMBED_TAG'. Add it in Prefect UI or: prefect concurrency-limit create '$EMBED_TAG' $EMBED_SLOTS" >&2
      fi
    fi
  fi
fi

python /app/worker/register_deployment.py

exec prefect worker start --pool "$POOL"
