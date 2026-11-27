import type { NextConfig } from "next";

// BACKEND_URL được đọc lúc `next build` (rewrites nằm trong routes-manifest), nên image
// k8s build với BACKEND_URL trỏ Service aiops-backend trong cluster (web/Dockerfile).
const nextConfig: NextConfig = {
  devIndicators: { position: "bottom-right" }, // bản thử: chừa góc trái dưới cho công tắc sáng/tối
  output: "standalone", // image nhỏ: chỉ server.js + node_modules cần thiết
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