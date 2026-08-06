import type { NextConfig } from "next";

// Rewrites are baked into the routes manifest at build time, so API_ORIGIN has to be set when the
// image is built, not when the container starts. The production default points at Cloud Map so an
// image built without the build argument still resolves the API inside the VPC instead of pointing
// at a localhost that does not exist in the task.
const apiOrigin =
  process.env.API_ORIGIN ??
  (process.env.NODE_ENV === "production"
    ? "http://api.tailor.local:8000"
    : "http://localhost:8000");

const nextConfig: NextConfig = {
  // Emits .next/standalone with a minimal server.js so the runtime image carries no node_modules.
  // server.js does not serve `public` or `.next/static` itself; the Dockerfile copies both in.
  output: "standalone",
  // The dev server runs inside Compose and is reached from the host, so requests arrive on an origin
  // it did not bind. Without this, Next blocks its own dev assets and the client never hydrates.
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiOrigin}/:path*`,
      },
    ];
  },
};

export default nextConfig;
