import type { NextConfig } from "next";

const config: NextConfig = {
  reactStrictMode: true,
  // Traced dependencies only, so the runtime image carries what the app imports
  // rather than the whole node_modules tree.
  output: "standalone",
  // The three.js bundle is large and only the architecture route needs it; keeping it
  // out of the shared chunk is the difference between a 200 kB and a 900 kB first load
  // on /chat, which is the route staff actually open every day.
  experimental: {
    optimizePackageImports: ["three"],
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default config;
