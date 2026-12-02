// Incident Commander (G5-21): ai được nhận / chuyển IC, gợi ý khi gửi duyệt. Chỉ để HIỂN THỊ — luật thật ở backend
// (src/hitl/policy.py); bấm vẫn gửi lên backend để kiểm tra và ghi audit.
import type { Incident, User } from "@/lib/types";

/** Tài khoản SRE cố định (src/services/auth.py ACCOUNTS): người nhận khi chuyển IC. */
export const SRE_ACCOUNTS = ["sre1", "sre2"] as const;

export interface CommanderView {
  /** SRE, incident chưa có IC → nút "Nhận xử lý". */
  canClaim: boolean;
  /** IC hiện tại hoặc Team Lead → nút "Chuyển IC" / "Giao IC". */
  canTransfer: boolean;
  isMe: boolean;
  /** SRE có thể nhận IC khi chuyển (khác IC hiện tại). */
  targets: string[];
}

export function commanderView(incident: Pick<Incident, "commander">, user: Pick<User, "username" | "role"> | null): CommanderView {
  const isMe = !!user && incident.commander === user.username;
  const isLead = user?.role === "lead";
  return {
    canClaim: user?.role === "sre" && !incident.commander,
    canTransfer: isMe || isLead,
    isMe,
    targets: SRE_ACCOUNTS.filter((u) => u !== incident.commander),
  };
}

/**
 * Gợi ý dưới nút Gửi duyệt: chỉ IC gửi duyệt; chưa có IC thì người gửi thành IC. Không áp dụng cho Team Lead
 * (đã có gợi ý "Chỉ SRE gửi duyệt").
 */
export function submitCommanderHint(
  incident: Pick<Incident, "commander">,
  user: Pick<User, "username" | "role"> | null,
): { blocked: boolean; text: string } | null {
  if (user?.role !== "sre") return null;
  if (!incident.commander) return { blocked: false, text: "Gửi duyệt sẽ nhận bạn làm Incident Commander của incident này." };
  if (incident.commander !== user.username) {
    return {
      blocked: true,
      text: `Chỉ Incident Commander (${incident.commander}) được gửi duyệt; bấm vẫn gửi lên backend để kiểm tra.`,
    };
  }
  return null;
}
