import type { NextConfig } from "next";

const backendUrl = (process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://localhost:4001").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  devIndicators: false,

  // The browser only ever talks to the dashboard's own origin, so the session
  // cookie belongs to the dashboard host and proxy.ts / server components see it.
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${backendUrl}/api/:path*` },
      { source: "/auth/:path*", destination: `${backendUrl}/auth/:path*` },
    ];
  },
};

export default nextConfig;
