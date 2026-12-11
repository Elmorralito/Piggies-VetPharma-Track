const DEFAULT_GITHUB_REPO = "Elmorralito/Piggies-VetPharma-Track";
const CACHE_TTL_MS = 5 * 60 * 1000;
const FETCH_TIMEOUT_MS = 2500;

type CachedRelease = {
  tag: string;
  expiresAt: number;
};

let cachedRelease: CachedRelease | null = null;

/** Returns true when a release tag is missing or a mutable placeholder like `latest`. */
export function isPlaceholderReleaseTag(raw: string | null | undefined): boolean {
  const value = (raw ?? "").trim().toLowerCase();
  return value === "" || value === "latest";
}

/** Normalizes semver tags to include a leading `v` (e.g. `1.46.1` -> `v1.46.1`). */
export function normalizeReleaseTag(raw: string | null | undefined): string {
  const value = (raw ?? "").trim();
  if (!value || isPlaceholderReleaseTag(value)) return "";
  return /^\d+\.\d+\.\d+([-.].+)?$/.test(value) ? `v${value}` : value;
}

/**
 * Fetches the latest GitHub release tag for the repository, cached briefly in memory
 * so admin modal opens do not exhaust unauthenticated GitHub API rate limits.
 */
export async function resolveLatestGithubReleaseTag(
  fetchImpl: typeof fetch = fetch,
  repo: string = process.env.GITHUB_RELEASE_REPO?.trim() || DEFAULT_GITHUB_REPO,
): Promise<string> {
  const now = Date.now();
  if (cachedRelease && cachedRelease.expiresAt > now) {
    return cachedRelease.tag;
  }

  try {
    const response = await fetchImpl(`https://api.github.com/repos/${repo}/releases/latest`, {
      headers: {
        Accept: "application/vnd.github+json",
        "User-Agent": "piggies-vetpharma-track",
      },
      cache: "no-store",
      signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
    });
    if (!response.ok) return "";
    const payload = (await response.json().catch(() => ({}))) as { tag_name?: unknown };
    const tag = typeof payload.tag_name === "string" ? normalizeReleaseTag(payload.tag_name) : "";
    if (tag) {
      cachedRelease = { tag, expiresAt: now + CACHE_TTL_MS };
    }
    return tag;
  } catch {
    return "";
  }
}

/** Clears the in-memory release tag cache (for unit tests). */
export function resetReleaseTagCacheForTest(): void {
  cachedRelease = null;
}
