const KEY = "ssot_mcp_ui_token";

export function getUiToken(): string | null {
  try {
    return sessionStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function setUiToken(token: string): void {
  sessionStorage.setItem(KEY, token);
}

export function clearUiToken(): void {
  sessionStorage.removeItem(KEY);
}
