// GET /version (G4-18): phiên bản của chính dashboard, cùng dạng với GET /api/v1/version của backend.
// Đọc env lúc chạy: GIT_SHA, GIT_COMMIT_DATE nướng trong image (web/Dockerfile), APP_ENV, APP_VERSION do
// deploy.yml đặt (infra/manifests/aiops/web.yaml). Không cần đăng nhập (proxy.ts bỏ qua) để smoke test gọi được.
import { connection } from "next/server";

import type { VersionInfo } from "@/lib/version";

// Giờ process khởi động: module nạp lúc request đầu nên tính lùi từ uptime.
const startedAt = new Date(Date.now() - process.uptime() * 1000).toISOString();

export async function GET() {
  await connection(); // luôn đọc lúc request, không prerender lúc build
  const body: VersionInfo = {
    version: process.env.APP_VERSION || "dev",
    git_sha: process.env.GIT_SHA || "unknown",
    commit_date: process.env.GIT_COMMIT_DATE || null,
    env: process.env.APP_ENV || "development",
    started_at: startedAt,
  };
  return Response.json(body);
}
