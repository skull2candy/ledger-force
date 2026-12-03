import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  transpilePackages: ["@ledgerforge/shared"],
};

export default nextConfig;
