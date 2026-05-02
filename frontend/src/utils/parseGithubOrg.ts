/**
 * Match backend `normalize_github_org_slug` so the dashboard can resolve the org
 * before calling the API (Load dashboard) and for consistent UI state.
 */
const RESERVED = new Set([
  "settings",
  "explore",
  "topics",
  "marketplace",
  "pricing",
  "features",
  "security",
  "enterprise",
  "team",
  "sponsors",
  "readme",
  "login",
  "signup",
  "pulls",
  "issues",
  "notifications",
  "new",
  "search",
  "apps",
  "organizations",
]);

const PLAIN_ORG = /^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,38}[a-zA-Z0-9])?$/;

export function parseGithubOrgInput(raw: string): string {
  const s = raw.trim();
  if (!s) {
    throw new Error("Organization is empty");
  }
  const low = s.toLowerCase();
  if (!low.includes("github.com") && !low.startsWith("http://") && !low.startsWith("https://")) {
    if (!PLAIN_ORG.test(s)) {
      throw new Error("Invalid organization name");
    }
    return s;
  }
  const url = s.startsWith("http://") || s.startsWith("https://") ? s : `https://${s}`;
  let hostname: string;
  let pathname: string;
  try {
    const u = new URL(url);
    hostname = (u.hostname || "").toLowerCase().replace(/^www\./, "");
    pathname = u.pathname || "";
  } catch {
    throw new Error("Invalid URL");
  }
  if (hostname !== "github.com") {
    throw new Error("URL must be on github.com");
  }
  const parts = pathname.split("/").filter(Boolean);
  if (parts.length === 0) {
    throw new Error("GitHub URL must include the organization, e.g. https://github.com/acme");
  }
  let slug: string;
  if (parts[0] === "orgs") {
    if (parts.length < 2) {
      throw new Error("Expected /orgs/<name> in GitHub URL");
    }
    slug = parts[1];
  } else {
    slug = parts[0];
  }
  if (RESERVED.has(slug.toLowerCase())) {
    throw new Error(`"${slug}" is not an organization path`);
  }
  if (!PLAIN_ORG.test(slug)) {
    throw new Error("Invalid organization name in URL");
  }
  return slug;
}
