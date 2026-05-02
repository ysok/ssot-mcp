import {
  Alert,
  Button,
  Checkbox,
  Code,
  Group,
  PasswordInput,
  Stack,
  Text,
} from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { apiGet, apiPut, type TokenSettingsStatus } from "@/lib/api";
import { FORM_STACK_GAP } from "@/ui/formTokens";

export { IconSettings as IconGear } from "@tabler/icons-react";

type Props = {
  onSaved?: () => void;
};

/** Fixed-length bullets plus last characters (API never sends the full secret). */
function maskTokenDisplay(last4: string): string {
  if (!last4) return "";
  return `${"\u2022".repeat(8)}${last4}`;
}

export function SettingsForm(props: Props) {
  const { onSaved } = props;
  const queryClient = useQueryClient();
  const [github, setGithub] = useState("");
  const [gitlab, setGitlab] = useState("");
  const [hf, setHf] = useState("");
  const [clearGithub, setClearGithub] = useState(false);
  const [clearGitlab, setClearGitlab] = useState(false);
  const [clearHf, setClearHf] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);

  const tokensQuery = useQuery({
    queryKey: ["settings", "tokens"],
    queryFn: () => apiGet<TokenSettingsStatus>("/settings/tokens"),
  });

  const status = tokensQuery.data ?? null;

  const saveMutation = useMutation({
    mutationFn: (body: Record<string, string | null>) => apiPut<{ saved: boolean }>("/settings/tokens", body),
    onSuccess: async () => {
      setGithub("");
      setGitlab("");
      setHf("");
      setClearGithub(false);
      setClearGitlab(false);
      setClearHf(false);
      setErr(null);
      setOk("Saved. Tokens apply to this server immediately; new workflow runs use the updated values.");
      await queryClient.invalidateQueries({ queryKey: ["settings", "tokens"] });
      onSaved?.();
    },
    onError: (e: unknown) => {
      setErr(e instanceof Error ? e.message : String(e));
    },
  });

  function onSave(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErr(null);
    setOk(null);
    const body: Record<string, string | null> = {};
    if (clearGithub) body.github_token = null;
    else if (github.trim()) body.github_token = github.trim();
    if (clearGitlab) body.gitlab_token = null;
    else if (gitlab.trim()) body.gitlab_token = gitlab.trim();
    if (clearHf) body.hf_token = null;
    else if (hf.trim()) body.hf_token = hf.trim();
    if (Object.keys(body).length === 0) {
      setErr("Enter a new token, or choose Remove, before saving.");
      return;
    }
    if (saveMutation.isPending) {
      return;
    }
    saveMutation.mutate(body);
  }

  const pending = saveMutation.isPending;

  return (
    <form onSubmit={onSave}>
      <Stack gap={FORM_STACK_GAP}>
        <Text size="xs">
          Tokens are stored in the API server&apos;s <Code>.env</Code> file (see <Code>SSOT_MCP_DOTENV_PATH</Code> when not
          using the process working directory). Password fields never show the full secret; when a token is stored, only a
          masked suffix appears below. Leave a field empty to keep that token unchanged. Use <strong>Remove</strong> to
          clear a stored token. On save, only fields where you entered a new value (or chose Remove) are updated.
        </Text>
        {tokensQuery.isError ? (
          <Alert color="red" title="Could not load settings">
            {tokensQuery.error instanceof Error ? tokensQuery.error.message : String(tokensQuery.error)}
          </Alert>
        ) : null}
        {status ? (
          <Text size="xs" c="dimmed">
            <Text span fw={600} c={status.github_token_configured ? "teal" : "dimmed"}>
              GitHub: {status.github_token_configured ? "configured" : "not set"}
            </Text>
            {", "}
            <Text span fw={600} c={status.gitlab_token_configured ? "teal" : "dimmed"}>
              GitLab: {status.gitlab_token_configured ? "configured" : "not set"}
            </Text>
            {", "}
            <Text span fw={600} c={status.hf_token_configured ? "teal" : "dimmed"}>
              Hugging Face: {status.hf_token_configured ? "configured" : "not set"}
            </Text>
            .
          </Text>
        ) : null}

        <PasswordInput
          label="GitHub token"
          autoComplete="off"
          spellCheck={false}
          value={github}
          onChange={(e) => {
            setGithub(e.currentTarget.value);
            setClearGithub(false);
          }}
          disabled={clearGithub || pending}
          placeholder={
            status?.github_token_configured && status.github_token_last4
              ? `New token — empty keeps ${maskTokenDisplay(status.github_token_last4)}`
              : "New token (optional)"
          }
        />
        <Checkbox
          label="Remove stored GitHub token"
          checked={clearGithub}
          onChange={(e) => {
            setClearGithub(e.currentTarget.checked);
            if (e.currentTarget.checked) setGithub("");
          }}
          disabled={pending}
        />

        <PasswordInput
          label="GitLab token"
          autoComplete="off"
          spellCheck={false}
          value={gitlab}
          onChange={(e) => {
            setGitlab(e.currentTarget.value);
            setClearGitlab(false);
          }}
          disabled={clearGitlab || pending}
          placeholder={
            status?.gitlab_token_configured && status.gitlab_token_last4
              ? `New token — empty keeps ${maskTokenDisplay(status.gitlab_token_last4)}`
              : "New token (optional)"
          }
        />
        <Checkbox
          label="Remove stored GitLab token"
          checked={clearGitlab}
          onChange={(e) => {
            setClearGitlab(e.currentTarget.checked);
            if (e.currentTarget.checked) setGitlab("");
          }}
          disabled={pending}
        />

        <PasswordInput
          label="Hugging Face token"
          autoComplete="off"
          spellCheck={false}
          value={hf}
          onChange={(e) => {
            setHf(e.currentTarget.value);
            setClearHf(false);
          }}
          disabled={clearHf || pending}
          placeholder={
            status?.hf_token_configured && status.hf_token_last4
              ? `New token — empty keeps ${maskTokenDisplay(status.hf_token_last4)}`
              : "New token (optional)"
          }
        />
        <Checkbox
          label="Remove stored Hugging Face token"
          checked={clearHf}
          onChange={(e) => {
            setClearHf(e.currentTarget.checked);
            if (e.currentTarget.checked) setHf("");
          }}
          disabled={pending}
        />

        {err ? (
          <Alert color="red" title="Save">
            {err}
          </Alert>
        ) : null}
        {ok ? (
          <Alert color="green" title="Saved">
            {ok}
          </Alert>
        ) : null}
        <Group justify="flex-end" mt="xs">
          <Button type="submit" loading={pending}>
            Save
          </Button>
        </Group>
      </Stack>
    </form>
  );
}
