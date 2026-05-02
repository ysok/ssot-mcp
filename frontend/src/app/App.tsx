import {
  ActionIcon,
  Alert,
  Anchor,
  AppShell,
  Box,
  Button,
  Code,
  Container,
  Flex,
  Group,
  List,
  Modal,
  Pagination,
  Paper,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import {
  IconAlertCircle,
  IconCircleCheck,
  IconClock,
  IconHelp,
  IconLogout,
  IconRefresh,
  IconTrash,
} from "@tabler/icons-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { AddRepoForm } from "@/components/AddRepoForm";
import { CursorMcpSetupModal } from "@/components/CursorMcpSetupModal";
import { ImportOrgPage } from "@/components/ImportOrgPage";
import { PageLayout } from "@/components/PageLayout";
import { ScanReposPage } from "@/components/ScanReposPage";
import { apiDelete, apiGet, apiPost, type SetupStatus } from "@/lib/api";
import { IconGear, SettingsForm } from "@/components/SettingsForm";
import { SsotMcpLogo } from "@/components/SsotMcpLogo";
import { formatInEastern, parseUtcInstantMs } from "@/utils/formatEastern";
import { FORM_STACK_GAP } from "@/ui/formTokens";
import { useDashboardWs, type RepoRow } from "@/hooks/useDashboardWs";

const PAGE_SIZE = 50;
const ORG_DISPLAY_MAX = 12;

function formatDurationMs(ms: number): string {
  if (!Number.isFinite(ms) || ms < 0) return "—";
  const secTotal = Math.round(ms / 1000);
  const s = secTotal % 60;
  const m = Math.floor(secTotal / 60) % 60;
  const h = Math.floor(secTotal / 3600);
  if (h > 0) return `${h}h ${m}m ${s}s`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

const PREFECT_FLOW_RUN_PATH = "/flow-runs/flow-run";

function buildPrefectFlowRunHref(flowRunId: string | undefined, serverUrl: string | undefined): string {
  const id = (flowRunId || "").trim();
  if (!id) return "";
  const fromEnv = (import.meta.env.VITE_PREFECT_UI_URL as string | undefined)?.trim().replace(/\/$/, "") ?? "";
  if (fromEnv) return `${fromEnv}${PREFECT_FLOW_RUN_PATH}/${id}`;
  if (typeof window !== "undefined" && window.location?.hostname) {
    const proto = window.location.protocol === "https:" ? "https" : "http";
    return `${proto}://${window.location.hostname}:4200${PREFECT_FLOW_RUN_PATH}/${id}`;
  }
  return (serverUrl || "").trim();
}

function StatusIndicator(props: {
  status: string;
  current_step: string;
  onOpenDetail: () => void;
}) {
  const s = props.status.trim().toLowerCase();
  const labelStatus = props.status.trim() || "unknown";
  let color: string | undefined;
  let children: ReactNode;
  if (s === "completed") {
    color = "green";
    children = <IconCircleCheck size={18} stroke={1.75} />;
  } else if (s === "failed") {
    color = "red";
    children = <IconAlertCircle size={18} stroke={1.75} />;
  } else if (s === "running") {
    color = undefined;
    children = (
      <img
        className="status-running-gif"
        src={`${import.meta.env.BASE_URL}status-running-relay.gif`}
        alt=""
        width={20}
        height={20}
        decoding="async"
        draggable={false}
        aria-hidden
      />
    );
  } else if (s === "pending") {
    color = "yellow";
    children = <IconClock size={18} stroke={1.75} />;
  } else {
    color = "gray";
    children = <IconHelp size={18} stroke={1.75} />;
  }
  return (
    <ActionIcon
      variant="light"
      color={color}
      radius="xl"
      size="md"
      onClick={props.onOpenDetail}
      aria-label={`Open run status and timing — ${labelStatus}, step ${(props.current_step || "").trim() || "unknown"}`}
    >
      {children}
    </ActionIcon>
  );
}

function shortenOrgDisplay(org: string, maxLen = ORG_DISPLAY_MAX): string {
  const t = org.trim();
  if (t.length <= maxLen) return t;
  return `${t.slice(0, Math.max(1, maxLen - 1))}…`;
}

function githubRepositoryUrl(org: string, repo: string): string {
  const o = org.trim();
  const n = repo.trim();
  if (!o || !n) return "#";
  return `https://github.com/${encodeURIComponent(o)}/${encodeURIComponent(n)}`;
}

function repositoryRowHref(r: RepoRow): string {
  const w = (r.web_url || "").trim();
  if (w) return w;
  return githubRepositoryUrl(r.org, r.name);
}

type RunStatusModalPayload = {
  org: string;
  name: string;
  status: string;
  current_step: string;
  created_at?: string;
  queued_at?: string;
  updated_at?: string;
  workflow_started_at?: string;
  flow_run_id?: string;
  prefect_flow_run_url?: string;
  error?: RepoRow["error"] | null;
};

function processTimeLabel(statusNorm: string): string {
  if (statusNorm === "failed") return "Process time (clone → error)";
  if (statusNorm === "completed") return "Process time (clone → finished)";
  return "Process time (clone → now)";
}

function RunStatusModal(props: { payload: RunStatusModalPayload | null; onClose: () => void }) {
  const { payload, onClose } = props;
  const fullScreen = useMediaQuery("(max-width: 36em)");
  if (!payload) return null;
  const { org, name, status, current_step, created_at, queued_at, updated_at, workflow_started_at, prefect_flow_run_url, flow_run_id, error } =
    payload;
  const prefectHref = buildPrefectFlowRunHref(flow_run_id, prefect_flow_run_url);
  const now = Date.now();
  const q = parseUtcInstantMs(queued_at) ?? parseUtcInstantMs(created_at);
  const u = parseUtcInstantMs(updated_at);
  const w = parseUtcInstantMs(workflow_started_at);
  const st = status.trim().toLowerCase();
  const rows: { label: string; value: string }[] = [
    { label: "Status", value: status },
    { label: "Current step", value: (current_step || "—").trim() },
  ];
  if (q != null) rows.push({ label: "Queued at", value: formatInEastern(q) });
  if (w != null) rows.push({ label: "Clone started", value: formatInEastern(w) });
  if (st === "pending" && q != null) {
    rows.push({ label: "Queued time spent", value: formatDurationMs(now - q) });
  }
  if (st === "running") {
    if (w != null && q != null) {
      rows.push({ label: "Queued time spent", value: formatDurationMs(Math.max(0, w - q)) });
      rows.push({ label: processTimeLabel(st), value: formatDurationMs(Math.max(0, now - w)) });
    } else if (q != null) {
      rows.push({ label: "Queued time spent", value: formatDurationMs(now - q) });
      rows.push({ label: processTimeLabel(st), value: "—" });
    }
    if (u != null && u <= now) {
      rows.push({ label: "On current step (~)", value: formatDurationMs(now - u) });
    }
  }
  if ((st === "completed" || st === "failed") && u != null) {
    rows.push({ label: st === "failed" ? "Last updated (error)" : "Finished at", value: formatInEastern(u) });
    if (w != null && q != null) {
      rows.push({ label: "Queued time spent", value: formatDurationMs(Math.max(0, w - q)) });
      rows.push({ label: processTimeLabel(st), value: formatDurationMs(Math.max(0, u - w)) });
    } else if (q != null) {
      rows.push({ label: "Queued time spent", value: "—" });
      rows.push({ label: processTimeLabel(st), value: "—" });
    }
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={`Run status — ${org}/${name}`}
      size="lg"
      fullScreen={Boolean(fullScreen)}
    >
      <Stack gap="xs">
        <Text size="xs">
          Clock times are <strong>US Eastern</strong> (America/New_York, EST/EDT). <strong>Queued time spent</strong> is
          from when this run was queued (import or <strong>Retry</strong>) until clone starts. <strong>Process time</strong>{" "}
          is from clone start through finish or error. &quot;—&quot; means the clone start was not recorded for this run.
        </Text>
        <Table variant="vertical" layout="fixed" withTableBorder style={{ width: "100%", tableLayout: "fixed" }}>
          <Table.Tbody>
            {rows.map((r) => (
              <Table.Tr key={r.label}>
                <Table.Th miw={100} style={{ width: "38%", maxWidth: 200 }}>
                  {r.label}
                </Table.Th>
                <Table.Td style={{ wordBreak: "break-word" }}>{r.value}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
        {prefectHref ? (
          <Anchor href={prefectHref} target="_blank" rel="noopener noreferrer" size="xs">
            Open flow run in Prefect
          </Anchor>
        ) : (flow_run_id || "").trim() ? (
          <Text size="xs" c="dimmed">
            Flow run ID: <Code>{(flow_run_id || "").trim()}</Code> — set VITE_PREFECT_UI_URL when Prefect is not on this
            host:4200.
          </Text>
        ) : null}
        {error?.message ? (
          <Stack gap={4}>
            <Title order={6}>Error</Title>
            {error.code ? (
              <Text size="xs">
                <strong>Code:</strong> {error.code}
              </Text>
            ) : null}
            <Text size="xs">{error.message?.trim() || "Unknown error"}</Text>
            {error.detail ? (
              <Box component="details" style={{ cursor: "pointer" }}>
                <Text component="summary" size="xs" mb={4}>
                  Technical detail
                </Text>
                <Code block>{error.detail}</Code>
              </Box>
            ) : null}
          </Stack>
        ) : null}
      </Stack>
    </Modal>
  );
}

const WORKFLOW_PIPELINE_STEPS: readonly { id: string; label: string; detail: string }[] = [
  { id: "queued", label: "Queued", detail: "Waiting for the worker to start the flow run." },
  { id: "clone", label: "Clone", detail: "Clone or pull the repository over HTTPS." },
  { id: "chunk", label: "Chunk", detail: "Parse sources and write chunk manifests for embedding." },
  { id: "embed", label: "Embed", detail: "Encode chunks and upsert vectors into Chroma (semantic search)." },
  { id: "index", label: "Index", detail: "Build Zoekt shards for lexical search over the repo." },
  { id: "cross_deps", label: "Cross-deps", detail: "Materialize cross-repository dependency edges for the organization." },
  { id: "complete", label: "Complete", detail: "All steps finished; the row shows as completed." },
];

function WorkflowStepsModal(props: { open: boolean; onClose: () => void }) {
  const fullScreen = useMediaQuery("(max-width: 36em)");
  return (
    <Modal
      opened={props.open}
      onClose={props.onClose}
      title="Repository processing steps"
      size="md"
      fullScreen={Boolean(fullScreen)}
    >
      <Stack gap="xs">
        <Text size="xs">
          Each repository runs through these steps <strong>in order</strong> inside one Prefect flow. The table
          &quot;Step&quot; column shows where the run is now (or last reached before an error).
        </Text>
        <List type="ordered" spacing={4} size="xs">
          {WORKFLOW_PIPELINE_STEPS.map((s, i) => (
            <List.Item key={s.id}>
              <Group gap="xs" wrap="wrap" align="flex-start">
                <Text span fw={700}>
                  {i + 1}.
                </Text>
                <div style={{ minWidth: 0, flex: "1 1 12rem" }}>
                  <Group gap="xs" wrap="wrap">
                    <Text span fw={600}>
                      {s.label}
                    </Text>
                    <Code>{s.id}</Code>
                  </Group>
                  <Text size="xs" c="dimmed">
                    {s.detail}
                  </Text>
                </div>
              </Group>
            </List.Item>
          ))}
        </List>
      </Stack>
    </Modal>
  );
}

function repoRowKey(org: string, name: string): string {
  return `${org}/${name}`;
}

function repoRowToRunPayload(r: RepoRow): RunStatusModalPayload {
  return {
    org: r.org,
    name: r.name,
    status: r.status,
    current_step: r.current_step,
    created_at: r.created_at,
    queued_at: r.queued_at,
    updated_at: r.updated_at,
    workflow_started_at: r.workflow_started_at,
    flow_run_id: r.flow_run_id,
    prefect_flow_run_url: r.prefect_flow_run_url,
    error: r.error,
  };
}

type RetrySnapshot = { status: string; updatedAt: string };

type AppProps = {
  authToken: string;
  onLogout?: () => void;
};

function DashboardHome(props: { authToken: string }) {
  const { authToken } = props;
  const [searchParams, setSearchParams] = useSearchParams();
  const pageFromUrl = useMemo(() => {
    const p = parseInt(searchParams.get("page") || "1", 10);
    return Number.isFinite(p) && p >= 1 ? p : 1;
  }, [searchParams]);
  const qFromUrl = searchParams.get("q") ?? "";
  const repoSearch = qFromUrl.trim();

  const [repoSearchInput, setRepoSearchInput] = useState(qFromUrl);
  const [retryLocks, setRetryLocks] = useState<Map<string, RetrySnapshot>>(() => new Map());
  const { rows, total, connected, wsError } = useDashboardWs(pageFromUrl, PAGE_SIZE, repoSearch, authToken);

  const totalPages = useMemo(() => Math.max(1, Math.ceil(total / PAGE_SIZE) || 1), [total]);

  useEffect(() => {
    setRepoSearchInput(qFromUrl);
  }, [qFromUrl]);

  useEffect(() => {
    if (total <= 0) return;
    const maxPage = Math.max(1, Math.ceil(total / PAGE_SIZE) || 1);
    if (pageFromUrl <= maxPage) return;
    setSearchParams(
      (prev: URLSearchParams) => {
        const p = new URLSearchParams(prev);
        if (maxPage <= 1) p.delete("page");
        else p.set("page", String(maxPage));
        return p;
      },
      { replace: true },
    );
  }, [total, pageFromUrl, setSearchParams]);

  useEffect(() => {
    const next = repoSearchInput.trim();
    if (next === repoSearch) return;
    const t = window.setTimeout(() => {
      setSearchParams(
        (prev: URLSearchParams) => {
          const p = new URLSearchParams(prev);
          p.delete("page");
          if (next) p.set("q", next);
          else p.delete("q");
          return p;
        },
        { replace: true },
      );
    }, 300);
    return () => window.clearTimeout(t);
  }, [repoSearchInput, repoSearch, setSearchParams]);

  function applyRepoSearch() {
    const next = repoSearchInput.trim();
    setSearchParams(
      (prev: URLSearchParams) => {
        const p = new URLSearchParams(prev);
        p.delete("page");
        if (next) p.set("q", next);
        else p.delete("q");
        return p;
      },
      { replace: true },
    );
  }

  function setPageUrl(nextPage: number) {
    setSearchParams(
      (prev: URLSearchParams) => {
        const p = new URLSearchParams(prev);
        if (nextPage <= 1) p.delete("page");
        else p.set("page", String(nextPage));
        return p;
      },
      { replace: false },
    );
  }

  useEffect(() => {
    setRetryLocks((prev) => {
      if (prev.size === 0) return prev;
      const next = new Map(prev);
      let changed = false;
      for (const [key, snap] of prev) {
        const slash = key.indexOf("/");
        const o = slash >= 0 ? key.slice(0, slash) : key;
        const n = slash >= 0 ? key.slice(slash + 1) : "";
        const row = rows.find((r) => r.org === o && r.name === n);
        if (!row) {
          next.delete(key);
          changed = true;
          continue;
        }
        if (row.status !== snap.status || row.updated_at !== snap.updatedAt) {
          next.delete(key);
          changed = true;
        }
      }
      return changed ? next : prev;
    });
  }, [rows]);

  async function retryRepo(org: string, name: string, gitProvider = "github") {
    const key = repoRowKey(org, name);
    const row = rows.find((r) => r.org === org && r.name === name);
    const snap: RetrySnapshot = {
      status: row?.status ?? "",
      updatedAt: row?.updated_at ?? "",
    };
    setRetryLocks((prev) => new Map(prev).set(key, snap));
    notifications.show({
      color: "green",
      message: `Retry queued for repository ${org}/${name}. It will re-run the workflow when the worker picks it up.`,
    });
    try {
      await apiPost(
        `/repositories/${encodeURIComponent(name)}/retry?org=${encodeURIComponent(org)}&git_provider=${encodeURIComponent(gitProvider)}`,
        {},
      );
    } catch (e) {
      setRetryLocks((prev) => {
        const next = new Map(prev);
        next.delete(key);
        return next;
      });
      notifications.show({
        color: "red",
        message: e instanceof Error ? e.message : String(e),
      });
    }
  }

  async function deleteRepo(org: string, name: string, status: string, gitProvider = "github") {
    const st = status.trim().toLowerCase();
    const msg =
      st === "running" || st === "pending"
        ? `Delete ${org}/${name}? A workflow may be active or queued — the server will try to cancel it first, then remove all data for this repository.`
        : `Delete ${org}/${name}?`;
    if (!confirm(msg)) return;
    try {
      await apiDelete(
        `/repositories/${encodeURIComponent(name)}?org=${encodeURIComponent(org)}&git_provider=${encodeURIComponent(gitProvider)}`,
      );
      notifications.show({ color: "green", message: `Removed ${org}/${name}.` });
    } catch (e) {
      notifications.show({
        color: "red",
        title: "Delete failed",
        message: e instanceof Error ? e.message : String(e),
      });
    }
  }

  return (
    <Stack gap={FORM_STACK_GAP}>
      <Text size="xs" c="dimmed">
        Live repository table (WebSocket). {connected ? "Connected." : "Disconnected."}
        {wsError ? ` ${wsError}` : ""}
      </Text>
      <Group justify="flex-end" wrap="nowrap" gap={4}>
        <Button
          component={Link}
          to="/import"
          variant="default"
          miw={100}
          w={100}
          px={6}
          style={{ flexShrink: 0 }}
          styles={{ label: { whiteSpace: "nowrap" } }}
        >
          Import
        </Button>
        <Button
          component={Link}
          to="/repositories/new"
          variant="default"
          miw={100}
          w={100}
          px={6}
          style={{ flexShrink: 0 }}
          styles={{ label: { whiteSpace: "nowrap" } }}
        >
          Add Repos
        </Button>
        <Button
          component={Link}
          to="/repositories/scan"
          variant="default"
          miw={100}
          w={100}
          px={6}
          style={{ flexShrink: 0 }}
          styles={{ label: { whiteSpace: "nowrap" } }}
        >
          Scan Repo
        </Button>
      </Group>
      <Flex direction={{ base: "column", sm: "row" }} gap="xs" align={{ sm: "flex-end" }} wrap="nowrap">
        <TextInput
          style={{ flex: "1 1 auto", minWidth: 0, width: "100%" }}
          type="search"
          label="Filter"
          placeholder="Org, repo name, or GitHub URL — updates as you type (or Enter)"
          value={repoSearchInput}
          onChange={(e) => setRepoSearchInput(e.currentTarget.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              applyRepoSearch();
            }
          }}
          aria-label="Filter repositories by organization, name, or GitHub URL"
          autoComplete="off"
        />
        <Button
          variant="default"
          onClick={() => applyRepoSearch()}
          w={{ base: "100%", sm: "auto" }}
          miw={76}
          px="sm"
          style={{ flexShrink: 0 }}
          styles={{ label: { whiteSpace: "nowrap" } }}
        >
          Search
        </Button>
      </Flex>

      <RepoTable
        rows={rows}
        filterActive={Boolean(repoSearch)}
        retryLocks={retryLocks}
        onRetry={(o, n, gp) => void retryRepo(o, n, gp)}
        onDelete={(o, n, st, gp) => void deleteRepo(o, n, st, gp)}
      />

      <Stack gap={4} align="center">
        <Pagination total={totalPages} value={pageFromUrl} onChange={setPageUrl} size="xs" disabled={total === 0} />
        <Text size="xs" c="dimmed" ta="center" maw="100%">
          Page {pageFromUrl} / {totalPages} ({total} repos)
        </Text>
      </Stack>
    </Stack>
  );
}

function RepoTable(props: {
  rows: RepoRow[];
  filterActive: boolean;
  retryLocks: Map<string, RetrySnapshot>;
  onRetry: (org: string, name: string, gitProvider: string) => void;
  onDelete: (org: string, name: string, status: string, gitProvider: string) => void;
}) {
  const { rows, filterActive, retryLocks, onRetry, onDelete } = props;
  const [runModal, setRunModal] = useState<RunStatusModalPayload | null>(null);
  const [pipelineModalOpen, setPipelineModalOpen] = useState(false);
  const showWideTable = useMediaQuery("(min-width: 48em)");

  const openRunModal = (p: RunStatusModalPayload) => {
    setPipelineModalOpen(false);
    setRunModal(p);
  };

  const emptyMessage = filterActive
    ? "No repositories match your search. Try another organization, name, or URL fragment."
    : "No repositories yet. Import an organization, use Add repo, or wait for queued imports to finish.";

  return (
    <>
      <Text size="xs" mb={4}>
        <Button variant="subtle" size="compact-xs" p={0} onClick={() => setPipelineModalOpen(true)}>
          Processing steps
        </Button>
        <Text span size="xs" c="dimmed">
          {" "}
          — from queue to finish
        </Text>
      </Text>

      {showWideTable ? (
        <Table.ScrollContainer minWidth={680} className="table-touch-scroll">
          <Table striped highlightOnHover withTableBorder verticalSpacing="4px" fz="xs">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Repository</Table.Th>
                <Table.Th>Organization</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th>
                  <Button
                    variant="subtle"
                    size="compact-xs"
                    p={0}
                    onClick={() => {
                      setRunModal(null);
                      setPipelineModalOpen(true);
                    }}
                  >
                    Step
                  </Button>
                </Table.Th>
                <Table.Th>Updated (ET)</Table.Th>
                <Table.Th style={{ width: 100 }}>Actions</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.length === 0 ? (
                <Table.Tr>
                  <Table.Td colSpan={6}>
                    <Text size="sm" c="dimmed">
                      {emptyMessage}
                    </Text>
                  </Table.Td>
                </Table.Tr>
              ) : (
                rows.map((r) => (
                  <Table.Tr key={`${r.org}/${r.name}`}>
                    <Table.Td>
                      <Anchor href={repositoryRowHref(r)} target="_blank" rel="noopener noreferrer" size="sm" lineClamp={1}>
                        {r.name}
                      </Anchor>
                    </Table.Td>
                    <Table.Td>
                      <Text size="sm" lineClamp={1} title={r.org}>
                        {shortenOrgDisplay(r.org)}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      <StatusIndicator
                        status={r.status}
                        current_step={r.current_step}
                        onOpenDetail={() => openRunModal(repoRowToRunPayload(r))}
                      />
                    </Table.Td>
                    <Table.Td>
                      <Text size="sm" lineClamp={1} title={r.current_step}>
                        {r.current_step}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      <Text size="xs" c="dimmed" title={r.updated_at ? `${r.updated_at} (ISO from server)` : undefined}>
                        {formatInEastern(r.updated_at)}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      <Group gap={4} wrap="nowrap">
                        <ActionIcon
                          variant="subtle"
                          size="sm"
                          aria-label="Retry"
                          disabled={retryLocks.has(repoRowKey(r.org, r.name))}
                          onClick={() => onRetry(r.org, r.name, r.git_provider || "github")}
                        >
                          <IconRefresh size={16} />
                        </ActionIcon>
                        <ActionIcon
                          variant="subtle"
                          size="sm"
                          color="red"
                          aria-label="Delete"
                          onClick={() => onDelete(r.org, r.name, r.status, r.git_provider || "github")}
                        >
                          <IconTrash size={16} />
                        </ActionIcon>
                      </Group>
                    </Table.Td>
                  </Table.Tr>
                ))
              )}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      ) : rows.length === 0 ? (
        <Text size="sm" c="dimmed">
          {emptyMessage}
        </Text>
      ) : (
        <Stack gap={4}>
          {rows.map((r) => (
            <Paper key={`${r.org}/${r.name}`} withBorder p="xs" radius="sm">
              <Stack gap={4}>
                <Group justify="space-between" align="flex-start" wrap="nowrap" gap="xs">
                  <Stack gap={2} miw={0} style={{ flex: 1 }}>
                    <Anchor
                      href={repositoryRowHref(r)}
                      target="_blank"
                      rel="noopener noreferrer"
                      size="sm"
                      fw={600}
                      style={{ wordBreak: "break-word" }}
                    >
                      {r.name}
                    </Anchor>
                    <Text size="xs" c="dimmed" style={{ wordBreak: "break-word" }} title={r.org}>
                      {r.org}
                    </Text>
                  </Stack>
                  <Group gap={4} wrap="nowrap" style={{ flexShrink: 0 }}>
                    <ActionIcon
                      variant="subtle"
                      size="sm"
                      aria-label="Retry"
                      disabled={retryLocks.has(repoRowKey(r.org, r.name))}
                      onClick={() => onRetry(r.org, r.name, r.git_provider || "github")}
                    >
                      <IconRefresh size={16} />
                    </ActionIcon>
                    <ActionIcon
                      variant="subtle"
                      size="sm"
                      color="red"
                      aria-label="Delete"
                      onClick={() => onDelete(r.org, r.name, r.status, r.git_provider || "github")}
                    >
                      <IconTrash size={16} />
                    </ActionIcon>
                  </Group>
                </Group>
                <Group align="flex-start" wrap="nowrap" gap="xs">
                  <StatusIndicator
                    status={r.status}
                    current_step={r.current_step}
                    onOpenDetail={() => openRunModal(repoRowToRunPayload(r))}
                  />
                  <Stack gap={2} miw={0} style={{ flex: 1 }}>
                    <Text size="xs" c="dimmed">
                      Step — tap status for timing
                    </Text>
                    <Text size="xs" style={{ wordBreak: "break-word" }}>
                      {(r.current_step || "—").trim() || "—"}
                    </Text>
                  </Stack>
                </Group>
                <Text size="xs" c="dimmed">
                  Updated (ET): {formatInEastern(r.updated_at)}
                </Text>
              </Stack>
            </Paper>
          ))}
        </Stack>
      )}

      <RunStatusModal payload={runModal} onClose={() => setRunModal(null)} />
      <WorkflowStepsModal open={pipelineModalOpen} onClose={() => setPipelineModalOpen(false)} />
    </>
  );
}

export function App(props: AppProps) {
  const { authToken, onLogout } = props;
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const showFullNavLabels = useMediaQuery("(min-width: 36em)");
  const setupQuery = useQuery({
    queryKey: ["auth", "setup-status"],
    queryFn: () => apiGet<SetupStatus>("/auth/setup-status"),
    staleTime: 30_000,
    retry: false,
  });
  const setupStatus = setupQuery.data ?? null;
  const [mcpSetupOpen, setMcpSetupOpen] = useState(false);
  const isMainWide = location.pathname === "/" || location.pathname === "/repositories/scan";

  useEffect(() => {
    if (!setupStatus) return;
    if (setupStatus.core_tokens_ok) return;
    if (location.pathname === "/settings") return;
    navigate("/settings", { replace: true });
  }, [setupStatus, location.pathname, navigate]);

  const failedChecks = setupStatus?.checks.filter((c) => !c.ok) ?? [];

  return (
    <AppShell
      header={{ height: 48 }}
      padding={{ base: "xs", sm: "sm" }}
      styles={{
        main: {
          paddingBottom: "max(var(--mantine-spacing-xs), env(safe-area-inset-bottom, 0px))",
        },
      }}
    >
      <AppShell.Header
        px={{ base: "xs", sm: "sm" }}
        py="xs"
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "var(--mantine-spacing-xs)",
          flexWrap: "nowrap",
          minHeight: 48,
        }}
      >
        <Anchor component={Link} to="/" underline="never" c="inherit" style={{ minWidth: 0 }}>
          <Group gap="xs" wrap="nowrap" style={{ minWidth: 0 }}>
            <SsotMcpLogo style={{ width: 32, height: 32, flexShrink: 0 }} />
            <Text fw={700} size="xs" visibleFrom="sm" style={{ whiteSpace: "nowrap" }}>
              SSOT-MCP
            </Text>
          </Group>
        </Anchor>
        <Group gap={4} wrap="nowrap" style={{ flexShrink: 0 }}>
          <Anchor
            href="#cursor-mcp-setup"
            size="xs"
            fz={{ base: "xs", sm: "xs" }}
            onClick={(e) => {
              e.preventDefault();
              setMcpSetupOpen(true);
            }}
            style={{ whiteSpace: "nowrap" }}
          >
            {showFullNavLabels ? "Cursor MCP setup" : "MCP setup"}
          </Anchor>
          <ActionIcon component={Link} to="/settings" variant="subtle" size="md" aria-label="Settings" title="Settings">
            <IconGear size={18} />
          </ActionIcon>
          {onLogout ? (
            <ActionIcon variant="subtle" size="md" aria-label="Sign out" title="Sign out" onClick={() => onLogout()}>
              <IconLogout size={18} />
            </ActionIcon>
          ) : null}
        </Group>
      </AppShell.Header>

      <AppShell.Main>
        {setupStatus && (!setupStatus.all_required_ok || setupStatus.any_warnings) ? (
          <Alert
            mb="sm"
            color={setupStatus.all_required_ok ? "yellow" : "red"}
            title={setupStatus.all_required_ok ? "Optional configuration" : "Configuration required"}
          >
            <Text size="xs" mb={4}>
              {!setupStatus.core_tokens_ok
                ? "Add your Git (GitHub and/or GitLab) and Hugging Face tokens in Settings (or .env), then save. The dashboard stays on Settings until both are set."
                : setupStatus.all_required_ok
                  ? "Some recommended environment variables are missing. The dashboard may work with reduced features."
                  : "Update the API server `.env` (or container environment) with the variables below, then restart the API process so changes take effect."}
            </Text>
            <List size="xs" spacing={4}>
              {failedChecks.map((c) => (
                <List.Item key={c.id}>
                  <Text span tt="uppercase" fz="xs" fw={700} c={c.severity === "warning" ? "yellow" : "red"} mr="xs">
                    {c.severity}
                  </Text>
                  {c.env_var ? (
                    <>
                      <Code>{c.env_var}</Code> is not set.{" "}
                    </>
                  ) : (
                    <>
                      <strong>{c.title}</strong>{" "}
                    </>
                  )}
                  {c.detail}
                </List.Item>
              ))}
            </List>
          </Alert>
        ) : null}

        <Container size={isMainWide ? "xl" : "md"} px={0}>
          <Routes>
            <Route path="/" element={<DashboardHome authToken={authToken} />} />
            <Route
              path="/import"
              element={
                <ImportOrgPage
                  onBack={() => navigate("/")}
                  onSuccess={(org, count) => {
                    navigate("/", { replace: true });
                    notifications.show({
                      color: "green",
                      message: `Queued ${count} repositories for “${org}”. They will appear in the table as workers process them.`,
                    });
                  }}
                />
              }
            />
            <Route
              path="/repositories/new"
              element={
                <PageLayout title="Add Repos" onBack={() => navigate("/")} dense>
                  <AddRepoForm
                    onSuccess={(org, repo) => {
                      navigate("/", { replace: true });
                      notifications.show({
                        color: "green",
                        message: `Queued ${org}/${repo}. It will appear in the table as the worker processes it.`,
                      });
                    }}
                  />
                </PageLayout>
              }
            />
            <Route
              path="/repositories/scan"
              element={
                <PageLayout title="Scan Repo" onBack={() => navigate("/")} wide>
                  <ScanReposPage
                    onImported={(n) => {
                      navigate("/", { replace: true });
                      notifications.show({
                        color: "green",
                        message:
                          n === 1
                            ? "Queued 1 local repository. It will appear in the table as the worker processes it."
                            : `Queued ${n} local repositories. They will appear in the table as the worker processes them.`,
                      });
                    }}
                  />
                </PageLayout>
              }
            />
            <Route
              path="/settings"
              element={
                <PageLayout
                  title="Settings"
                  onBack={() => navigate("/")}
                  showBack={Boolean(setupStatus?.core_tokens_ok)}
                >
                  <SettingsForm
                    onSaved={() => {
                      void queryClient.invalidateQueries({ queryKey: ["auth", "setup-status"] });
                    }}
                  />
                </PageLayout>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Container>
      </AppShell.Main>

      <CursorMcpSetupModal open={mcpSetupOpen} onClose={() => setMcpSetupOpen(false)} />
    </AppShell>
  );
}
