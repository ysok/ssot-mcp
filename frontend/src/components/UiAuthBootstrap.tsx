import { Alert, Button, Center, Code, Group, Paper, PasswordInput, Stack, Text, TextInput, Title } from "@mantine/core";
import { useState } from "react";
import { postUiBootstrap } from "@/lib/api";
import { SsotMcpLogo } from "@/components/SsotMcpLogo";
import { FORM_STACK_GAP } from "@/ui/formTokens";

type Props = {
  onBootstrapped: () => void | Promise<void>;
};

export function UiAuthBootstrap(props: Props) {
  const { onBootstrapped } = props;
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    if (password !== passwordConfirm) {
      setErr("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await postUiBootstrap(username.trim(), password);
      await onBootstrapped();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : String(ex));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Center mih="100dvh" p={{ base: "sm", sm: "md" }} bg="gray.0" style={{ minHeight: "100vh" }}>
      <Paper shadow="sm" p={{ base: "sm", sm: "md" }} radius="sm" maw={420} w="100%">
        <form onSubmit={(e) => void submit(e)}>
          <Stack gap={FORM_STACK_GAP}>
            <Group gap="sm" wrap="wrap" align="center">
              <SsotMcpLogo style={{ width: 48, height: 48 }} />
              <div>
                <Title order={2} size="h4">
                  Set operator login
                </Title>
                <Text size="xs" c="dimmed">
                  SSOT-MCP
                </Text>
              </div>
            </Group>
            <Text size="xs">
              UI authentication is enabled, but operator credentials are not in the API <Code>.env</Code> yet. Choose a
              username and password. The password is hashed with <strong>bcrypt</strong> on the server and only the
              hash is written to <Code>.env</Code>. If <Code>SSOT_MCP_UI_JWT_SECRET</Code> is missing or too short, a
              secure value is generated and saved as well. After saving, you will be redirected to the sign-in page.
            </Text>
            <TextInput
              label="Username (SSOT_MCP_UI_USERNAME)"
              autoComplete="username"
              spellCheck={false}
              disabled={busy}
              value={username}
              onChange={(e) => setUsername(e.currentTarget.value)}
              required
            />
            <PasswordInput
              label="Password"
              description="At least 10 characters. Never stored in plaintext."
              autoComplete="new-password"
              disabled={busy}
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
              required
            />
            <PasswordInput
              label="Confirm password"
              autoComplete="new-password"
              disabled={busy}
              value={passwordConfirm}
              onChange={(e) => setPasswordConfirm(e.currentTarget.value)}
              required
            />
            {err ? (
              <Alert color="red" title="Could not save" role="alert">
                {err}
              </Alert>
            ) : null}
            <Button type="submit" loading={busy} fullWidth>
              Save to .env and go to sign in
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  );
}
