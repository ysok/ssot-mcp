import { Button, Group, Paper, Stack, Title } from "@mantine/core";
import type { ReactNode } from "react";

type Props = {
  title: string;
  titleId?: string;
  onBack: () => void;
  backLabel?: string;
  /** When false, hide the Back control (e.g. onboarding before tokens are saved). */
  showBack?: boolean;
  /** Wider content area for scan / tables. */
  wide?: boolean;
  /** Less padding / title margin on small screens (e.g. multi-field forms). */
  dense?: boolean;
  children: ReactNode;
};

export function PageLayout(props: Props) {
  const id = props.titleId ?? "page-title";
  const dense = Boolean(props.dense);
  return (
    <Stack align="center" gap="sm" py={{ base: "xs", sm: "sm" }} px={{ base: "xs", sm: 0 }}>
      <Paper
        shadow="xs"
        p={dense ? { base: "xs", sm: "md" } : { base: "sm", sm: "md" }}
        radius="sm"
        maw={props.wide ? 1200 : 720}
        w="100%"
      >
        <Group
          justify="space-between"
          align="flex-start"
          wrap="wrap"
          gap="xs"
          mb={dense ? { base: "xs", sm: "sm" } : "sm"}
        >
          <Title order={1} id={id} size="h4" style={{ flex: "1 1 12rem", minWidth: 0 }}>
            {props.title}
          </Title>
          {props.showBack !== false ? (
            <Button variant="default" onClick={props.onBack} style={{ flexShrink: 0 }}>
              {props.backLabel ?? "Back"}
            </Button>
          ) : null}
        </Group>
        {props.children}
      </Paper>
    </Stack>
  );
}
