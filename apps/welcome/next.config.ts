import type { NextConfig } from "next";

// Tailwind runs through Turbopack, the same way as in the web app (apps/web)
const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
