import { useCallback, useEffect, useRef, useState } from "react";

export type RepoRow = {
  org: string;
  name: string;
  repository: string;
  /** ``github`` or ``gitlab`` — matches API ``git_provider``. */
  git_provider?: string;
  /** Canonical web URL for the repository (GitHub or GitLab). */
  web_url?: string;
  status: string;
  current_step: string;
  last_successful_step: string | null;
  /** ISO 8601 — row created (first import). */
  created_at: string;
  /** ISO 8601 — current queue attempt started (import, re-import, or retry). */
  queued_at?: string;
  /** ISO 8601 — last status/step change. */
  updated_at: string;
  /** ISO 8601 — first time the run left queued (clone start); absent/empty if not started or legacy row. */
  workflow_started_at?: string;
  /** Prefect flow run UUID when scheduled. */
  flow_run_id?: string;
  /** Absolute URL to open this run in the Prefect UI (empty if no run or no UI base configured). */
  prefect_flow_run_url?: string;
  error: { code?: string; message?: string; detail?: string } | null;
};

type WsBatch = {
  type: string;
  org?: string;
  list_all?: boolean;
  page?: number;
  page_size?: number;
  total?: number;
  items?: RepoRow[];
  delta?: RepoRow[];
  incremental?: boolean;
  message?: string;
};

function rowKey(r: RepoRow): string {
  return `${r.org}/${r.name}`;
}

function wsUrl(authToken: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const base = import.meta.env.VITE_API_BASE ?? "";
  let url: string;
  if (base.startsWith("http")) {
    const u = new URL(base);
    const p = u.protocol === "https:" ? "wss:" : "ws:";
    url = `${p}//${u.host}/ws/status`;
  } else {
    url = `${proto}//${window.location.host}/ws/status`;
  }
  if (authToken) {
    const join = url.includes("?") ? "&" : "?";
    return `${url}${join}token=${encodeURIComponent(authToken)}`;
  }
  return url;
}

function subscribePayload(page: number, pageSize: number, search: string) {
  return JSON.stringify({
    action: "subscribe",
    all: true,
    page,
    page_size: pageSize,
    q: search,
  });
}

/** Live table: all repositories, paginated (server + WS use same page size and search). */
export function useDashboardWs(page: number, pageSize: number, search: string, authToken = "") {
  const [rows, setRows] = useState<RepoRow[]>([]);
  const [total, setTotal] = useState(0);
  const [connected, setConnected] = useState(false);
  const [wsError, setWsError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const pageRef = useRef(page);
  const pageSizeRef = useRef(pageSize);
  const searchRef = useRef(search);
  pageRef.current = page;
  pageSizeRef.current = pageSize;
  searchRef.current = search;

  const mergeDelta = useCallback((prev: RepoRow[], batch: WsBatch) => {
    const items = batch.items ?? [];
    // Prefer server `items` order; overlay updates from `delta` (incremental) or full `items`.
    const incoming =
      batch.incremental && batch.delta && batch.delta.length > 0 ? batch.delta : items;
    const merged = new Map<string, RepoRow>(prev.map((r) => [rowKey(r), r]));
    for (const r of incoming) {
      merged.set(rowKey(r), r);
    }
    // Never drop a row the server sent on `items`: if a key is missing from `merged` (stale
    // client state vs incremental delta), use the server row. Fixes empty table after delete/refresh.
    return items.map((r) => merged.get(rowKey(r)) ?? r);
  }, []);

  useEffect(() => {
    const ws = new WebSocket(wsUrl(authToken));
    wsRef.current = ws;
    ws.onopen = () => {
      setConnected(true);
      setWsError(null);
      ws.send(subscribePayload(pageRef.current, pageSizeRef.current, searchRef.current));
    };
    ws.onclose = () => setConnected(false);
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data as string) as WsBatch;
        if (msg.type === "error" && msg.message) {
          setWsError(msg.message);
          return;
        }
        if (msg.type === "batch" && Array.isArray(msg.items) && typeof msg.total === "number") {
          setWsError(null);
          setTotal(msg.total);
          const batch = msg as WsBatch & { items: RepoRow[]; total: number };
          setRows((prev) =>
            batch.incremental === true && prev.length > 0 ? mergeDelta(prev, batch) : batch.items
          );
        }
      } catch {
        /* ignore */
      }
    };
    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [mergeDelta, authToken]);

  useEffect(() => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      return;
    }
    // Always read latest refs so this matches onopen even if React batches oddly.
    ws.send(subscribePayload(pageRef.current, pageSizeRef.current, searchRef.current));
  }, [page, pageSize, search]);

  return { rows, total, connected, wsError };
}
