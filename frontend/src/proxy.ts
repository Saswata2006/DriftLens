import { NextResponse, type NextRequest } from "next/server";

export async function proxy(request: NextRequest) {
  const loginRedirect = () => {
    try {
      const configured = process.env.DRIFTLENS_FRONTEND_ORIGIN ?? "http://127.0.0.1:3000";
      const origin = new URL(configured);
      if (
        !["http:", "https:"].includes(origin.protocol) ||
        !["localhost", "127.0.0.1", "[::1]"].includes(origin.hostname) ||
        origin.username ||
        origin.password ||
        origin.pathname !== "/" ||
        origin.search ||
        origin.hash
      ) {
        throw new Error("Invalid frontend origin");
      }
      return NextResponse.redirect(new URL("/login", origin.origin));
    } catch {
      return new NextResponse("Frontend configuration unavailable", { status: 503 });
    }
  };
  const cookie = request.headers.get("cookie");
  if (!cookie?.includes("driftlens_session=")) {
    return loginRedirect();
  }
  const apiUrl = process.env.DRIFTLENS_INTERNAL_API_URL ?? "http://127.0.0.1:8000";
  try {
    const session = await fetch(`${apiUrl}/auth/session`, {
      headers: { cookie },
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (session.ok) return NextResponse.next();
  } catch {
    // Authentication fails closed if the backend is unavailable.
  }
  return loginRedirect();
}

export const config = {
  matcher: ["/", "/models/:path*", "/history/:path*", "/runs/:path*"],
};
