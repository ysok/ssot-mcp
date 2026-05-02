import { Code, Modal, Stack, Text } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { FORM_STACK_GAP } from "@/ui/formTokens";

type Props = {
  open: boolean;
  onClose: () => void;
};

/** Same host as the dashboard; nginx proxies ``/v1/`` to the API (see deploy nginx snippet). */
function mcpHttpUrl(): string {
  return `${window.location.origin}/v1/mcp`;
}

export function CursorMcpSetupModal(props: Props) {
  const fullScreen = useMediaQuery("(max-width: 36em)");
  const url = mcpHttpUrl();
  const sampleConfig = JSON.stringify(
    {
      mcpServers: {
        "ssot-mcp": {
          url,
          headers: {
            Authorization: "Bearer <same value as SSOT_MCP_SECRET>",
          },
        },
      },
    },
    null,
    2,
  );
  const sampleConfigNoSecret = JSON.stringify(
    {
      mcpServers: {
        "ssot-mcp": { url },
      },
    },
    null,
    2,
  );

  return (
    <Modal
      opened={props.open}
      onClose={props.onClose}
      title="Cursor MCP (HTTP)"
      size="lg"
      fullScreen={Boolean(fullScreen)}
    >
      <Stack gap={FORM_STACK_GAP}>
        <Text size="xs">
          In Cursor: <strong>Settings → MCP</strong> → add a server. Use <strong>Streamable HTTP</strong> (or the URL type
          your Cursor version shows for remote MCP). Paste JSON like the samples below into the MCP configuration your
          Cursor build expects.
        </Text>
        <div>
          <Text size="xs" fw={600} mb={4}>
            Server URL (reference)
          </Text>
          <Code block>{url}</Code>
        </div>
        <div>
          <Text size="xs" fw={600} mb={4}>
            Sample config when <Code>SSOT_MCP_SECRET</Code> is set
          </Text>
          <Code block style={{ whiteSpace: "pre-wrap", maxHeight: 280, overflow: "auto" }}>
            {sampleConfig}
          </Code>
        </div>
        <div>
          <Text size="xs" fw={600} mb={4}>
            Sample config with no secret
          </Text>
          <Code block style={{ whiteSpace: "pre-wrap", maxHeight: 220, overflow: "auto" }}>
            {sampleConfigNoSecret}
          </Code>
        </div>
        <Text size="xs" c="dimmed">
          If the API uses <Code>SSOT_MCP_SECRET</Code>, use the first sample and replace the placeholder with the same
          value as in your server <Code>.env</Code>.
        </Text>
      </Stack>
    </Modal>
  );
}
