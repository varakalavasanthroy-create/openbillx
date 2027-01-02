import { NextRequest, NextResponse } from "next/server";

// Next reads the request CSP to nonce its own inline hydration scripts.
// Always replace any policy supplied by a client.
export function proxy(request: NextRequest) {
  const nonce = btoa(
    String.fromCharCode(...crypto.getRandomValues(new Uint8Array(24))),
  );
  const policy = [
    "default-src 'self'",
    "img-src 'self' data: blob:",
    "style-src 'self' 'unsafe-inline'",
    `script-src 'self' 'nonce-${nonce}'` +
      (process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : ""),
    "connect-src 'self'",
    "script-src-attr 'none'",
    "object-src 'none'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ].join("; ");
  const headers = new Headers(request.headers);
  headers.set("Content-Security-Policy", policy);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

export const config = {
  matcher: [
    "/((?!api/|_next/static|_next/image|favicon.ico|manifest.webmanifest|offline-sw.js|icons/).*)",
  ],
};
