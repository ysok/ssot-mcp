import { Alert, Button, Code, Flex, Select, Stack, Text, TextInput } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  postImportRepoFromUrl,
  postImportRepoParse,
  type GitProviderOption,
  type ImportRepoFromUrlResponse,
} from "@/lib/api";
import { useGitProvidersQuery } from "@/hooks/useGitProvidersQuery";
import { labelForGitProviderSlug } from "@/utils/gitProvider";
import {
  FORM_PROVIDER_SELECT_LAYOUT,
  FORM_STACK_GAP_MOBILE,
  FORM_SUBMIT_BUTTON_LAYOUT,
  FORM_TOOLBAR_FLEX_PROPS,
} from "@/ui/formTokens";

type Props = {
  onSuccess: (org: string, repo: string) => void;
};

export function AddRepoForm(props: Props) {
  const [url, setUrl] = useState("");
  const providersQuery = useGitProvidersQuery();
  const providers: GitProviderOption[] = providersQuery.data ?? [];
  const providersErr =
    providersQuery.error instanceof Error
      ? providersQuery.error.message
      : providersQuery.error
        ? String(providersQuery.error)
        : null;
  const [providerChoice, setProviderChoice] = useState("");
  const [debouncedUrl] = useDebouncedValue(url.trim(), 400);
  const [err, setErr] = useState<string | null>(null);

  const previewQuery = useQuery({
    queryKey: ["import-repo-parse", debouncedUrl, providerChoice],
    queryFn: () =>
      postImportRepoParse(debouncedUrl, providerChoice === "" ? undefined : providerChoice),
    enabled: debouncedUrl.length >= 6,
    retry: false,
  });

  const preview =
    debouncedUrl.length >= 6 && previewQuery.isSuccess ? previewQuery.data : null;
  const previewErr =
    debouncedUrl.length >= 6 && previewQuery.isError
      ? previewQuery.error instanceof Error
        ? previewQuery.error.message
        : String(previewQuery.error)
      : null;

  const addMutation = useMutation({
    mutationFn: () =>
      postImportRepoFromUrl(url.trim(), providerChoice === "" ? undefined : providerChoice),
    onSuccess: (data: ImportRepoFromUrlResponse) => {
      props.onSuccess(data.org, data.repo);
    },
    onError: (e: unknown) => {
      setErr(e instanceof Error ? e.message : String(e));
    },
  });

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErr(null);
    const trimmed = url.trim();
    if (!trimmed) {
      setErr("Enter a repository URL or owner/repo.");
      return;
    }
    if (addMutation.isPending) {
      return;
    }
    addMutation.mutate();
  }

  const autoLabel =
    preview && providerChoice === ""
      ? `Auto (${labelForGitProviderSlug(preview.git_provider || "", providers)})`
      : "Auto-detect";

  return (
    <Stack gap={FORM_STACK_GAP_MOBILE}>
      <Text size="xs">
        Paste a repository URL or GitHub <Code>owner/repo</Code>. Pick the Git host if the URL does not make it
        obvious. Preview updates as you type.
      </Text>
      {providersErr ? (
        <Alert color="red" title="Providers">
          Could not load provider list: {providersErr}
        </Alert>
      ) : null}
      <form onSubmit={submit}>
        <Stack gap={FORM_STACK_GAP_MOBILE}>
          <TextInput
            label="Repository URL"
            w="100%"
            style={{ minWidth: 0 }}
            inputMode="url"
            placeholder="https://github.com/owner/repository or GitLab project URL"
            disabled={addMutation.isPending}
            spellCheck={false}
            autoComplete="off"
            value={url}
            onChange={(e) => setUrl(e.currentTarget.value)}
          />
          {preview ? (
            <Text size="xs" role="status">
              Will import as <strong>{preview.org}</strong> / <strong>{preview.repo}</strong> (
              {labelForGitProviderSlug(preview.git_provider || "", providers)})
            </Text>
          ) : null}
          {previewErr && !preview ? (
            <Alert color="red" title="Preview">
              {previewErr}
            </Alert>
          ) : null}
          {err ? (
            <Alert color="red" title="Add repository">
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
              disabled={addMutation.isPending || providers.length === 0}
              {...FORM_PROVIDER_SELECT_LAYOUT}
            />
            <Button
              type="submit"
              loading={addMutation.isPending}
              disabled={providers.length === 0}
              {...FORM_SUBMIT_BUTTON_LAYOUT}
            >
              Add repository
            </Button>
          </Flex>
        </Stack>
      </form>
    </Stack>
  );
}
