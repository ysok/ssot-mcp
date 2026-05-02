import { Alert, Button, Flex, Select, Stack, Text, TextInput } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  postImportOrg,
  postImportOrgParse,
  type GitProviderOption,
  type ImportOrgResponse,
} from "@/lib/api";
import { useGitProvidersQuery } from "@/hooks/useGitProvidersQuery";
import { labelForGitProviderSlug } from "@/utils/gitProvider";
import { PageLayout } from "@/components/PageLayout";
import { parseGithubOrgInput } from "@/utils/parseGithubOrg";
import {
  FORM_PROVIDER_SELECT_LAYOUT,
  FORM_STACK_GAP_MOBILE,
  FORM_SUBMIT_BUTTON_LAYOUT,
  FORM_TOOLBAR_FLEX_PROPS,
} from "@/ui/formTokens";

type Props = {
  onBack: () => void;
  onSuccess: (org: string, count: number) => void;
};

export function ImportOrgPage(props: Props) {
  const [orgInput, setOrgInput] = useState("");
  const providersQuery = useGitProvidersQuery();
  const providers: GitProviderOption[] = providersQuery.data ?? [];
  const providersErr =
    providersQuery.error instanceof Error
      ? providersQuery.error.message
      : providersQuery.error
        ? String(providersQuery.error)
        : null;
  const [providerChoice, setProviderChoice] = useState("");
  const [debouncedOrg] = useDebouncedValue(orgInput.trim(), 400);
  const [err, setErr] = useState<string | null>(null);

  const parseQuery = useQuery({
    queryKey: ["import-org-parse", debouncedOrg, providerChoice],
    queryFn: () =>
      postImportOrgParse(debouncedOrg, providerChoice === "" ? undefined : providerChoice),
    enabled: debouncedOrg.length >= 2,
    retry: false,
  });

  const parseHint =
    debouncedOrg.length >= 2 && parseQuery.isSuccess ? parseQuery.data : null;
  const parseErr =
    debouncedOrg.length >= 2 && parseQuery.isError
      ? parseQuery.error instanceof Error
        ? parseQuery.error.message
        : String(parseQuery.error)
      : null;

  const importMutation = useMutation({
    mutationFn: () =>
      postImportOrg(orgInput.trim(), providerChoice === "" ? undefined : providerChoice),
    onSuccess: (data: ImportOrgResponse) => {
      setOrgInput(data.org);
      props.onSuccess(data.org, data.count);
    },
    onError: (e: unknown) => {
      setErr(e instanceof Error ? e.message : String(e));
    },
  });

  function resolveOrgFromField(): void {
    const raw = orgInput.trim();
    if (!raw) {
      throw new Error("Organization is empty");
    }
    const forceGithubParse = providers.some(
      (p) => p.slug === providerChoice && p.force_github_org_client_parse,
    );
    if (forceGithubParse) {
      parseGithubOrgInput(orgInput);
    }
  }

  function importOrg() {
    setErr(null);
    try {
      resolveOrgFromField();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      return;
    }
    if (importMutation.isPending) {
      return;
    }
    importMutation.mutate();
  }

  function onSubmitForm(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void importOrg();
  }

  const autoLabel =
    parseHint && providerChoice === ""
      ? `Auto (${labelForGitProviderSlug(parseHint.git_provider, providers)})`
      : "Auto-detect";

  return (
    <PageLayout title="Import" onBack={props.onBack} wide dense>
      <Stack gap={FORM_STACK_GAP_MOBILE}>
        <Text size="xs">
          Paste a GitHub org, GitLab group, Bitbucket workspace, or Gitea org/user URL. Choose the Git host if the URL
          is ambiguous. Repositories are queued for the full ingest pipeline.
        </Text>
        {providersErr ? (
          <Alert color="red" title="Providers">
            Could not load provider list: {providersErr}
          </Alert>
        ) : null}
        <form onSubmit={onSubmitForm}>
          <Stack gap={FORM_STACK_GAP_MOBILE}>
            <TextInput
              label="Organization or URL"
              w="100%"
              style={{ minWidth: 0 }}
              placeholder="https://github.com/your-org or GitLab group URL"
              value={orgInput}
              onChange={(e) => setOrgInput(e.currentTarget.value)}
              disabled={importMutation.isPending}
              spellCheck={false}
              autoComplete="off"
            />
            {parseHint && !parseErr ? (
              <Text size="xs" role="status">
                Resolves as <strong>{parseHint.org}</strong> on{" "}
                <strong>{labelForGitProviderSlug(parseHint.git_provider, providers)}</strong>
              </Text>
            ) : null}
            {parseErr && !parseHint ? (
              <Alert color="red" title="Preview">
                {parseErr}
              </Alert>
            ) : null}
            {err ? (
              <Alert color="red" title="Import">
                {err}
              </Alert>
            ) : null}
            <Flex {...FORM_TOOLBAR_FLEX_PROPS}>
              <Select
                label="Git provider"
                aria-label="Git provider"
                data={[
                  { value: "", label: autoLabel },
                  ...providers.map((p) => ({ value: p.slug, label: p.label })),
                ]}
                value={providerChoice}
                onChange={(v) => setProviderChoice(v ?? "")}
                disabled={importMutation.isPending || providers.length === 0}
                {...FORM_PROVIDER_SELECT_LAYOUT}
              />
              <Button
                type="submit"
                disabled={importMutation.isPending || providers.length === 0}
                loading={importMutation.isPending}
                {...FORM_SUBMIT_BUTTON_LAYOUT}
              >
                Import
              </Button>
            </Flex>
          </Stack>
        </form>
      </Stack>
    </PageLayout>
  );
}
