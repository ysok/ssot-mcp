/** IANA zone for US Eastern — New York (EST in winter, EDT in summer). */
export const EASTERN_TZ = "America/New_York";

const easternDateTime = new Intl.DateTimeFormat("en-US", {
  timeZone: EASTERN_TZ,
  year: "numeric",
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
  second: "2-digit",
  hour12: true,
  timeZoneName: "short",
});

/**
 * Naive ISO strings (no ``Z`` / offset) are parsed as *local* by JS and shift Eastern display.
 * Treat naive API timestamps as UTC (matches SQLite rows written from ``timezone.utc``).
 */
export function normalizeUtcIsoForParse(s: string): string {
  let t = s.trim().replace(" ", "T");
  if (!t) return t;
  if (/Z$/i.test(t)) return t;
  if (/[+-]\d{2}:\d{2}(:\d{2})?$/.test(t)) return t;
  if (/[+-]\d{4}$/.test(t)) return t;
  if (/^\d{4}-\d{2}-\d{2}$/.test(t)) return `${t}T00:00:00.000Z`;
  return t.includes("T") ? `${t}Z` : `${t}T00:00:00.000Z`;
}

/** Format an ISO 8601 string or epoch milliseconds in US Eastern for display. */
export function formatInEastern(isoOrMs: string | number | undefined | null): string {
  if (isoOrMs === undefined || isoOrMs === null) return "—";
  if (typeof isoOrMs === "string" && !isoOrMs.trim()) return "—";
  const raw = typeof isoOrMs === "number" ? isoOrMs : normalizeUtcIsoForParse(isoOrMs.trim());
  const d = typeof raw === "number" ? new Date(raw) : new Date(raw);
  if (Number.isNaN(d.getTime())) return "—";
  return easternDateTime.format(d);
}

/** Parse API / WebSocket ISO timestamps as UTC milliseconds (naive strings treated as UTC). */
export function parseUtcInstantMs(iso: string | undefined): number | null {
  const t = (iso ?? "").trim();
  if (!t) return null;
  const ms = Date.parse(normalizeUtcIsoForParse(t));
  return Number.isNaN(ms) ? null : ms;
}
