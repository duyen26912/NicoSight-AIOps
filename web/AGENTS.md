<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

## ITOPS-03
Dashboard 2 vai SRE / Team Lead. Gọi backend qua `lib/api.ts` (`/api/v1`). Nút sai vai trò vẫn phải gọi API để backend chặn — không chỉ ẩn nút.
Đăng nhập (MVP-05): `useAuth()` từ `lib/auth.tsx` cho user / vai trò; `proxy.ts` chặn route khi chưa có cookie session.
