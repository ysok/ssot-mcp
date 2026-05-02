import {
  Alert,
  Button,
  Checkbox,
  Code,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import {
  postImportLocalRepos,
  postScanLocalSources,
  type ImportLocalRepoItem,
  type LocalScanImportableRepo,
  type LocalScanOrg,
  type LocalScanProvider,
  type LocalSourcesScanResponse,
} from "@/lib/api";
import { useGitProvidersQuery } from "@/hooks/useGitProvidersQuery";
import { labelForGitProviderSlug } from "@/utils/gitProvider";
import { FORM_STACK_GAP } from "@/ui/formTokens";

type Props = {
  onImported: (count: number) => void;
};

function rowKey(gitProvider: string, org: string, repo: string): string {
  return `${gitProvider}\0${org}\0${repo}`;
}

export function ScanReposPage(props: Props) {
  const providersQuery = useGitProvidersQuery();
  const gitProviders = providersQuery.data ?? [];

  const scanQuery = useQuery({
    queryKey: ["scan", "local-sources"],
    queryFn: async (): Promise<LocalSourcesScanResponse> => {
      await new Promise((r) => window.setTimeout(r, 120));
      const data = await postScanLocalSources();
      await new Promise((r) => window.setTimeout(r, 80));
      return data;
    },
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [importBusy, setImportBusy] = useState(false);
  const [importErr, setImportErr] = useState<string | null>(null);
  const [importSummary, setImportSummary] = useState<string | null>(null);

  useEffect(() => {
    const data = scanQuery.data;
    if (!data) {
      return;
    }
    const initial = new Set<string>();
    for (const p of data.providers) {
      for (const o of p.organizations) {
        for (const repo of o.importable_repos) {
          initial.add(rowKey(p.git_provider, o.org, repo.name));
        }
      }
    }
    setSelected(initial);
  }, [scanQuery.data]);

  const result = scanQuery.data ?? null;
  const scanError =
    scanQuery.isError && scanQuery.error
      ? scanQuery.error instanceof Error
        ? scanQuery.error.message
        : String(scanQuery.error)
      : null;
  const showProgress = scanQuery.isPending;
  const phaseDone = scanQuery.isSuccess;

  const importableItems: ImportLocalRepoItem[] = useMemo(() => {
    if (!result) return [];
    const out: ImportLocalRepoItem[] = [];
    for (const p of result.providers) {
      for (const o of p.organizations) {
        for (const repo of o.importable_repos) {
          out.push({ org: o.org, repo: repo.name, git_provider: p.git_provider });
        }
      }
    }
    return out;
  }, [result]);

  function toggle(key: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  function selectAllImportable() {
    const next = new Set<string>();
    if (result) {
      for (const p of result.providers) {
        for (const o of p.organizations) {
          for (const repo of o.importable_repos) {
            next.add(rowKey(p.git_provider, o.org, repo.name));
          }
        }
      }
    }
    setSelected(next);
  }

  function clearSelection() {
    setSelected(new Set());
  }

  async function runImport() {
    setImportErr(null);
    setImportSummary(null);
    const repos: ImportLocalRepoItem[] = [];
    if (!result) return;
    for (const p of result.providers) {
      for (const o of p.organizations) {
        for (const repo of o.importable_repos) {
          const k = rowKey(p.git_provider, o.org, repo.name);
          if (selected.has(k)) {
            repos.push({ org: o.org, repo: repo.name, git_provider: p.git_provider });
          }
        }
      }
    }
    if (repos.length === 0) {
      setImportErr("Select at least one repository to import.");
      return;
    }
    setImportBusy(true);
    try {
      const body = await postImportLocalRepos(repos);
      const ok = body.imported_count;
      const bad = body.error_count;
      if (ok > 0 && bad === 0) {
        setImportSummary(null);
        props.onImported(ok);
        return;
      }
      if (ok > 0 && bad > 0) {
        const first = body.errors[0]?.detail ?? "unknown error";
        setImportSummary(`Queued ${ok} repositories; ${bad} failed (first: ${first}).`);
        return;
      }
      const msg = body.errors.map((e) => `${e.org}/${e.repo}: ${e.detail}`).join(" · ") || "Import failed.";
      setImportErr(msg);
    } catch (e) {
      setImportErr(e instanceof Error ? e.message : String(e));
    } finally {
      setImportBusy(false);
    }
  }

  return (
    <Stack gap={FORM_STACK_GAP}>
      <Text size="xs">
        Scans <Code>sources/</Code> on the server (GitHub, GitLab, and custom top-level folders such as <Code>my-git</Code>
        ). Only <strong>new</strong> git trees are listed for import. Set <Code>SSOT_MCP_CUSTOM_GIT_SOURCES</Code> if fresh
        clones need your host&apos;s HTTPS base.
      </Text>

      {showProgress ? (
        <Stack align="flex-start" gap="xs" role="status" aria-live="polite">
          <Text size="xs" fw={600}>
            Scanning disk…
          </Text>
          <Loader size="sm" />
        </Stack>
      ) : null}

      {scanError ? (
        <Alert color="red" title="Scan failed">
          {scanError}
        </Alert>
      ) : null}

      {result && phaseDone ? (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }} spacing="sm">
            <Stack gap={4} p="sm" style={{ border: "1px solid var(--mantine-color-gray-3)", borderRadius: 8 }}>
              <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
                Data root
              </Text>
              <Code>{result.data_root}</Code>
            </Stack>
            <Stack gap={4} p="sm" style={{ border: "1px solid var(--mantine-color-gray-3)", borderRadius: 8 }}>
              <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
                Git repositories
              </Text>
              <Text fw={700}>{result.totals.git_repositories}</Text>
            </Stack>
            <Stack
              gap={4}
              p="sm"
              style={{
                border: "1px solid var(--mantine-color-blue-3)",
                borderRadius: 8,
                background: "var(--mantine-color-blue-0)",
              }}
            >
              <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
                New (importable)
              </Text>
              <Text fw={700}>{result.totals.new_importable}</Text>
            </Stack>
            <Stack gap={4} p="sm" style={{ border: "1px solid var(--mantine-color-gray-3)", borderRadius: 8 }}>
              <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
                Non-git dirs skipped
              </Text>
              <Text fw={700}>{result.totals.non_git_directories_skipped}</Text>
            </Stack>
          </SimpleGrid>
          <Text size="xs" c="dimmed">
            Scanned at <time dateTime={result.scanned_at}>{result.scanned_at}</time>
          </Text>

          {result.providers.map((p: LocalScanProvider) => (
            <Stack key={p.git_provider} gap="sm">
              <Title order={4}>
                {labelForGitProviderSlug(p.git_provider, gitProviders)} <Code>{p.git_provider}</Code>
              </Title>
              {p.organizations.length === 0 ? (
                <Text size="xs">No organization folders found.</Text>
              ) : (
                p.organizations.map((o: LocalScanOrg) => (
                  <Stack
                    key={`${p.git_provider}-${o.org_folder}`}
                    gap="xs"
                    pl="xs"
                    style={{ borderLeft: "2px solid var(--mantine-color-gray-3)" }}
                  >
                    <Group gap="sm" wrap="wrap">
                      <Text size="sm" fw={700}>
                        {o.org}
                      </Text>
                      {o.org_folder !== o.org ? (
                        <Text size="xs" c="dimmed">
                          folder: <Code>{o.org_folder}</Code>
                        </Text>
                      ) : null}
                      <Text size="xs" c="dimmed">
                        {o.repo_count} git · {o.registered_count} registered · {o.new_importable_count} new
                      </Text>
                    </Group>
                    {!o.valid_org && o.org_skip_reason ? (
                      <Alert color="yellow" variant="light" title="Skipped">
                        {o.org_skip_reason}
                      </Alert>
                    ) : null}
                    {o.importable_repos.length > 0 ? (
                      <Table.ScrollContainer minWidth={520} className="table-touch-scroll">
                        <Table striped withTableBorder fz="xs" verticalSpacing="4px">
                          <Table.Thead>
                            <Table.Tr>
                              <Table.Th w={80}>Import</Table.Th>
                              <Table.Th>Repository</Table.Th>
                              <Table.Th>Path</Table.Th>
                            </Table.Tr>
                          </Table.Thead>
                          <Table.Tbody>
                            {o.importable_repos.map((repo: LocalScanImportableRepo) => {
                              const k = rowKey(p.git_provider, o.org, repo.name);
                              return (
                                <Table.Tr key={repo.name}>
                                  <Table.Td>
                                    <Checkbox
                                      checked={selected.has(k)}
                                      onChange={() => toggle(k)}
                                      aria-label={`Import ${o.org}/${repo.name}`}
                                    />
                                  </Table.Td>
                                  <Table.Td>
                                    <Code>{repo.name}</Code>
                                  </Table.Td>
                                  <Table.Td>
                                    <Code fz="xs">{repo.relative_path}</Code>
                                  </Table.Td>
                                </Table.Tr>
                              );
                            })}
                          </Table.Tbody>
                        </Table>
                      </Table.ScrollContainer>
                    ) : o.repo_count > 0 ? (
                      <Text size="xs" c="dimmed">
                        All repositories here are already registered — nothing to import.
                      </Text>
                    ) : (
                      <Text size="xs" c="dimmed">
                        No git repositories in this folder.
                      </Text>
                    )}
                  </Stack>
                ))
              )}
            </Stack>
          ))}

          <Group gap="sm" wrap="wrap" grow>
            <Button type="button" variant="default" onClick={selectAllImportable} disabled={importBusy} style={{ flex: "1 1 140px" }}>
              Select all new
            </Button>
            <Button type="button" variant="default" onClick={clearSelection} disabled={importBusy} style={{ flex: "1 1 140px" }}>
              Clear
            </Button>
            <Button
              type="button"
              onClick={() => void runImport()}
              disabled={importBusy || importableItems.length === 0}
              loading={importBusy}
              style={{ flex: "2 1 200px" }}
            >
              {importBusy ? "Importing…" : `Import selected (${selected.size})`}
            </Button>
          </Group>
          {importErr ? (
            <Alert color="red" title="Import">
              {importErr}
            </Alert>
          ) : null}
          {importSummary ? (
            <Alert color="green" title="Import status">
              {importSummary}
            </Alert>
          ) : null}
        </>
      ) : null}
    </Stack>
  );
}
