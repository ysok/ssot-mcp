import { Center, Loader, Text } from "@mantine/core";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { App } from "@/app/App";
import { getAuthConfig, getBootstrapStatus } from "@/lib/api";
import { clearUiToken, getUiToken } from "@/lib/authStorage";
import { Login } from "@/components/Login";
import { UiAuthBootstrap } from "@/components/UiAuthBootstrap";
import { appRouterBasename } from "@/lib/routerBasename";

export function Root() {
  const queryClient = useQueryClient();
  const authQuery = useQuery({
    queryKey: ["auth", "config"],
    queryFn: getAuthConfig,
    staleTime: Number.POSITIVE_INFINITY,
    retry: false,
  });
  const bootstrapQuery = useQuery({
    queryKey: ["auth", "bootstrap-status"],
    queryFn: getBootstrapStatus,
    enabled: authQuery.isSuccess && Boolean(authQuery.data?.auth_enabled),
    staleTime: 0,
    retry: false,
  });
  const [token, setToken] = useState<string | null>(() => getUiToken());
  const [, bump] = useState(0);
  const refresh = useCallback(() => bump((n) => n + 1), []);

  useEffect(() => {
    function onAuthLost() {
      clearUiToken();
      setToken(null);
      refresh();
    }
    window.addEventListener("ssot-mcp-auth-lost", onAuthLost);
    return () => window.removeEventListener("ssot-mcp-auth-lost", onAuthLost);
  }, [refresh]);

  if (!authQuery.isFetched) {
    return (
      <Center mih="100dvh" style={{ minHeight: "100vh" }}>
        <Loader />
      </Center>
    );
  }

  const authEnabled = Boolean(authQuery.data?.auth_enabled);
  const basename = appRouterBasename();

  if (authEnabled && bootstrapQuery.isError) {
    return (
      <Center mih="100dvh" p="md" style={{ minHeight: "100vh" }}>
        <Text size="sm" maw={420}>
          Could not load authentication status from the API. Check that the server is running and{" "}
          <code>VITE_API_BASE</code> is correct.
        </Text>
      </Center>
    );
  }

  if (authEnabled && !bootstrapQuery.isFetched) {
    return (
      <Center mih="100dvh" style={{ minHeight: "100vh" }}>
        <Loader />
      </Center>
    );
  }

  const needsBootstrap = Boolean(bootstrapQuery.data?.needs_bootstrap);

  if (authEnabled && needsBootstrap) {
    return (
      <BrowserRouter basename={basename}>
        <Routes>
          <Route
            path="*"
            element={
              <UiAuthBootstrap
                onBootstrapped={async () => {
                  clearUiToken();
                  setToken(null);
                  await queryClient.refetchQueries({ queryKey: ["auth", "bootstrap-status"] });
                  refresh();
                }}
              />
            }
          />
        </Routes>
      </BrowserRouter>
    );
  }

  if (authEnabled && !token) {
    return (
      <BrowserRouter basename={basename}>
        <Routes>
          <Route
            path="/login"
            element={
              <Login
                onLoggedIn={() => {
                  setToken(getUiToken());
                  refresh();
                }}
              />
            }
          />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    );
  }

  return (
    <BrowserRouter basename={basename}>
      <Routes>
        {authEnabled ? <Route path="/login" element={<Navigate to="/" replace />} /> : null}
        <Route
          path="*"
          element={
            <App
              authToken={token ?? ""}
              onLogout={
                authEnabled
                  ? () => {
                      clearUiToken();
                      setToken(null);
                    }
                  : undefined
              }
            />
          }
        />
      </Routes>
    </BrowserRouter>
  );
}
