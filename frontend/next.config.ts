import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  // Next.js'in depo içine otomatik ajan notu dosyası yazmasını kapat.
  agentRules: false,
  experimental: {
    agentUpgrade: false,
  },
};

export default nextConfig;
