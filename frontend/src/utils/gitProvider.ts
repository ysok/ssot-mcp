import type { GitProviderOption } from "@/lib/api";

/** Display label from GET /git-providers (falls back to the slug). */
export function labelForGitProviderSlug(slug: string, providers: GitProviderOption[]): string {
  const s = (slug || "").trim();
  if (!s) return slug;
  const row = providers.find((p) => p.slug === s);
  return row?.label?.trim() || s;
}
