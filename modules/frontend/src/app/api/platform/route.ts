import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import { normalizeReleaseTag, resolveLatestGithubReleaseTag } from "@/lib/releaseTag";
import { apiOrigin, readSessionToken } from "@/lib/session";

type HealthSummary = {
  status?: string;
  version?: string;
  release?: string | null;
  orchestrator_version?: string | null;
};

type ReadinessSummary = {
  status?: string;
};

/** Platform component versions, health status, and API version for the admin console. Session required; body stays non-sensitive. */
export async function GET() {
  const token = await readSessionToken();
  if (!token) {
    return NextResponse.json(
      { error: { error_code: "UNAUTHORIZED", message: "Sign in required" } },
      { status: 401 },
    );
  }

  const envFrontendVersion = normalizeReleaseTag(process.env.RELEASE_TAG);

  try {
    const [health, readiness] = await Promise.all([
      backendFetch<HealthSummary>("/health", { token }),
      fetch(`${apiOrigin()}/health/ready`, {
        headers: { Accept: "application/json" },
        cache: "no-store",
        signal: AbortSignal.timeout(3000),
      })
        .then(async (res) => {
          const body = (await res.json().catch(() => ({}))) as ReadinessSummary;
          return body.status ?? (res.ok ? "ready" : "not_ready");
        })
        .catch(() => "unknown"),
    ]);

    const envBackendVersion = normalizeReleaseTag(health.release);
    const latestTag =
      !envFrontendVersion || !envBackendVersion ? await resolveLatestGithubReleaseTag() : "";
    const frontendVersion = envFrontendVersion || latestTag;
    const backendVersion = envBackendVersion || latestTag;

    return NextResponse.json({
      api_version: health.version ?? "",
      release: backendVersion,
      backend_version: backendVersion,
      frontend_version: frontendVersion,
      orchestrator_version: health.orchestrator_version ?? "",
      health_status: health.status ?? "",
      readiness,
    });
  } catch {
    return NextResponse.json(
      { error: { error_code: "PROXY_ERROR", message: "Upstream request failed" } },
      { status: 502 },
    );
  }
}
