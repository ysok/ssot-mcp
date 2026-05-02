import { getUiToken } from "./authStorage";

const base = import.meta.env.VITE_API_BASE ?? "";

function authHeaders(): Record<string, string> {
  const t = getUiToken();
  if (!t) return {};
  return { Authorization: `Bearer ${t}` };
}

function handleResponse(r: Response): Response {
  if (r.status === 401) {
    window.dispatchEvent(new Event("ssot-mcp-auth-lost"));
  }
  return r;
}

export type AuthConfig = { auth_enabled: boolean; jwt_ttl_hours?: number };

export async function getAuthConfig(): Promise<AuthConfig> {
  const u = new URL(base + "/auth/config", window.location.origin);
  const r = await fetch(u.toString());
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<AuthConfig>;
}

export type LoginResponse = { access_token: string; token_type: string; expires_in: number };

export type BootstrapStatus = {
  auth_enabled: boolean;
  needs_bootstrap: boolean;
};

export async function getBootstrapStatus(): Promise<BootstrapStatus> {
  const u = new URL(base + "/auth/bootstrap-status", window.location.origin);
  const r = await fetch(u.toString());
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<BootstrapStatus>;
}

export async function postUiBootstrap(username: string, password: string): Promise<LoginResponse> {
  const u = new URL(base + "/auth/bootstrap", window.location.origin);
  const r = await fetch(u.toString(), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<LoginResponse>;
}

export type ParseRepoUrlResponse = { org: string; repo: string; git_provider?: string };

export type GitProviderOption = {
  slug: string;
  label: string;
  sort_order: number;
  aliases?: string[];
  supports_url_import?: boolean;
  force_github_org_client_parse?: boolean;
};

export type GitProvidersResponse = { providers: GitProviderOption[] };

export async function getGitProviders(): Promise<GitProvidersResponse> {
  return apiGet<GitProvidersResponse>("/git-providers");
}

export type ImportOrgParseResponse = { org: string; git_provider: string };

export async function postImportOrgParse(
  org: string,
  git_provider?: string | null,
): Promise<ImportOrgParseResponse> {
  const body: { org: string; git_provider?: string } = { org };
  if (git_provider != null && String(git_provider).trim() !== "") {
    body.git_provider = String(git_provider).trim();
  }
  return apiPost<ImportOrgParseResponse>("/import-org/parse", body);
}

export type ImportOrgResponse = {
  org: string;
  count: number;
  git_provider: string;
  triggered: { repo: string; flow_run_id: string }[];
};

export async function postImportOrg(
  org: string,
  git_provider?: string | null,
): Promise<ImportOrgResponse> {
  const body: { org: string; git_provider?: string } = { org };
  if (git_provider != null && String(git_provider).trim() !== "") {
    body.git_provider = String(git_provider).trim();
  }
  return apiPost<ImportOrgResponse>("/import-org", body);
}

export type ImportRepoFromUrlResponse = {
  org: string;
  repo: string;
  flow_run_id: string;
  status: string;
};

export async function postImportRepoParse(
  url: string,
  git_provider?: string | null,
): Promise<ParseRepoUrlResponse> {
  const body: { url: string; git_provider?: string } = { url };
  if (git_provider != null && String(git_provider).trim() !== "") {
    body.git_provider = String(git_provider).trim();
  }
  return apiPost<ParseRepoUrlResponse>("/import-repo/parse", body);
}

export async function postImportRepoFromUrl(
  url: string,
  git_provider?: string | null,
): Promise<ImportRepoFromUrlResponse> {
  const body: { url: string; git_provider?: string } = { url };
  if (git_provider != null && String(git_provider).trim() !== "") {
    body.git_provider = String(git_provider).trim();
  }
  return apiPost<ImportRepoFromUrlResponse>("/import-repo-from-url", body);
}

export type LocalScanImportableRepo = {
  name: string;
  relative_path: string;
};

export type LocalScanOrg = {
  org: string;
  org_folder: string;
  valid_org: boolean;
  org_skip_reason: string | null;
  repo_count: number;
  registered_count: number;
  new_importable_count: number;
  importable_repos: LocalScanImportableRepo[];
};

export type LocalScanProvider = { git_provider: string; organizations: LocalScanOrg[] };

export type LocalSourcesScanResponse = {
  data_root: string;
  scanned_at: string;
  providers: LocalScanProvider[];
  totals: {
    git_repositories: number;
    new_importable: number;
    non_git_directories_skipped: number;
  };
};

export async function postScanLocalSources(): Promise<LocalSourcesScanResponse> {
  return apiPost<LocalSourcesScanResponse>("/scan/local-sources", {});
}

export type ImportLocalRepoItem = { org: string; repo: string; git_provider: string };

export type ImportLocalReposResponse = {
  imported: { org: string; repo: string; git_provider: string; flow_run_id: string }[];
  errors: { org: string; repo: string; detail: string }[];
  imported_count: number;
  error_count: number;
};

export async function postImportLocalRepos(repos: ImportLocalRepoItem[]): Promise<ImportLocalReposResponse> {
  return apiPost<ImportLocalReposResponse>("/import/local-repos", { repos });
}

export async function postLogin(username: string, password: string): Promise<LoginResponse> {
  const u = new URL(base + "/auth/login", window.location.origin);
  const r = await fetch(u.toString(), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<LoginResponse>;
}

export type SetupCheck = {
  id: string;
  ok: boolean;
  severity: "required" | "warning";
  title: string;
  detail: string;
  env_var: string | null;
};

export type SetupStatus = {
  checks: SetupCheck[];
  all_required_ok: boolean;
  any_warnings: boolean;
  /** True when Git (GitHub and/or GitLab) and Hugging Face tokens are configured. */
  core_tokens_ok: boolean;
};

export async function apiGet<T>(path: string, params?: Record<string, string | number>): Promise<T> {
  const u = new URL(base + path, window.location.origin);
  if (params) {
    Object.entries(params).forEach(([k, v]) => u.searchParams.set(k, String(v)));
  }
  const r = handleResponse(await fetch(u.toString(), { headers: { ...authHeaders() } }));
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<T>;
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const u = new URL(base + path, window.location.origin);
  const r = handleResponse(
    await fetch(u.toString(), {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<T>;
}

export type TokenSettingsStatus = {
  github_token_configured: boolean;
  gitlab_token_configured: boolean;
  hf_token_configured: boolean;
  /** Last few characters of the stored token for recognition; empty when not configured. */
  github_token_last4: string;
  gitlab_token_last4: string;
  hf_token_last4: string;
};

export async function apiPut<T>(path: string, body: unknown): Promise<T> {
  const u = new URL(base + path, window.location.origin);
  const r = handleResponse(
    await fetch(u.toString(), {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<T>;
}

export async function apiPatch<T>(path: string, body: unknown): Promise<T> {
  const u = new URL(base + path, window.location.origin);
  const r = handleResponse(
    await fetch(u.toString(), {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(body),
    })
  );
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<T>;
}

export async function apiDelete<T>(path: string): Promise<T> {
  const u = new URL(base + path, window.location.origin);
  const r = handleResponse(await fetch(u.toString(), { method: "DELETE", headers: { ...authHeaders() } }));
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<T>;
}
