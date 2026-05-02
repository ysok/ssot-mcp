import { useQuery } from "@tanstack/react-query";
import { getGitProviders, type GitProviderOption } from "@/lib/api";

export function useGitProvidersQuery() {
  return useQuery<GitProviderOption[], Error>({
    queryKey: ["git-providers"],
    queryFn: async () => (await getGitProviders()).providers,
    staleTime: 5 * 60 * 1000,
  });
}
