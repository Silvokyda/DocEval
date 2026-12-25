import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The Docker image needs a self-contained server; `next start` and Vercel do not.
  output: process.env.BUILD_STANDALONE ? "standalone" : undefined,
  outputFileTracingRoot: path.resolve("."),
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    root: path.resolve("."),
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
};

export default nextConfig;
