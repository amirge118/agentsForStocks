import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Self-contained server for the Docker image (frontend/Dockerfile)
  output: "standalone",
  poweredByHeader: false,
  // T-41: the extended page replaced the agents' details
  redirects: async () => [
    { source: "/symbols/:symbol/details", destination: "/symbols/:symbol/extended", permanent: false },
  ],
}

export default nextConfig
