// Kiểm tra trước khi duyệt (spec F3, D3 = (a), FE-DERIVED): soi lại các luật mà BACKEND sẽ kiểm khi Accept
// (src/hitl/policy.py: check_action, check_decide) từ trường của Proposal + /auth/me. Chỉ để người duyệt thấy trước;
// không bao giờ hiển thị "Policy passed" — backend là nơi quyết định (HITL §12.3) và còn chạy lại dry-run lúc thực thi.
import { countdown, formatDateTime } from "@/components/incident-display";
import type { Proposal, ProposalAction, User } from "@/lib/types";

export type CheckState = "ok" | "fail" | "unknown";

export interface PreCheck {
  id: "role" | "sod" | "expiry" | "dry_run" | "allowlist";
  label: string;
  state: CheckState;
  note: string;
}

// Mirror của policy.py / src/models/proposal.py (không import được Python): allowlist + target bị cấm + DNS-1123 +
// scale 1–3 + delete_pod đúng 1 pod + rollout_undo đã chốt revision (G5-27). tests/test_api/test_contract.py so hai hằng dưới với Python (PROTECTED_TARGETS =
// app profile mặc định online-boutique). Namespace cho phép thuộc app profile của backend (G4-20), FE không biết: chỉ
// hiển thị namespace backend đã đặt; backend kiểm lại khi duyệt.
export const ALLOWED_ACTIONS: readonly ProposalAction[] = ["rollout_restart", "scale", "delete_pod", "rollout_undo"];
export const PROTECTED_TARGETS: Readonly<Record<string, readonly ProposalAction[]>> = {
  loadgenerator: ["rollout_restart", "scale", "delete_pod", "rollout_undo"],
  "redis-cart": ["scale", "delete_pod"],
};
const DNS1123 = /^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$/;
const SCALE_MIN = 1;
const SCALE_MAX = 3;

function allowlist(p: Proposal): { ok: boolean; note: string } {
  if (!ALLOWED_ACTIONS.includes(p.action)) return { ok: false, note: `Hành động ${p.action} ngoài allowlist` };
  if (!DNS1123.test(p.namespace ?? "")) return { ok: false, note: `Namespace ${p.namespace} không hợp lệ` };
  if (!DNS1123.test(p.target ?? "")) return { ok: false, note: `Đối tượng ${p.target} không phải tên Deployment hợp lệ` };
  if (p.action === "scale" && (p.replicas == null || p.replicas < SCALE_MIN || p.replicas > SCALE_MAX)) {
    return { ok: false, note: `scale chỉ cho phép ${SCALE_MIN}–${SCALE_MAX} replica` };
  }
  if (PROTECTED_TARGETS[p.target]?.includes(p.action)) return { ok: false, note: `${p.action} không áp dụng cho ${p.target}` };
  if (p.action === "delete_pod" && !p.pod) return { ok: false, note: "delete_pod cần đúng 1 pod" };
  const rev = p.revision ?? null;
  const cur = p.from_revision ?? null;
  if (p.action === "rollout_undo" && !(rev != null && cur != null && rev > 0 && rev < cur)) {
    return { ok: false, note: "rollout_undo cần revision đích (revision trước) đã chốt" };
  }
  const what =
    p.action === "scale"
      ? `scale ${p.replicas} replica`
      : p.action === "delete_pod"
        ? `xoá 1 pod (${p.pod})`
        : p.action === "rollout_undo"
          ? `rollout undo revision ${cur} → ${rev}`
          : "rollout restart";
  return { ok: true, note: `${what} · namespace ${p.namespace}` };
}

/** Các mục kiểm tra cho một đề xuất đang chờ duyệt, theo người đang đăng nhập và thời điểm `nowMs`. */
export function preChecks(p: Proposal, user: User | null, nowMs: number): PreCheck[] {
  const expires = p.expires_at ? Date.parse(p.expires_at) : NaN;
  const dry = p.dry_run;
  const allow = allowlist(p);
  return [
    {
      id: "role",
      label: "Vai trò Team Lead",
      state: !user ? "unknown" : user.role === "lead" ? "ok" : "fail",
      note: !user ? "Chưa biết người đăng nhập" : user.role === "lead" ? `${user.username} là Team Lead` : `${user.username} là ${user.role.toUpperCase()}`,
    },
    {
      id: "sod",
      label: "Khác người gửi duyệt (SoD)",
      state: !user || !p.requester ? "unknown" : user.username !== p.requester ? "ok" : "fail",
      note: !p.requester
        ? "Chưa có requester"
        : !user
          ? `Người gửi duyệt: ${p.requester}`
          : user.username !== p.requester
            ? `Người gửi duyệt: ${p.requester}`
            : "Bạn là người gửi duyệt — không được tự duyệt",
    },
    {
      id: "expiry",
      label: "Còn hạn duyệt",
      state: Number.isNaN(expires) ? "unknown" : expires > nowMs ? "ok" : "fail",
      // G6-17: giờ hết hạn thật + còn bao lâu, thay câu cố định "Trong 15 phút kể từ khi gửi"
      note: Number.isNaN(expires)
        ? "Không có expires_at"
        : expires > nowMs
          ? `Hết hạn lúc ${formatDateTime(p.expires_at)} (còn ${countdown(p.expires_at, nowMs)})`
          : "Đã hết hạn — backend trả 410",
    },
    {
      id: "dry_run",
      label: "Dry-run phía server",
      state: !dry ? "unknown" : dry.ok ? "ok" : "fail",
      note: !dry ? "Chưa chạy" : dry.ok ? "OK — sẽ chạy lại ngay trước khi thực thi" : "Lỗi — backend sẽ chặn khi thực thi",
    },
    { id: "allowlist", label: "Trong allowlist", state: allow.ok ? "ok" : "fail", note: allow.note },
  ];
}
