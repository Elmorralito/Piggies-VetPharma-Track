import { NextRequest, NextResponse } from "next/server";

import { SESSION_COOKIE, sessionCookieSecure } from "@/lib/session";

export async function POST(request: NextRequest) {
  const loginUrl = new URL("/login", request.url);
  const response = NextResponse.redirect(loginUrl, 303);
  response.cookies.set({
    name: SESSION_COOKIE,
    value: "",
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "strict",
    path: "/",
    maxAge: 0,
  });
  return response;
}
