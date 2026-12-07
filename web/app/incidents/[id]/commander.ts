// Incident Commander (G5-21): ai được nhận / chuyển IC, gợi ý khi gửi duyệt. Chỉ để HIỂN THỊ — luật thật ở backend
// (src/hitl/policy.py); backend vẫn chặn và ghi audit nếu gọi sai.
import type { Incident, User } from "@/lib/types";

/** Tài khoản SRE cố định (src/services/auth.py ACCOUNTS): người nhận khi chuyển IC. */
export const SRE_ACCOUNTS = ["sre1", "sre2"] as const;

/** IC chỉ có nghĩa khi incident còn mở (v2.41, policy.check_commander_open): đã xử lý xong thì không nhận / chuyển. */
export function commanderOpen(incident: Pick<Incident, "status">): boolean {
  return incident.status !== "resolved";
}

export interface CommanderView {
  /** SRE, incident chưa có IC → nút "Nhận xử lý". */
  canClaim: boolean;
  /** IC hiện tại hoặc Team Lead → nút "Chuyển IC" / "Giao IC". */
  canTransfer: boolean;
  isMe: boolean;
  /** SRE có thể nhận IC khi chuyển (khác IC hiện tại). */
  targets: string[];
}

export function commanderView(
  incident: Pick<Incident, "commander" | "status">,
  user: Pick<User, "username" | "role"> | null,
): CommanderView {
  const isMe = !!user && incident.commander === user.username;
  const isLead = user?.role === "lead";
  const open = commanderOpen(incident);
  return {
    canClaim: open && user?.role === "sre" && !incident.commander,
    canTransfer: open && (isMe || isLead),
    isMe,
    targets: SRE_ACCOUNTS.filter((u) => u !== incident.commander),
  };
}
