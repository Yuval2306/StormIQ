import { NextResponse, type NextRequest } from "next/server";

const backend = process.env.BACKEND_URL ?? "http://localhost:8000";

/**
 * Server-side gate for the two pages: a signed-out visitor asking for the dashboard is redirected to
 * /login before any of it is sent, and a signed-in one asking for /login goes to the dashboard. The API
 * decides (it owns the session cookie and knows whether a password is set). If the API cannot be
 * reached, the request passes and the page's own session check shows the login instead.
 */
export async function proxy(request: NextRequest) {
  let authenticated: boolean | null = null;
  try {
    const r = await fetch(`${backend}/api/auth/session`, {
      headers: { cookie: request.headers.get("cookie") ?? "" },
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (r.ok) authenticated = Boolean(((await r.json()) as { authenticated?: boolean }).authenticated);
  } catch {
    // unknown: fall through
  }
  const path = request.nextUrl.pathname;
  if (path === "/" && authenticated === false) return NextResponse.redirect(new URL("/login", request.url));
  if (path === "/login" && authenticated === true) return NextResponse.redirect(new URL("/", request.url));
  return NextResponse.next();
}

export const config = { matcher: ["/", "/login"] };
