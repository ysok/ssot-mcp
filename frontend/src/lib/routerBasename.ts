/** Vite `BASE_URL` (always ends with `/`); React Router `basename` must not end with `/`. */
export function appRouterBasename(): string | undefined {
  const raw = (import.meta.env.BASE_URL || "/").replace(/\/$/, "");
  return raw === "" ? undefined : raw;
}
