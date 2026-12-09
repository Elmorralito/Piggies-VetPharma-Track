import type { NextConfig } from "next";

// Dev-only allowance so impeccable live mode can load.
const __impeccableLiveDev =
  process.env.NODE_ENV === "development" ? " http://localhost:8400" : "";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=()",
  },
  {
    key: "Content-Security-Policy",
    value: [
      "default-src 'self'",
      `script-src 'self' 'unsafe-inline' 'unsafe-eval'${__impeccableLiveDev}`,
      "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
      "font-src 'self' https://fonts.gstatic.com data:",
      "img-src 'self' data:",
      `connect-src 'self'${__impeccableLiveDev}`,
      // Receipt intake previews the stored PDF from an in-memory blob URL.
      "frame-src 'self' blob:",
      "object-src 'none'",
      "frame-ancestors 'none'",
      "base-uri 'self'",
      "form-action 'self'",
    ].join("; "),
  },
];

// Unhashed static assets under public/ default to Cache-Control: max-age=0, must-revalidate
// in Next.js, which defeats CloudFront edge caching. Cache 1d in browsers, 7d at CDN edge,
// with 1d SWR so asset updates propagate cleanly without manual invalidation.
const publicAssetCacheHeaders = [
  {
    key: "Cache-Control",
    value:
      "public, max-age=86400, s-maxage=604800, stale-while-revalidate=86400, stale-if-error=86400",
  },
];

const nextConfig: NextConfig = {
  output: "standalone",
  async redirects() {
    return [
      // Phase 3 (§7.3): 307 for one release, then flip to permanent: true (308).
      { source: "/counts", destination: "/insights/balance", permanent: false },
    ];
  },
  // Playwright/CI hits the dev server via 127.0.0.1; Next 16 blocks that host by default.
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: securityHeaders,
      },
      { source: "/brand/:path*", headers: publicAssetCacheHeaders },
      { source: "/icons/:path*", headers: publicAssetCacheHeaders },
      { source: "/manual/:path*", headers: publicAssetCacheHeaders },
      { source: "/swagger-ui/:path*", headers: publicAssetCacheHeaders },
      { source: "/favicon.ico", headers: publicAssetCacheHeaders },
      { source: "/apple-touch-icon.png", headers: publicAssetCacheHeaders },
      { source: "/robots.txt", headers: publicAssetCacheHeaders },
    ];
  },
};

export default nextConfig;
