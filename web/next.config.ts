import type { NextConfig } from "next";

/**
 * `/api/*` is proxied to the Python API rather than called cross-origin.
 *
 * Two reasons this is a rewrite and not a fetch to localhost:8000. The browser
 * sees one origin, so there is no CORS preflight on every request and no second
 * URL to configure in the client. And the SSE stream at `/api/jobs/:id/events`
 * arrives as a same-origin response, which is what lets an EventSource read it
 * without credentials games.
 */
const apiUrl = process.env.LPS_API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
