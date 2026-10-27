import { NextResponse, type NextRequest } from "next/server";

import { applyAuthResponseHeaders } from "@/lib/auth-http";
import { idTokenFromEdge } from "@/lib/cognito-edge";

/**
 * Whether Envoy (or a leftover IdToken cookie) presents a Cognito ID token.
 * Used by /login to show Continue only when an edge session actually exists.
 */
export async function GET(request: NextRequest) {
  const present = idTokenFromEdge(request) != null;
  return applyAuthResponseHeaders(
    NextResponse.json({ edge_session: present }),
  );
}
