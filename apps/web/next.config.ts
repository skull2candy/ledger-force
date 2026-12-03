import type { NextConfig } from "next";

const isVercel = process.env.VERCEL === "1";

const nextConfig: NextConfig = {
  output: isVercel ? undefined : "standalone",
  transpilePackages: ["@ledgerforge/shared"],
  ...(isVercel && process.env.NEXT_PUBLIC_API_BASE_URL === undefined
    ? { env: { NEXT_PUBLIC_API_BASE_URL: "/api/v1" } }
    : {}),
};

export default nextConfig;
