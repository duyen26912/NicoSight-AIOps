# Dashboard Next.js cho k3s (namespace aiops). CI build từ context web/:
#   docker build -t aiops-web web/
# Chạy được với root filesystem chỉ đọc (cần emptyDir /app/.next/cache và /tmp).

# ---- Stage 1: deps + build ----
FROM node:24-alpine AS builder
WORKDIR /app
# pnpm đúng phiên bản trong package.json (packageManager)
RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
# /api/* được rewrite sang backend; giá trị này được ghi vào build.
ARG BACKEND_URL=http://aiops-backend.aiops.svc.cluster.local:8000
ENV BACKEND_URL=${BACKEND_URL} NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

# ---- Stage 2: runtime ----
FROM node:24-alpine
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/public ./public
# Commit của image (G4-18), đọc lúc chạy bởi GET /version (app/version/route.ts). Đặt ở stage runtime,
# sau các COPY: đổi commit không làm build lại Next.
ARG GIT_SHA=unknown
ARG GIT_COMMIT_DATE=
ENV GIT_SHA=$GIT_SHA GIT_COMMIT_DATE=$GIT_COMMIT_DATE
# UID cố định để K8s runAsNonRoot kiểm được (giống backend).
USER 10001
EXPOSE 3000
CMD ["node", "server.js"]
