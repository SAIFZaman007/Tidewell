import type { NextConfig } from "next";

/** The browser only talks to this app; /api is forwarded to FastAPI (same origin, no CORS). */
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  output: "standalone", // small self-contained server for Docker
  poweredByHeader: false,
  // 75 is the default; 90 is used only for the large hero and footer backgrounds.
  images: { qualities: [75, 90] },
  experimental: { proxyTimeout: 120_000 }, // an agent reply can take a while
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

export default config;
