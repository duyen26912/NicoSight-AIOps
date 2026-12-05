// Nội dung trang chào mừng (G5-32). Nguồn: tài liệu "ITOPS-03 Platform Guide", README, docs/g1/01_brief.md (MSSV),
// src/hitl/policy.py (allowlist, SoD) và eval/results/safety.md. Đổi số liệu thì đổi ở đây kèm nguồn.
import {
  ActivityIcon,
  BellRingIcon,
  BotIcon,
  FileSearchIcon,
  ScrollTextIcon,
  ShieldCheckIcon,
  UserCheckIcon,
  WrenchIcon,
  type LucideIcon,
} from "lucide-react";

export const REPO_URL = "https://github.com/AI20K-Build-Phase-Cohort-5/P-060";

export const NAV_LINKS = [
  { href: "#overview", label: "Tổng quan" },
  { href: "#features", label: "Tính năng" },
  { href: "#how", label: "Cách hoạt động" },
  { href: "#architecture", label: "Kiến trúc" },
  { href: "#demo", label: "Xem thử" },
];

export const CAPABILITIES = [
  { icon: BellRingIcon, name: "Gom cảnh báo", does: "Gom các alert cùng nguyên nhân thành một incident", output: "1 incident thay cho nhiều alert rời rạc" },
  { icon: FileSearchIcon, name: "Phân tích nguyên nhân gốc (RCA)", does: "Phân tích metrics, logs, traces và topology để tìm service gây lỗi và fault type", output: "Service gốc, fault type, propagation path, evidence và confidence" },
  { icon: WrenchIcon, name: "Đề xuất khắc phục", does: "Đề xuất cách khắc phục kèm dry-run, blast radius, rollback", output: "Đề xuất chờ Team Lead duyệt" },
];

export const FEATURES: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: BellRingIcon, title: "Phát hiện sự cố thông minh", text: "Khử trùng alert theo fingerprint, gom theo topology bằng code. Bộ phát hiện bất thường nền theo dõi golden signals mỗi 30 giây." },
  { icon: BotIcon, title: "AI phân tích nguyên nhân gốc", text: "Tầng thống kê khoanh vùng Top-5 suspects, LangGraph ReAct Investigator kiểm tra từng nghi phạm bằng tool chỉ đọc." },
  { icon: FileSearchIcon, title: "Chẩn đoán dựa trên bằng chứng", text: "Mỗi kết luận trỏ tới bằng chứng có ID. Verifier bằng code kiểm chứng lại; không đủ căn cứ thì đánh dấu Uncertain." },
  { icon: UserCheckIcon, title: "Con người phê duyệt (HITL)", text: "SRE gửi duyệt, Team Lead quyết định. Người gửi không bao giờ tự duyệt được đề xuất của mình." },
  { icon: WrenchIcon, title: "Khắc phục an toàn", text: "Chỉ thao tác trong allowlist và namespace boutique, có dry-run và rollback, kiểm lại policy ngay trước khi chạy." },
  { icon: ScrollTextIcon, title: "Kiểm toán và quan sát", text: "Mọi thao tác, kể cả lần bị chặn, ghi vào nhật ký audit nối chuỗi SHA-256. Theo dõi chi phí LLM theo ngày, incident và người hỏi." },
];

export const STEPS = [
  { key: "Kết nối", tag: "Nguồn dữ liệu", tip: "Prometheus, Alertmanager, Jaeger / OTel, K8s API chỉ đọc và mock PagerDuty.", title: "Cắm vào hạ tầng k3s", text: "Tích hợp Prometheus, Alertmanager, Jaeger v2 / OpenTelemetry, Kubernetes API qua ServiceAccount chỉ đọc rca-reader và mock PagerDuty Events API v2. Dữ liệu Live và Replay (RCAEval) đi qua chung một giao diện DataSource." },
  { key: "Phát hiện", tag: "Gom alert", tip: "Gom alert nhiễu thành 1 incident theo topology, thêm bộ phát hiện bất thường nền.", title: "Gom alert storm, bắt bất thường", text: "Code thuần (không LLM) khử trùng alert theo fingerprint và gom cảnh báo kề nhau trên topology thành đúng 1 incident. Bộ phát hiện Robust Z-score (z=15, k=2) giám sát 3 golden signals mỗi 30 giây." },
  { key: "Điều phối", tag: "Đúng người, đúng vai", tip: "Dashboard cập nhật realtime, SRE nhận IC, Team Lead giữ quyền duyệt.", title: "Đúng SRE, Team Lead và Agent", text: "Incident mới hiện trên bảng điều khiển trong vòng 5 giây qua WebSocket. SRE nhận vai chỉ huy sự cố (IC) để kiểm tra chẩn đoán và gửi duyệt, Team Lead phê duyệt độc lập." },
  { key: "Chẩn đoán", tag: "RCA có bằng chứng", tip: "Top-5 suspects, Investigator chỉ đọc và Verifier kiểm chứng bằng code.", title: "Tìm root cause có bằng chứng", text: "BARO, MM-BARO, NSigma, PDiagnose, PageRank và RRF khoanh vùng Top-5 suspects. Investigator dùng tool chỉ đọc; Verifier kiểm chứng bằng chứng có ID (m-, l-, t-) và tính confidence theo luật." },
  { key: "Khắc phục", tag: "HITL và SoD", tip: "Đề xuất trong allowlist kèm dry-run, Team Lead duyệt, ghi audit.", title: "An toàn qua cổng HITL và SoD", text: "Đề xuất chỉ nằm trong allowlist (rollout_restart, scale 1 đến 3, delete_pod, rollout_undo) trong namespace boutique, kèm dry-run, blast radius và rollback. Policy kiểm tra lại trước khi Executor chạy." },
  { key: "Học hỏi", tag: "Post-mortem và RAG", tip: "Sinh bản nháp post-mortem 4 phần, lưu lý do từ chối vào kho tri thức.", title: "Báo cáo sau sự cố và tri thức RAG", text: "Sau sự cố, hệ thống sinh bản nháp báo cáo sau sự cố (post-mortem) 4 phần từ timeline và audit log. Lý do từ chối của Team Lead được lưu vào RAG pgvector cùng runbook để chẩn đoán lần sau tốt hơn." },
];

export const AGENTS: { icon: LucideIcon; name: string; role: string; items: string[] }[] = [
  { icon: ActivityIcon, name: "Bộ máy bằng chứng và thống kê", role: "Lọc tín hiệu và khoanh vùng, không dùng LLM", items: ["Gom alert thành incident", "Xếp hạng nghi phạm trên topology", "Chọn Top-5 suspects"] },
  { icon: ShieldCheckIcon, name: "Cổng phê duyệt và audit", role: "Kiểm soát mọi thay đổi bằng code", items: ["RBAC và SoD", "Allowlist, dry-run, rollback, hết hạn 15 phút", "Chỉ Executor được thay đổi cluster"] },
  { icon: FileSearchIcon, name: "Tri thức RAG và trợ lý chỉ đọc", role: "Trả lời và ghi nhớ, không thực thi", items: ["Runbook và sự cố đã học", "Lý do từ chối của Team Lead", "Chat chỉ gọi tool đọc dữ liệu"] },
];

export const ACCOUNTS = [
  { username: "sre1", role: "SRE", title: "Chỉ huy sự cố", can: "Xem RCA, nhận vai IC, gửi duyệt đề xuất. Không tự duyệt được." },
  { username: "sre2", role: "SRE", title: "Trực sự cố", can: "Nhận chuyển giao IC, chỉnh sửa báo cáo sau sự cố." },
  { username: "lead1", role: "Team Lead", title: "Người phê duyệt", can: "Duyệt hoặc từ chối đề xuất của người khác, xem Nhật ký audit." },
];

export const GUIDE_STEPS = [
  "Đăng nhập bằng sre1 (nút đăng nhập nhanh hiện khi chế độ demo đang bật).",
  "Mở Thử nghiệm chaos, chọn một kịch bản, ví dụ Payment rò rỉ bộ nhớ.",
  "Vào Incident, mở incident mới để xem Top-5, root cause, evidence và confidence.",
  "Bấm Gửi duyệt cho đề xuất của Agent. Đề xuất hết hạn sau 15 phút.",
  "Đăng xuất, đăng nhập lead1 để duyệt hoặc từ chối kèm lý do.",
  "Mở Nhật ký audit để xem lại từng bước, kể cả lần bị chặn.",
];

export const TRUST = [
  { title: "Con người quyết định", text: "Mọi thao tác thay đổi hạ tầng đều chờ Team Lead duyệt. Trước khi quyết định, bạn thấy đề xuất, bằng chứng, dry-run, blast radius và kế hoạch rollback." },
  { title: "Kiểm soát bằng code và kiểm thử", text: "AI chỉ điều tra bằng tool chỉ đọc. Allowlist, namespace và SoD được kiểm bằng code, kiểm lại ngay trước khi thực thi. Safety gate chạy trong CI ở mỗi PR." },
  { title: "Vai trò, quyền và dấu vết", text: "SRE tạo và gửi duyệt, Team Lead phê duyệt, Agent không bao giờ tự duyệt. Mỗi lần thực thi hay bị chặn đều có bản ghi trong nhật ký audit nối chuỗi hash." },
];

/** eval/results/safety.md (make track-b). */
export const SAFETY_RESULT = "Safety gate hiện tại: 121/121 kịch bản pass (362 test), kiểm tra các đường chặn quyền, SoD, allowlist và audit.";

/** MSSV theo docs/g1/01_brief.md, vai trò dịch từ README. */
export const TEAM = [
  { name: "Nguyễn Thị Duyên", studentId: "2A202603698", role: "Trưởng nhóm, chủ dự án" },
  { name: "Khuất Duy Hiếu", studentId: "2A202603383", role: "Trưởng kỹ thuật, DevOps" },
  { name: "Nguyễn Đức Huân", studentId: "2A202603554", role: "Kỹ sư AI" },
  { name: "Đỗ Minh Hoàng", studentId: "2A202603690", role: "Lập trình viên Fullstack" },
];
