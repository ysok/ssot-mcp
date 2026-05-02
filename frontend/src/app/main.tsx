import "@mantine/core/styles.css";
import "@mantine/notifications/styles.css";
import { createTheme, MantineProvider } from "@mantine/core";
import { Notifications } from "@mantine/notifications";
import { QueryClientProvider } from "@tanstack/react-query";
import React from "react";
import ReactDOM from "react-dom/client";
import { Root } from "@/app/Root";
import { queryClient } from "@/lib/queryClient";
import "@/styles/global.css";

const theme = createTheme({
  defaultRadius: "sm",
  spacing: {
    xs: "0.5rem",
    sm: "0.625rem",
    md: "0.875rem",
    lg: "1.125rem",
    xl: "1.375rem",
  },
  components: {
    Button: {
      defaultProps: { size: "compact-sm" },
    },
    TextInput: {
      defaultProps: { size: "xs" },
    },
    PasswordInput: {
      defaultProps: { size: "xs" },
    },
    Select: {
      defaultProps: { size: "xs" },
    },
    Checkbox: {
      defaultProps: { size: "sm" },
    },
    Anchor: {
      defaultProps: { size: "sm", underline: "hover" },
    },
    Alert: {
      defaultProps: {
        variant: "light",
        p: "xs",
        radius: "sm",
      },
      styles: {
        title: { fontSize: "var(--mantine-font-size-xs)", fontWeight: 600 },
        message: { fontSize: "var(--mantine-font-size-xs)" },
      },
    },
    Modal: {
      defaultProps: { radius: "sm" },
    },
  },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <MantineProvider theme={theme} defaultColorScheme="light">
      <Notifications position="top-center" zIndex={4000} />
      <QueryClientProvider client={queryClient}>
        <Root />
      </QueryClientProvider>
    </MantineProvider>
  </React.StrictMode>,
);
