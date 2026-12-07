// Ai thấy nút gì ở một đề xuất (v2.41): UI chỉ hiện thao tác người đang đăng nhập được phép làm; thao tác của vai trò
// khác thay bằng một dòng trạng thái ("Đã gửi duyệt · chờ Team Lead", "Chờ SRE gửi duyệt"). Luật thật vẫn ở backend
// (src/hitl/policy.py): request sai vai trò / tự duyệt / không phải IC vẫn bị chặn và ghi audit (tests/safety/).
import { countdown, formatDateTime } from "@/components/incident-display";
import type { Incident, Proposal, User } from "@/lib/types";

export type ProposalButtonsKind = "submit" | "decide" | null;

export interface RoleNote {
  /** success: việc của mình đã xong, đang chờ người khác · info: chờ vai trò khác làm. */
  tone: "success" | "info";
  title: string;
  detail: string;
}

export interface ProposalRoleView {
  buttons: ProposalButtonsKind;
  note: RoleNote | null;
}

type Inc = Pick<Incident, "status" | "commander">;
type Who = Pick<User, "username" | "role"> | null;

/** Nháp / hết hạn nhưng incident đã xử lý xong → không còn gì để gửi duyệt (backend chặn 409 "Incident đã đóng"). */
export function isStaleDraft(p: Pick<Proposal, "status">, incident: Pick<Incident, "status">): boolean {
  return incident.status === "resolved" && (p.status === "draft" || p.status === "expired");
}

function clock(iso: string | null | undefined): string {
  return formatDateTime(iso ?? null);
}

/** Nút + dòng trạng thái cho một đề xuất, theo vai trò người đang xem và thời điểm `nowMs`. */
export function proposalRoleView(p: Proposal, incident: Inc, user: Who, nowMs: number): ProposalRoleView {
  if (!user) return { buttons: null, note: null };
  const sre = user.role === "sre";
  const lead = user.role === "lead";

  if (p.status === "draft" || p.status === "expired") {
    if (isStaleDraft(p, incident)) return { buttons: null, note: null };
    const again = p.status === "expired";
    if (sre) {
      const ic = incident.commander;
      if (ic && ic !== user.username) {
        return {
          buttons: null,
          note: {
            tone: "info",
            title: `Chờ ${ic} (Incident Commander) gửi duyệt${again ? " lại" : ""}`,
            detail: `Chỉ Incident Commander gửi duyệt. Muốn tự gửi thì nhờ ${ic} hoặc Team Lead chuyển IC cho bạn.`,
          },
        };
      }
      return { buttons: "submit", note: null };
    }
    if (lead) {
      const who = incident.commander ? `${incident.commander} (Incident Commander)` : "SRE";
      return {
        buttons: null,
        note: {
          tone: "info",
          title: again ? `Hết hạn · chờ ${who} gửi duyệt lại` : `Chờ ${who} gửi duyệt`,
          detail: "SRE gửi duyệt xong thì đề xuất hiện ở đây và ở trang Phê duyệt để bạn duyệt hoặc từ chối.",
        },
      };
    }
    return { buttons: null, note: null };
  }

  if (p.status === "pending") {
    if (lead) return { buttons: "decide", note: null };
    if (!sre) return { buttons: null, note: null };
    const mine = p.requester === user.username;
    const left = countdown(p.expires_at, nowMs);
    const head = mine ? `Bạn đã gửi duyệt lúc ${clock(p.submitted_at)}.` : `${p.requester ?? "SRE"} đã gửi duyệt lúc ${clock(p.submitted_at)}.`;
    const wait = left
      ? ` Team Lead duyệt hoặc từ chối trước ${clock(p.expires_at)} (còn ${left}). Trang tự cập nhật khi có quyết định.`
      : " Đã quá 15 phút chưa có quyết định: đề xuất sắp chuyển sang Hết hạn, khi đó IC gửi duyệt lại được.";
    const resolved =
      incident.status === "resolved" ? " Incident đã tự hết trong lúc chờ; Team Lead sẽ quyết định có cần chạy nữa không." : "";
    return {
      buttons: null,
      note: {
        tone: mine ? "success" : "info",
        title: mine ? "Đã gửi duyệt · chờ Team Lead" : "Đang chờ Team Lead duyệt",
        detail: head + wait + resolved,
      },
    };
  }

  return { buttons: null, note: null };
}

/** Form / nút "Tự tạo đề xuất": chỉ SRE (backend: ROLE_FORBIDDEN với vai trò khác). */
export function canCreateProposal(user: Who): boolean {
  return user?.role === "sre";
}
