// Phiên bản đang chạy (G4-18): cùng dạng cho GET /api/v1/version (backend) và GET /version (web),
// hiện ở trang Cài đặt để kiểm nhanh CD đã lên chưa.

export const MOCK_RELEASE_VERSION = "v2.4.0";

export const REPO_URL = "https://github.com/AI20K-Build-Phase-Cohort-5/P-060";

export interface VersionInfo {
  /** Tag deploy: vX.Y.Z (production), sha-<commit> (testing), main (áp tay), dev (máy dev). */
  version: string;
  /** Commit nướng trong image lúc build ("unknown" khi build tay). */
  git_sha: string;
  /** Ngày commit (ISO 8601), null khi build tay. */
  commit_date: string | null;
  /** Môi trường: testing | production (deploy.yml), development (máy dev / áp tay), test (CI). */
  env: string;
  /** Giờ process khởi động (ISO 8601). */
  started_at: string;
}

const SHA_RE = /^[0-9a-f]{7,40}$/;

/** 7 ký tự đầu như `git log --oneline` / GitHub; null khi không phải commit (unknown, —). */
export function shortSha(sha: string): string | null {
  return SHA_RE.test(sha) ? sha.slice(0, 7) : null;
}

/** Tag đáng hiện cạnh commit: bỏ sha-<commit> vì trùng với commit. */
export function displayTag(version: string): string | null {
  return /^sha-[0-9a-f]+$/.test(version) ? null : version;
}

export function commitUrl(sha: string): string | null {
  return shortSha(sha) ? `${REPO_URL}/commit/${sha}` : null;
}

/** "27/11 16:05" theo giờ máy xem; null khi thiếu hoặc sai định dạng. */
export function formatDateTime(iso: string | null, timeZone?: string): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  // Ghép tay: định dạng "vi-VN" khác nhau giữa trình duyệt / Node (27/11 hay 27-11, giờ trước hay sau).
  const parts = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone }).formatToParts(d);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${get("day")}/${get("month")} ${get("hour")}:${get("minute")}`;
}

/** Thời gian đã chạy dạng ngắn: "vừa xong", "12 phút", "3 giờ 5 phút", "2 ngày 4 giờ". */
export function formatUptime(startedAt: string, now: number = Date.now()): string | null {
  const start = new Date(startedAt).getTime();
  if (Number.isNaN(start)) return null;
  const min = Math.max(0, Math.floor((now - start) / 60_000));
  if (min < 1) return "vừa xong";
  if (min < 60) return `${min} phút`;
  const h = Math.floor(min / 60);
  if (h < 24) return min % 60 ? `${h} giờ ${min % 60} phút` : `${h} giờ`;
  const d = Math.floor(h / 24);
  return h % 24 ? `${d} ngày ${h % 24} giờ` : `${d} ngày`;
}

/** Backend và web phải cùng commit sau một lần deploy; khác nhau nghĩa là một bên chưa lên. */
export function commitMismatch(a: VersionInfo, b: VersionInfo): boolean {
  return shortSha(a.git_sha) !== null && shortSha(b.git_sha) !== null && a.git_sha !== b.git_sha;
}
