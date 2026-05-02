import { Alert, Button, Center, Code, Group, Paper, PasswordInput, Stack, Text, TextInput, Title } from "@mantine/core";
import { useState } from "react";
import { postLogin } from "@/lib/api";
import { setUiToken } from "@/lib/authStorage";
import { SsotMcpLogo } from "@/components/SsotMcpLogo";
import { FORM_STACK_GAP } from "@/ui/formTokens";

type Props = {
  onLoggedIn: () => void;
};

export function Login(props: Props) {
  const { onLoggedIn } = props;
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      const r = await postLogin(username.trim(), password);
      setUiToken(r.access_token);
      onLoggedIn();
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
                  Sign in
                </Title>
                <Text size="xs" c="dimmed">
                  SSOT-MCP
                </Text>
              </div>
            </Group>
            <Text size="xs">
              Authentication is enabled for this server. Sign in with the operator credentials from the API{" "}
              <Code>.env</Code>.
            </Text>
            <TextInput
              label="Username"
              autoComplete="username"
              spellCheck={false}
              disabled={busy}
              value={username}
              onChange={(e) => setUsername(e.currentTarget.value)}
              required
            />
            <PasswordInput
              label="Password"
              autoComplete="current-password"
              disabled={busy}
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
              required
            />
            {err ? (
              <Alert color="red" title="Sign in failed" role="alert">
                {err}
              </Alert>
            ) : null}
            <Button type="submit" loading={busy} fullWidth>
              Sign in
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  );
}
