import type { NextConfig } from "next";

// BACKEND_URL được đọc lúc `next build` (rewrites nằm trong routes-manifest), nên image
// k8s build với BACKEND_URL trỏ Service aiops-backend trong cluster (web/Dockerfile).
const nextConfig: NextConfig = {
  devIndicators: { position: "bottom-right" }, // bản thử: chừa góc trái dưới cho công tắc sáng/tối
  output: "standalone", // image nhỏ: chỉ server.js + node_modules cần thiết
  // G5-36: server component /login gọi thẳng backend (lib/session-server.ts) → nướng BACKEND_URL vào bản build, vì
  // image runtime không đặt biến này (web/Dockerfile chỉ đặt ở stage build).
  env: { BACKEND_URL: process.env.BACKEND_URL ?? "http://localhost:8000" },
  // Rewrite /api mặc định cắt sau 30 s; POST /chat được trả lời tới 90 s (CHAT_TIMEOUT_S) nên chờ lâu hơn backend.
  experimental: { proxyTimeout: 100_000 },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.BACKEND_URL ?? "http://localhost:8000"}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;