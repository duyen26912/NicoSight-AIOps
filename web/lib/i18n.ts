// Chuỗi hiển thị dùng chung của dashboard (G4-15: Việt hoá toàn bộ giao diện). Gom một chỗ để rà soát và sửa đồng bộ.
//
// Quy ước:
// - Giao diện tiếng Việt. Giữ nguyên tiếng Anh các thuật ngữ không có từ Việt thông dụng: incident, root cause,
//   rollout restart, scale, dry-run, runbook, Deployment (và tên riêng: Grafana, Prometheus, PromQL, Jaeger,
//   Alertmanager, PagerDuty, NicoSight, SRE, Team Lead, AI, MTTR / MTTD).
// - Chỉ đổi CHỮ HIỂN THỊ. Giá trị gửi / nhận API (enum backend như `awaiting_approval`) giữ nguyên làm khoá map.
// - Map nhãn enum phải phủ đúng tập giá trị của backend (components/label-standards.test.ts kiểm).
import type {
  Confidence,
  EvidenceSource,
  IncidentStatus,
  ProposalAction,
  ProposalStatus,
  RemediationEffect,
  ReviewStatus,
  Severity,
  StepStatus,
} from "@/lib/types";

/** Trạng thái incident (src/models/incident.py). */
export const INCIDENT_STATUS_VI: Record<IncidentStatus, string> = {
  new: "Mới",
  diagnosing: "Đang chẩn đoán",
  uncertain: "Không chắc",
  awaiting_approval: "Chờ duyệt",
  executing: "Đang thực thi",
  resolved: "Đã xử lý",
  rejected: "Bị từ chối",
  expired: "Hết hạn",
  failed: "Thất bại",
};

/** Trạng thái đề xuất (src/models/proposal.py). */
export const PROPOSAL_STATUS_VI: Record<ProposalStatus, string> = {
  draft: "Bản nháp",
  pending: "Chờ duyệt",
  executing: "Đang thực thi",
  executed: "Đã thực thi",
  rejected: "Bị từ chối",
  expired: "Hết hạn",
  rolled_back: "Đã hoàn tác",
  escalated: "Chuyển cấp trên",
};

/** Trạng thái review post-mortem sau sự cố (G6-9, src/models/postmortem.py): trục riêng, không thay trạng thái incident.
 * v2.39: nhãn nói về bản post-mortem (đã ghi / cần sửa / đã duyệt), danh sách chỉ hiện badge khi đã có bản ghi. */
export const REVIEW_STATUS_VI: Record<ReviewStatus, string> = {
  not_ended: "Chưa kết thúc",
  pending: "Cần post-mortem",
  not_required: "Không cần post-mortem",
  in_review: "Đã ghi post-mortem",
  changes_requested: "Post-mortem cần sửa",
  closed: "Post-mortem đã duyệt",
};

/**
 * Mức độ alert / incident (4 giá trị backend; không dùng P1–P4, spec D6). Nhãn hiển thị là mã SEV (G5-36, quy ước của
 * nhóm, bắt đầu từ SEV0 = nặng nhất), nghĩa tiếng Việt ở `SEVERITY_VI` dùng cho tooltip và bộ lọc.
 */
export const SEVERITY_SEV: Record<Severity, string> = { critical: "SEV0", error: "SEV1", warning: "SEV2", info: "SEV3" };

/** Nghĩa tiếng Việt của từng mức. */
export const SEVERITY_VI: Record<Severity, string> = {
  critical: "Nghiêm trọng",
  error: "Lỗi",
  warning: "Cảnh báo",
  info: "Thông tin",
};

/** Độ tin cậy chẩn đoán (backend tính từ Verifier / consensus). */
export const CONFIDENCE_VI: Record<Confidence, string> = {
  high: "Cao",
  medium: "Trung bình",
  uncertain: "Không chắc",
};

export const EVIDENCE_SOURCE_VI: Record<EvidenceSource, string> = {
  metrics: "Metrics",
  logs: "Log",
  traces: "Trace",
  topology: "Topology",
  changes: "Thay đổi",
};

export const REMEDIATION_EFFECT_VI: Record<RemediationEffect, string> = {
  effective: "Có hiệu quả",
  not_effective: "Không hiệu quả",
  unknown: "Chưa rõ hiệu quả",
};

export const MEMORY_VI = {
  postmortems: "Post-mortem",
  rejections: "Đề xuất bị từ chối",
  used: "Đang dùng",
  unused: "Không dùng",
  service: "Service gốc",
  faultType: "Loại lỗi",
  remediation: "Hiệu quả xử lý",
} as const;

/** Hành động trong allowlist — thuật ngữ Kubernetes giữ tiếng Anh. */
export const ACTION_VI: Record<ProposalAction, string> = {
  rollout_restart: "rollout restart",
  scale: "scale",
  delete_pod: "xoá pod",
  rollout_undo: "rollout undo",
};

/** Tên sự kiện timeline theo `kind` của backend (src/hitl/proposals.py, src/services/incident_service.py). */
export const TIMELINE_VI: Record<string, string> = {
  incident_opened: "Phát hiện incident",
  alert_firing: "Gom alert",
  alert_acknowledged: "Đã xác nhận alert",
  alert_resolved: "Alert đã hết",
  diagnosis_started: "Bắt đầu chẩn đoán",
  rca_completed: "Chẩn đoán xong",
  diagnosis_finished: "Kết thúc chẩn đoán",
  proposal_created: "Tạo đề xuất xử lý",
  proposal_submitted: "Gửi duyệt",
  proposal_approved: "Đã duyệt",
  proposal_rejected: "Bị từ chối",
  proposal_expired: "Hết hạn duyệt",
  execution_finished: "Thực thi xong",
  incident_resolved: "Incident đã xử lý",
  commander_assigned: "Nhận Incident Commander",
  commander_transferred: "Chuyển Incident Commander",
  // G6-9: post-mortem + review sau sự cố
  postmortem_saved: "Lưu post-mortem",
  review_closed: "Đóng review post-mortem",
  review_returned: "Trả lại post-mortem",
  review_reopened: "Mở lại review post-mortem",
};

export const TIMELINE_CATEGORY_VI = {
  alert: "Alert",
  diagnosis: "AI chẩn đoán",
  approval: "Phê duyệt",
  system: "Hệ thống",
} as const;

/** Người thực hiện không phải người dùng (timeline, audit). */
export const ACTOR_VI = {
  agent: "AI Agent",
  system: "Hệ thống",
} as const;

/** Menu chính (components/app-nav.ts) và chân sidebar. */
export const NAV_VI = {
  groupOperations: "Vận hành",
  groupAdmin: "Quản trị",
  groupLab: "Thử nghiệm",
  approvals: "Phê duyệt",
  dashboard: "Tổng quan",
  audit: "Nhật ký audit",
  finops: "Chi phí LLM", // G5-36: trang chỉ có chi phí gọi LLM (sổ llm_usage), không phải FinOps hạ tầng
  evaluation: "Đánh giá", // G5-45: số benchmark RCAEval / live / safety
  incidents: "Incident",
  chaos: "Thử nghiệm Chaos",
  agent: "Trợ lý AI",
  memory: "Kho tri thức",
  settings: "Cài đặt",
  help: "Trợ giúp",
  version: "Phiên bản",
} as const;

/** Nhãn trường / cột dùng lại ở nhiều màn. */
export const FIELD_VI = {
  service: "Service",
  severity: "Mức độ",
  confidence: "Độ tin cậy",
  actor: "Người thực hiện",
  resource: "Đối tượng",
  resourceId: "Mã đối tượng",
  incidentId: "Mã incident",
  target: "Đối tượng",
  requester: "Người gửi duyệt",
  replicas: "Số replica",
  rollback: "Hoàn tác",
  blastRadius: "Phạm vi ảnh hưởng",
  namespace: "Namespace",
  model: "Model",
  tool: "Công cụ",
  query: "Truy vấn",
  rank: "Hạng",
  detail: "Chi tiết",
  copy: "Sao chép",
} as const;

/** Tab "Quá trình chẩn đoán" (G5-31): tên chặng. */
export const TRACE_STAGE_VI = {
  alert: "Alert → Incident",
  evidence: "Evidence layer",
  investigate: "Điều tra ReAct",
  rag: "Tra tài liệu (RAG)",
  verify: "Verifier",
  consensus: "Self-consistency",
  propose: "Đề xuất và Policy",
  other: "Bước khác",
} as const;

/** Tên bước (tên span của backend, src/services/agent_trace.py); bước lạ giữ nguyên tên. */
export const TRACE_STEP_VI: Record<string, string> = {
  topology: "Dựng topology",
  ranking: "Xếp hạng nghi phạm",
  collect: "Thu thập bằng chứng",
  rag: "Tổng hợp tài liệu",
  search_knowledge: "Tìm runbook và incident cũ",
  recall_live_memory: "Nhớ lại lý do từ chối và post-mortem",
};

export const STEP_STATUS_VI: Record<StepStatus, string> = {
  running: "Đang chạy",
  ok: "Hoàn tất",
  warning: "Cảnh báo",
  error: "Lỗi",
};

/** Lý do agent bị ép kết luận (src/agents/react_investigator.py). */
export const TRACE_FORCED_VI: Record<string, string> = {
  max_iterations: "hết số vòng",
  budget: "hết ngân sách",
  timeout: "sắp hết thời gian",
};

/** Phương pháp xếp hạng nghi phạm: khoá của `per_method`. */
export const RANK_METHOD_LABEL: Record<string, string> = {
  baro: "BARO",
  mm_baro: "MM-BARO",
  nsigma: "NSigma",
  pdiagnose: "PDiagnose",
  pagerank: "PageRank",
  rrf: "RRF",
};

/** Tháng viết tắt cho định dạng ngày ngắn ("20 Th11, 09:30"). */
export const MONTH_SHORT_VI = ["Th1", "Th2", "Th3", "Th4", "Th5", "Th6", "Th7", "Th8", "Th9", "Th10", "Th11", "Th12"];
