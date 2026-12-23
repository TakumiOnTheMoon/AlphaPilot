/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Required for the multi-stage production Docker image (frontend/Dockerfile).
  output: "standalone",
  // Public API base URL is inlined at build time; defaults to localhost for dev.
  env: {
    NEXT_PUBLIC_API_BASE:
      process.env.NEXT_PUBLIC_API_BASE_URL ??
      process.env.NEXT_PUBLIC_API_BASE ??
      "http://localhost:8000",
  },
};

export default nextConfig;

