// Logic thuần của tour hướng dẫn lần đầu (G5-39): danh sách bước, chuyển bước, trạng thái đã xem theo user.
// UI nằm ở components/product-tour.tsx; file này không đụng DOM nên test được bằng vitest.
import { NAV_VI } from "@/lib/i18n";

/** Hình minh hoạ trong card: mỗi màn một hình vẽ bằng SVG/JSX (components/tour-illustrations.tsx). */
export type TourArt = "welcome" | "dashboard" | "incidents" | "approvals" | "agent" | "memory" | "audit";

export interface TourStep {
  /** Mục sidebar được làm nổi: trùng `href` trong NAV_GROUPS; null = lời chào (modal giữa màn hình). */
  href: string | null;
  title: string;
  description: string;
  art: TourArt;
  /** Nhãn nhóm hiện phía trên tiêu đề (chỉ các bước có card). */
  kicker?: string;
  /** Ô "Lưu ý" dưới mô tả. */
  note?: string;
}

/** Lời chào: modal lớn ở giữa, đứng trước chuỗi bước. */
export const TOUR_WELCOME: TourStep = {
  href: null,
  title: "Cùng NicoSight xử lý sự cố nhanh hơn",
  description:
    "NicoSight gom cảnh báo, tự tìm nguyên nhân gốc và đề xuất cách khắc phục để bạn duyệt. Mất khoảng một phút để xem các màn chính.",
  art: "welcome",
};

/** Các bước gắn với mục sidebar thật (mỗi bước một mục). */
export const TOUR_STEPS: TourStep[] = [
  {
    href: "/dashboard",
    kicker: "Tổng quan",
    title: NAV_VI.dashboard,
    description:
      "Đây là màn hình đầu tiên bạn thấy mỗi ngày. Số incident, incident nghiêm trọng, MTTR và các service đang có vấn đề được gom về một chỗ, theo kỳ và bộ lọc bạn chọn ở đầu trang. Nhìn một lượt là biết hệ thống đang ổn hay cần xử lý ngay.",
    note: "Bấm biểu tượng dấu hỏi cạnh mỗi chỉ số để xem cách tính.",
    art: "dashboard",
  },
  {
    href: "/incidents",
    kicker: "Vận hành",
    title: NAV_VI.incidents,
    description:
      "Mỗi cảnh báo được gom thành một incident. Mở một incident để xem nguyên nhân gốc do agent chẩn đoán, độ tin cậy, các bằng chứng đi kèm và dòng thời gian xử lý, thay vì phải tự lục log từng hệ thống.",
    note: "Số màu đỏ cạnh mục này là số incident đang mở.",
    art: "incidents",
  },
  {
    href: "/approvals",
    kicker: "Vận hành",
    title: NAV_VI.approvals,
    description:
      "Agent chỉ đề xuất cách khắc phục, không tự làm. Bạn xem phạm vi ảnh hưởng và phương án hoàn tác rồi duyệt hoặc từ chối. Chỉ khi được duyệt, thao tác mới được thực thi và ghi vào nhật ký.",
    note: "Mọi quyết định duyệt đều được lưu lại để truy vết sau này.",
    art: "approvals",
  },
  {
    href: "/agent",
    kicker: "Vận hành",
    title: NAV_VI.agent,
    description:
      "Hỏi agent bằng tiếng Việt về service, incident hay tình trạng hệ thống. Agent trả lời dựa trên dữ liệu thật và kho tri thức của nhóm, kèm nguồn để bạn kiểm tra lại.",
    note: "Agent có bộ lọc chặn các yêu cầu độc hại trước khi xử lý.",
    art: "agent",
  },
  {
    href: "/memory",
    kicker: "Vận hành",
    title: NAV_VI.memory,
    description:
      "Nơi lưu runbook và những sự cố đã xử lý. Khi gặp lại lỗi tương tự, bạn và agent tra cứu cách đã làm trước đó, nên người mới vào nhóm cũng xử lý được nhanh hơn.",
    note: "Có thể tìm theo từ khoá hoặc theo ý nghĩa của câu hỏi.",
    art: "memory",
  },
  {
    href: "/audit",
    kicker: "Quản trị",
    title: NAV_VI.audit,
    description:
      "Mọi hành động quan trọng, từ lời gọi agent đến phê duyệt và thay đổi cấu hình, đều được ghi lại: ai làm, lúc nào, trên đối tượng nào. Dùng khi cần rà soát hoặc giải trình sau sự cố.",
    note: "Nhật ký chỉ để xem, không thể sửa hay xoá.",
    art: "audit",
  },
];

/** Tổng số bước có card (không tính lời chào). */
export const TOUR_LENGTH = TOUR_STEPS.length;

/** Bước kế: giữ nguyên ở bước cuối (bấm "Bắt đầu ngay" là kết thúc, do UI xử lý). */
export function nextIndex(index: number, length: number = TOUR_LENGTH): number {
  return Math.min(Math.max(index, 0) + 1, length - 1);
}

/** Bước trước: không lùi quá bước đầu. */
export function prevIndex(index: number): number {
  return Math.max(index - 1, 0);
}

export function isLastStep(index: number, length: number = TOUR_LENGTH): boolean {
  return index >= length - 1;
}

/** Nhãn nút chính: bước cuối là "Bắt đầu ngay". */
export function primaryLabel(index: number, length: number = TOUR_LENGTH): string {
  return isLastStep(index, length) ? "Bắt đầu ngay" : "Tiếp tục";
}

// ---- Trạng thái đã xem ----

export const TOUR_KEY_PREFIX = "nicosight.tour.";
/** Tăng khi đổi nội dung tour đáng kể để hiện lại cho người đã xem bản cũ. */
export const TOUR_VERSION = 1;

/** Phần của Storage mà logic cần (localStorage hoặc bản giả trong test). */
export type TourStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export function tourKey(username: string): string {
  return `${TOUR_KEY_PREFIX}${username}`;
}

/** Đã xem tour (bản hiện tại) hay chưa. Storage lỗi (chế độ riêng tư) coi như đã xem để không làm phiền. */
export function hasSeenTour(storage: TourStorage | null, username: string): boolean {
  if (!storage) return true;
  try {
    return storage.getItem(tourKey(username)) === String(TOUR_VERSION);
  } catch {
    return true;
  }
}

export function markTourSeen(storage: TourStorage | null, username: string): void {
  try {
    storage?.setItem(tourKey(username), String(TOUR_VERSION));
  } catch {
    // Không lưu được thì lần sau hiện lại, không sao.
  }
}

export function resetTour(storage: TourStorage | null, username: string): void {
  try {
    storage?.removeItem(tourKey(username));
  } catch {
    // bỏ qua
  }
}

/** Mục sidebar có thật để làm nổi không (khi vai trò hoặc cấu hình ẩn mục thì bỏ bước đó). */
export function availableSteps(hrefs: ReadonlySet<string>): TourStep[] {
  return TOUR_STEPS.filter((s) => s.href === null || hrefs.has(s.href));
}
