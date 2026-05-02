import { describe, expect, it } from "vitest";
import type { GitProviderOption } from "@/lib/api";
import { labelForGitProviderSlug } from "@/utils/gitProvider";

describe("labelForGitProviderSlug", () => {
  const providers: GitProviderOption[] = [
    { slug: "github", label: "GitHub", sort_order: 0 },
    { slug: "gitlab", label: "GitLab", sort_order: 1 },
  ];

  it("returns label when slug matches", () => {
    expect(labelForGitProviderSlug("github", providers)).toBe("GitHub");
  });

  it("returns slug when unknown", () => {
    expect(labelForGitProviderSlug("unknown", providers)).toBe("unknown");
  });

  it("returns empty slug as-is", () => {
    expect(labelForGitProviderSlug("", providers)).toBe("");
  });
});
