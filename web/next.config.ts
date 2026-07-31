import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The dev server runs inside Compose and is reached from the host, so requests arrive on an origin
  // it did not bind. Without this, Next blocks its own dev assets and the client never hydrates.
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_ORIGIN ?? "http://localhost:8000"}/:path*`,
      },
    ];
  },
};

export default nextConfig;
