import { createAppBffProxyHandler } from "@/lib/bff-proxy";
import { apiOrigin, SESSION_COOKIE, sessionCookieSecure } from "@/lib/session";

type RouteContext = { params: Promise<{ path: string[] }> };

async function handle(request: Request, context: RouteContext): Promise<Response> {
  const proxy = createAppBffProxyHandler({
    upstreamOrigin: apiOrigin(),
    sessionCookie: SESSION_COOKIE,
    sessionCookieSecure: sessionCookieSecure(),
  });
  return proxy(request, context);
}

export const GET = handle;
export const HEAD = handle;
export const POST = handle;
export const PUT = handle;
export const PATCH = handle;
export const DELETE = handle;
