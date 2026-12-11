// Logic thuần của hệ thống tour hướng dẫn (G5-39 + mở rộng toàn app và các trang chi tiết):
// - Tour chính ("main"): lời chào + đủ các mục sidebar (tự bỏ mục ẩn theo vai trò như Phê duyệt với SRE).
// - Tour theo trang ("incident-detail", "incident-tech", "finops", "chaos"): chỉ tự bật lần đầu khi user mở đúng trang đó.
//   Trang chi tiết incident có hai tour theo chế độ xem: NicoSight ("incident-detail") và Chi tiết kỹ thuật ("incident-tech").
// UI nằm ở components/product-tour.tsx; file này không đụng DOM nên test được bằng vitest.
import { NAV_VI } from "@/lib/i18n";

export type TourId = "main" | "incident-detail" | "incident-tech" | "finops" | "chaos";
export type PageTourId = Exclude<TourId, "main">;

export const ALL_TOUR_IDS: readonly TourId[] = ["main", "incident-detail", "incident-tech", "finops", "chaos"];

/** Hình minh hoạ trong card: mỗi màn / khu vực một hình vẽ bằng SVG/JSX (components/tour-illustrations.tsx). */
export type TourArt =
  | "welcome"
  | "dashboard"
  | "incidents"
  | "approvals"
  | "agent"
  | "memory"
  | "audit"
  | "finops"
  | "chaos"
  | "evaluation"
  | "settings"
  | "incidentWelcome"
  | "incidentCommander"
  | "incidentViews"
  | "incidentProgress"
  | "incidentStage"
  | "techWelcome"
  | "techTabs"
  | "techOverview"
  | "techProposals"
  | "techSuspects"
  | "techAnalysis"
  | "techTrace"
  | "techAlerts"
  | "techEvidence"
  | "techSources"
  | "techTimeline"
  | "techPostmortem"
  | "finopsWelcome"
  | "finopsRange"
  | "finopsKpi"
  | "finopsDaily"
  | "finopsBreakdown"
  | "finopsTables"
  | "chaosWelcome"
  | "chaosStatus"
  | "chaosFilters"
  | "chaosTable"
  | "chaosReset";

export type TourFeatureIcon =
  | "bell"
  | "crosshair"
  | "zap"
  | "userCheck"
  | "sparkles"
  | "message"
  | "dollar"
  | "layers"
  | "gauge"
  | "shield"
  | "flask"
  | "rotate"
  | "clipboard";

export type TourPlacement = "auto" | "right" | "left" | "bottom" | "top";

export interface TourStep {
  /** Giá trị `data-tour="<target>"` được làm nổi; null = lời chào (modal giữa màn hình). */
  target: string | null;
  /** Mục sidebar trùng `href` trong NAV (chỉ có ở tour chính; bước trong trang để null). */
  href: string | null;
  title: string;
  description: string;
  art: TourArt;
  /** Vị trí ưu tiên đặt card cạnh vùng sáng trên desktop. */
  placement?: TourPlacement;
}

export interface TourFeature {
  icon: TourFeatureIcon;
  label: string;
}

export interface TourConfig {
  id: TourId;
  badge: string;
  welcome: TourStep;
  features: readonly TourFeature[];
  steps: readonly TourStep[];
  finishLabel: string;
}

/** Lời chào tour chính: modal lớn ở giữa, đứng trước chuỗi bước sidebar. */
export const TOUR_WELCOME: TourStep = {
  target: null,
  href: null,
  title: "Cách làm việc trên NicoSight",
  description:
    "NicoSight gom cảnh báo, tự tìm nguyên nhân gốc và đề xuất cách khắc phục để bạn duyệt. Xem nhanh đầy đủ các màn hình chính trong một phút.",
  art: "welcome",
};

/** Các bước của tour chính: phủ đầy đủ mọi mục điều hướng trong ứng dụng. */
export const TOUR_STEPS: TourStep[] = [
  {
    target: "/dashboard",
    href: "/dashboard",
    title: NAV_VI.dashboard,
    description:
      "Đây là màn hình đầu tiên bạn thấy mỗi ngày. Số incident, incident nghiêm trọng, MTTR và các service đang có vấn đề được gom về một chỗ, theo kỳ và bộ lọc bạn chọn ở đầu trang. Nhìn một lượt là biết hệ thống đang ổn hay cần xử lý ngay.",
    art: "dashboard",
    placement: "right",
  },
  {
    target: "/incidents",
    href: "/incidents",
    title: NAV_VI.incidents,
    description:
      "Mỗi cảnh báo được gom thành một incident. Mở một incident để xem nguyên nhân gốc do agent chẩn đoán, độ tin cậy, các bằng chứng đi kèm và dòng thời gian xử lý, thay vì phải tự lục log từng hệ thống.",
    art: "incidents",
    placement: "right",
  },
  {
    target: "/approvals",
    href: "/approvals",
    title: NAV_VI.approvals,
    description:
      "Agent chỉ đề xuất cách khắc phục, không tự làm. Team Lead xem phạm vi ảnh hưởng và phương án hoàn tác rồi duyệt hoặc từ chối. Chỉ khi được duyệt, thao tác mới được thực thi và ghi vào nhật ký.",
    art: "approvals",
    placement: "right",
  },
  {
    target: "/agent",
    href: "/agent",
    title: NAV_VI.agent,
    description:
      "Hỏi agent bằng tiếng Việt về service, incident hay tình trạng hệ thống. Agent trả lời dựa trên dữ liệu thật và kho tri thức của nhóm, kèm nguồn để bạn kiểm tra lại.",
    art: "agent",
    placement: "right",
  },
  {
    target: "/memory",
    href: "/memory",
    title: NAV_VI.memory,
    description:
      "Nơi lưu runbook, post-mortem và những đề xuất đã từ chối. Khi gặp lại lỗi tương tự, bạn và agent tra cứu cách đã làm trước đó, nên người mới vào nhóm cũng xử lý được nhanh hơn.",
    art: "memory",
    placement: "right",
  },
  {
    target: "/audit",
    href: "/audit",
    title: NAV_VI.audit,
    description:
      "Mọi hành động quan trọng, từ lời gọi agent đến phê duyệt và thay đổi cấu hình, đều được ghi lại: ai làm, lúc nào, trên đối tượng nào. Dùng khi cần rà soát hoặc giải trình sau sự cố.",
    art: "audit",
    placement: "right",
  },
  {
    target: "/finops",
    href: "/finops",
    title: NAV_VI.finops,
    description:
      "Theo dõi chi phí gọi LLM theo ngày so với ngân sách, tách theo thành phần, loại tác vụ và model. Xem nhanh incident nào tốn nhiều chi phí nhất và độ trễ p50, p90 của hệ thống.",
    art: "finops",
    placement: "right",
  },
  {
    target: "/chaos",
    href: "/chaos",
    title: NAV_VI.chaos,
    description:
      "Tiêm sự cố có kiểm soát vào môi trường thử nghiệm để kiểm chứng khả năng phát hiện, chẩn đoán và xử lý của NicoSight. Mỗi sự cố tự động hoàn tác sau 10 phút và có nút khôi phục nhanh.",
    art: "chaos",
    placement: "right",
  },
  {
    target: "/eval",
    href: "/eval",
    title: NAV_VI.evaluation,
    description:
      "Xem NicoSight chẩn đoán đúng đến đâu: agent so với các baseline trên bộ benchmark RCAEval, kết quả chạy live trên k3s và kiểm tra an toàn HITL. Mỗi con số ghi rõ tập dữ liệu Dev hay Test để bạn biết nên tin đến mức nào.",
    art: "evaluation",
    placement: "right",
  },
  {
    target: "/settings",
    href: "/settings",
    title: NAV_VI.settings,
    description:
      "Quản lý tài khoản, giao diện sáng tối, màu chủ đạo, địa chỉ công cụ giám sát và phiên bản đang chạy. Bạn cũng có thể mở lại toàn bộ tour hướng dẫn từ mục Cài đặt bất cứ lúc nào.",
    art: "settings",
    placement: "right",
  },
];

/** Tổng số bước của tour chính (không tính lời chào). */
export const TOUR_LENGTH = TOUR_STEPS.length;

/** Tour theo từng trang chuyên sâu: chỉ tự mở lần đầu khi user vào đúng trang đó. */
export const INCIDENT_DETAIL_TOUR: TourConfig = {
  id: "incident-detail",
  badge: "Chi tiết incident · ~1 phút",
  welcome: {
    target: null,
    href: null,
    title: "Cách xử lý một incident",
    description:
      "Toàn bộ luồng từ gom alert, chẩn đoán nguyên nhân gốc, duyệt phương án khắc phục đến hỏi trợ lý AI đều nằm gọn trong màn hình này.",
    art: "incidentWelcome",
  },
  features: [
    { icon: "userCheck", label: "Nhận phụ trách (IC)" },
    { icon: "sparkles", label: "Theo dõi tiến trình AI" },
    { icon: "message", label: "Duyệt và hỏi trợ lý" },
  ],
  steps: [
    {
      target: "incident-commander",
      href: null,
      title: "Incident Commander",
      description:
        "Mỗi incident có một người phụ trách chính (IC) để tránh thao tác chồng chéo. SRE nhận xử lý để gửi đề xuất khắc phục, hoặc chuyển giao IC cho đồng đội khi bàn giao ca trực.",
      art: "incidentCommander",
      placement: "bottom",
    },
    {
      target: "incident-view-switch",
      href: null,
      title: "Hai chế độ xem",
      description:
        "Chế độ NicoSight tóm gọn tiến trình và nút quyết định để xử lý nhanh. Khi cần đào sâu bằng chứng, lệnh kubectl, top-5 nghi phạm, quá trình chẩn đoán hay viết post-mortem, chuyển sang Chi tiết kỹ thuật.",
      art: "incidentViews",
      placement: "bottom",
    },
    {
      target: "incident-progress",
      href: null,
      title: "Tiến trình xử lý",
      description:
        "Theo dõi trực tiếp các bước từ phát hiện alert, chẩn đoán, đề xuất, phê duyệt đến thực thi và review sau sự cố. Bấm vào bất kỳ bước nào đã qua để xem lại thông tin chi tiết ở cột bên cạnh.",
      art: "incidentProgress",
      placement: "right",
    },
    {
      target: "incident-stage",
      href: null,
      title: "Kết luận và hành động",
      description:
        "Xem nguyên nhân gốc, độ tin cậy, phạm vi ảnh hưởng và kết quả chạy thử dry-run. Tại đây SRE gửi duyệt, Team Lead phê duyệt hoặc từ chối, rồi kiểm tra chỉ số phục hồi sau khi thực thi.",
      art: "incidentStage",
      placement: "left",
    },
    {
      target: "incident-ask",
      href: null,
      title: "Hỏi nhanh Trợ lý AI",
      description:
        "Đặt câu hỏi trực tiếp về incident đang mở mà không cần rời trang. Trợ lý bám sát bằng chứng của sự cố này, trả lời kèm trích dẫn bấm được và có thể ghim sang cột bên phải.",
      art: "agent",
      placement: "top",
    },
  ],
  finishLabel: "Đã hiểu",
};

/** Tour chế độ Chi tiết kỹ thuật (`?view=tech`): thanh tab, từng tab con và nút hỏi Trợ lý AI. */
export const INCIDENT_TECH_TOUR: TourConfig = {
  id: "incident-tech",
  badge: "Chi tiết kỹ thuật, ~2 phút",
  welcome: {
    target: null,
    href: null,
    title: "Điều tra sâu một incident",
    description:
      "Chế độ Chi tiết kỹ thuật gom số liệu, bằng chứng, quá trình chẩn đoán của agent và post-mortem vào mười tab. Dùng khi cần kiểm chứng kết luận của AI hoặc tự điều tra thêm.",
    art: "techWelcome",
  },
  features: [
    { icon: "gauge", label: "Số liệu và bằng chứng" },
    { icon: "crosshair", label: "Kiểm chứng kết luận AI" },
    { icon: "clipboard", label: "Viết post-mortem" },
  ],
  steps: [
    {
      target: "incident-tech-tabs",
      href: null,
      title: "Mười tab chi tiết",
      description:
        "Thanh tab dính dưới đầu trang khi bạn cuộn. Tab đang mở được giữ trên đường dẫn nên gửi link là đồng đội mở đúng chỗ bạn đang xem. Con số cạnh tên tab là số mục bên trong.",
      art: "techTabs",
      placement: "bottom",
    },
    {
      target: "incident-tab-overview",
      href: null,
      title: "Tổng quan",
      description:
        "Số liệu cho người điều tra, không qua LLM: ảnh hưởng tới người dùng so với mức nền trước alert, ba bằng chứng mạnh nhất, những gì vừa thay đổi, diễn biến gần nhất và độ phủ dữ liệu.",
      art: "techOverview",
      placement: "bottom",
    },
    {
      target: "incident-tab-proposals",
      href: null,
      title: "Đề xuất",
      description:
        "Đề xuất khắc phục đầy đủ: thao tác sẽ chạy, kết quả dry-run, phạm vi ảnh hưởng và cách hoàn tác. SRE gửi duyệt, Team Lead duyệt hoặc từ chối, rồi theo dõi tiến trình thực thi ngay tại đây.",
      art: "techProposals",
      placement: "bottom",
    },
    {
      target: "incident-tab-suspects",
      href: null,
      title: "Top-5 & đã loại",
      description:
        "Năm service bất thường nhất theo thống kê, cạnh kết luận của agent cho từng service: nguyên nhân gốc hay đã loại và vì sao. Điểm thống kê đo mức bất thường, không phải xác suất là nguyên nhân.",
      art: "techSuspects",
      placement: "bottom",
    },
    {
      target: "incident-tab-analysis",
      href: null,
      title: "Phân tích AI",
      description:
        "Kết luận của agent: nguyên nhân gốc, loại lỗi, độ tin cậy và đường lan truyền lỗi giữa các service. Khi agent không chắc, tab nêu rõ lý do thay vì đoán.",
      art: "techAnalysis",
      placement: "bottom",
    },
    {
      target: "incident-tab-trace",
      href: null,
      title: "Quá trình chẩn đoán",
      description:
        "Agent đã làm gì và theo thứ tự nào: gom alert, lấy bằng chứng, điều tra ReAct, tra cứu RAG, Verifier kiểm tra lại rồi mới đề xuất. Mở từng chặng để xem input và output đầy đủ.",
      art: "techTrace",
      placement: "bottom",
    },
    {
      target: "incident-tab-alerts",
      href: null,
      title: "Alert",
      description:
        "Các alert đã được gom vào incident này, kèm trạng thái và thời điểm. Mỗi dòng có link mở đúng alert trên Alertmanager, hoặc lịch sử của alert trên Prometheus khi alert đã resolved.",
      art: "techAlerts",
      placement: "bottom",
    },
    {
      target: "incident-tab-evidence",
      href: null,
      title: "Bằng chứng",
      description:
        "Toàn bộ quan sát về sự cố như metrics, log, trace và trạng thái pod, cùng giả thuyết đã loại và các thay đổi trong cửa sổ chẩn đoán. Mã bằng chứng trong kết luận bấm được để nhảy tới đây.",
      art: "techEvidence",
      placement: "bottom",
    },
    {
      target: "incident-tab-sources",
      href: null,
      title: "Nguồn tham khảo",
      description:
        "Tài liệu trong Kho tri thức mà agent dựa vào khi kết luận, như runbook hay post-mortem cũ, nhóm theo loại nguồn. Đây là tài liệu tham khảo, khác với bằng chứng quan sát được từ sự cố.",
      art: "techSources",
      placement: "bottom",
    },
    {
      target: "incident-tab-timeline",
      href: null,
      title: "Dòng thời gian",
      description:
        "Diễn biến sự cố theo thời gian ở trên, hoạt động của con người ở dưới: ai đã xem, gửi duyệt, duyệt hoặc từ chối. Dùng khi cần giải trình hoặc bàn giao ca trực.",
      art: "techTimeline",
      placement: "bottom",
    },
    {
      target: "incident-tab-postmortem",
      href: null,
      title: "Post-mortem",
      description:
        "Bản post-mortem tự sinh từ dòng thời gian, kết luận và đề xuất. SRE sửa rồi lưu, Team Lead review để đóng, trả lại hoặc mở lại. Bản đã đóng được khoá, không sửa thêm.",
      art: "techPostmortem",
      placement: "bottom",
    },
    {
      target: "incident-ask",
      href: null,
      title: "Hỏi Trợ lý AI",
      description:
        "Bấm robot ở góc dưới phải để mở Trợ lý AI ngay trong trang. Trợ lý bám sát bằng chứng của incident này, trả lời kèm trích dẫn bấm được và có thể ghim sang cột bên phải để vừa đọc vừa hỏi.",
      art: "agent",
      placement: "top",
    },
  ],
  finishLabel: "Đã hiểu",
};

export const FINOPS_TOUR: TourConfig = {
  id: "finops",
  badge: "Chi phí LLM · ~1 phút",
  welcome: {
    target: null,
    href: null,
    title: "Kiểm soát chi phí gọi LLM",
    description:
      "Theo dõi toàn bộ chi tiêu token, ngân sách theo ngày và độ trễ gọi model trên NicoSight để tối ưu vận hành AI.",
    art: "finopsWelcome",
  },
  features: [
    { icon: "dollar", label: "Ngân sách theo ngày" },
    { icon: "layers", label: "Phân tách theo model" },
    { icon: "gauge", label: "Đo độ trễ p50 và p90" },
  ],
  steps: [
    {
      target: "finops-range",
      href: null,
      title: "Chọn khoảng thời gian",
      description:
        "Chuyển nhanh giữa 7, 14 hoặc 30 ngày gần nhất để so sánh xu hướng chi tiêu. Kỳ thống kê được giữ ngay trên đường dẫn nên bạn có thể chia sẻ lại đúng góc nhìn cho nhóm.",
      art: "finopsRange",
      placement: "bottom",
    },
    {
      target: "finops-kpi",
      href: null,
      title: "Tổng quan chi tiêu và độ trễ",
      description:
        "Bốn thẻ đầu trang cho thấy tổng chi trong kỳ, mức chi hôm nay so với ngân sách ngày, lượng token vào ra và độ trễ LLM p50, p90 để phát hiện sớm chi phí tăng bất thường.",
      art: "finopsKpi",
      placement: "bottom",
    },
    {
      target: "finops-daily",
      href: null,
      title: "Biểu đồ chi tiêu theo ngày",
      description:
        "So sánh chi phí từng ngày với đường ngân sách đặt trước. Đường ngân sách chỉ dùng để theo dõi và cảnh báo sớm, không chặn quá trình chẩn đoán sự cố đang diễn ra.",
      art: "finopsDaily",
      placement: "top",
    },
    {
      target: "finops-breakdown",
      href: null,
      title: "Phân tách nguồn tiêu thụ",
      description:
        "Xem chi phí phân bổ theo thành phần như RCA, trợ lý chat, nạp tri thức, theo loại gọi và từng model cụ thể để biết chỗ nào nên tối ưu prompt hoặc đổi model gọn hơn.",
      art: "finopsBreakdown",
      placement: "top",
    },
    {
      target: "finops-tables",
      href: null,
      title: "Phân vị và top chi phí",
      description:
        "Kiểm tra chi phí trung vị mỗi incident và mỗi câu chat, đồng thời mở thẳng các incident tốn nhiều chi phí nhất hoặc xem mức sử dụng trợ lý AI theo từng tài khoản.",
      art: "finopsTables",
      placement: "top",
    },
  ],
  finishLabel: "Đã hiểu",
};

export const CHAOS_TOUR: TourConfig = {
  id: "chaos",
  badge: "Thử nghiệm Chaos · ~1 phút",
  welcome: {
    target: null,
    href: null,
    title: "Tiêm sự cố có kiểm soát",
    description:
      "Giả lập lỗi thật trên Online Boutique để kiểm chứng khả năng gom alert, chẩn đoán nguyên nhân gốc và đề xuất khắc phục của NicoSight.",
    art: "chaosWelcome",
  },
  features: [
    { icon: "shield", label: "An toàn có giới hạn" },
    { icon: "flask", label: "Nhiều loại lỗi thực tế" },
    { icon: "rotate", label: "Tự xoá sau 10 phút" },
  ],
  steps: [
    {
      target: "chaos-status",
      href: null,
      title: "Trạng thái và giới hạn an toàn",
      description:
        "Hệ thống chỉ cho chạy một sự cố tại một thời điểm, mỗi tài khoản tối đa một lần mỗi 5 phút và tự dọn sau 10 phút. Bốn thẻ đầu trang cho biết sự cố đang chạy và thời gian chờ còn lại.",
      art: "chaosStatus",
      placement: "bottom",
    },
    {
      target: "chaos-filters",
      href: null,
      title: "Tìm và lọc kịch bản",
      description:
        "Lọc nhanh kịch bản theo loại lỗi như CPU, bộ nhớ, độ trễ mạng, mất gói hoặc pod hỏng, theo service đích hoặc bấm phím gạch chéo để tìm ngay bài kiểm thử cần chạy.",
      art: "chaosFilters",
      placement: "bottom",
    },
    {
      target: "chaos-table",
      href: null,
      title: "Đọc kịch bản và tạo sự cố",
      description:
        "Bấm vào một dòng để mở bảng chi tiết kịch bản, xem trước phạm vi ảnh hưởng và kỳ vọng chẩn đoán trước khi bấm Tạo sự cố. Sau khi tiêm, quay lại màn Incident để theo dõi AI xử lý.",
      art: "chaosTable",
      placement: "top",
    },
    {
      target: "chaos-reset",
      href: null,
      title: "Khôi phục môi trường",
      description:
        "Khi muốn dừng sớm trước mốc tự xoá 10 phút hoặc dọn sự cố tạo ngoài dashboard, Team Lead có thể bấm Khôi phục môi trường để đưa namespace boutique về trạng thái sạch ngay lập tức.",
      art: "chaosReset",
      placement: "bottom",
    },
  ],
  finishLabel: "Đã hiểu",
};

export const MAIN_TOUR: TourConfig = {
  id: "main",
  badge: "Làm quen nhanh · ~1 phút",
  welcome: TOUR_WELCOME,
  features: [
    { icon: "bell", label: "Gom cảnh báo thông minh" },
    { icon: "crosshair", label: "Chẩn đoán nguyên nhân gốc" },
    { icon: "zap", label: "Đề xuất và duyệt khắc phục" },
  ],
  steps: TOUR_STEPS,
  finishLabel: "Bắt đầu ngay",
};

export const TOURS: Record<TourId, TourConfig> = {
  main: MAIN_TOUR,
  "incident-detail": INCIDENT_DETAIL_TOUR,
  "incident-tech": INCIDENT_TECH_TOUR,
  finops: FINOPS_TOUR,
  chaos: CHAOS_TOUR,
};

/**
 * Các tour chuyên sâu thuộc đường dẫn hiện tại; rỗng nếu trang không có tour riêng.
 * Trang chi tiết incident có hai tour (một cho mỗi chế độ xem), trang tự báo tour nào đang dùng (usePageTour).
 */
export function pageToursForPath(pathname: string): readonly PageTourId[] {
  if (/^\/incidents\/[^/]+$/.test(pathname)) return ["incident-detail", "incident-tech"];
  if (pathname === "/finops") return ["finops"];
  if (pathname === "/chaos") return ["chaos"];
  return [];
}

/**
 * Tour đang mở có còn hợp với trang hiện tại không: tour chính luôn hợp; tour trang phải thuộc đường dẫn và trùng tour
 * trang đang báo dùng (`current`, null khi dữ liệu chưa tải xong). Không hợp thì UI ẩn và đóng tour.
 */
export function tourFitsPage(tourId: TourId, pathname: string, current: PageTourId | null): boolean {
  if (tourId === "main") return true;
  return pageToursForPath(pathname).includes(tourId) && (current === null || current === tourId);
}

/** Tour của trang chi tiết incident theo chế độ xem đang mở: `tech` là Chi tiết kỹ thuật, còn lại là NicoSight. */
export function incidentTourForView(view: string): PageTourId {
  return view === "tech" ? "incident-tech" : "incident-detail";
}

/** Bước kế: giữ nguyên ở bước cuối (bấm nút chính ở bước cuối là kết thúc, do UI xử lý). */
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

/** Nhãn nút chính: bước cuối là `finishLabel` (mặc định "Bắt đầu ngay"). */
export function primaryLabel(index: number, length: number = TOUR_LENGTH, finishLabel = "Bắt đầu ngay"): string {
  return isLastStep(index, length) ? finishLabel : "Tiếp tục";
}

// ---- Định vị card cạnh vùng sáng ----

export interface TourBox {
  left: number;
  top: number;
  width: number;
  height: number;
}

const DEFAULT_GAP = 16;
const DEFAULT_MARGIN = 12;

function clamp(v: number, min: number, max: number): number {
  if (max < min) return min;
  return Math.max(min, Math.min(v, max));
}

/**
 * Tính toạ độ đặt card giải thích cạnh `target` trên desktop sao cho không tràn màn hình và ưu tiên không đè vùng sáng.
 * Nếu `target` quá lớn (phủ gần hết màn hình) thì đặt gọn góc dưới phải.
 */
export function computeCardPosition(
  target: TourBox,
  card: { width: number; height: number },
  viewport: { width: number; height: number },
  preferred: TourPlacement = "auto",
  gap = DEFAULT_GAP,
  margin = DEFAULT_MARGIN,
): { left: number; top: number } {
  const maxLeft = viewport.width - card.width - margin;
  const maxTop = viewport.height - card.height - margin;

  const fits = {
    right: target.left + target.width + gap + card.width + margin <= viewport.width,
    left: target.left - gap - card.width >= margin,
    bottom: target.top + target.height + gap + card.height + margin <= viewport.height,
    top: target.top - gap - card.height >= margin,
  };

  const place = (side: "right" | "left" | "bottom" | "top") => {
    if (side === "right") {
      return {
        left: clamp(target.left + target.width + gap, margin, maxLeft),
        top: clamp(target.top + target.height / 2 - card.height / 2, margin, maxTop),
      };
    }
    if (side === "left") {
      return {
        left: clamp(target.left - gap - card.width, margin, maxLeft),
        top: clamp(target.top + target.height / 2 - card.height / 2, margin, maxTop),
      };
    }
    if (side === "bottom") {
      return {
        left: clamp(target.left + target.width / 2 - card.width / 2, margin, maxLeft),
        top: clamp(target.top + target.height + gap, margin, maxTop),
      };
    }
    return {
      left: clamp(target.left + target.width / 2 - card.width / 2, margin, maxLeft),
      top: clamp(target.top - gap - card.height, margin, maxTop),
    };
  };

  const order: ("right" | "left" | "bottom" | "top")[] =
    preferred === "auto"
      ? ["right", "bottom", "top", "left"]
      : [preferred, ...(["right", "bottom", "top", "left"] as const).filter((s) => s !== preferred)];

  for (const side of order) {
    if (fits[side]) return place(side);
  }

  // Không còn chỗ ngoài vùng sáng (target chiếm gần trọn viewport): đặt góc dưới phải để ít che nội dung nhất.
  return { left: clamp(maxLeft, margin, maxLeft), top: clamp(maxTop, margin, maxTop) };
}

// ---- Trạng thái đã xem ----

export const TOUR_KEY_PREFIX = "nicosight.tour.";
/** Tăng khi đổi nội dung tour đáng kể để hiện lại cho người đã xem bản cũ. */
export const TOUR_VERSION = 2;

/** Phần của Storage mà logic cần (localStorage hoặc bản giả trong test). */
export type TourStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export function tourKey(username: string, tourId: TourId = "main"): string {
  return tourId === "main" ? `${TOUR_KEY_PREFIX}${username}` : `${TOUR_KEY_PREFIX}${username}.${tourId}`;
}

/** Đã xem tour (bản hiện tại) hay chưa. Storage lỗi (chế độ riêng tư) coi như đã xem để không làm phiền. */
export function hasSeenTour(storage: TourStorage | null, username: string, tourId: TourId = "main"): boolean {
  if (!storage) return true;
  try {
    return storage.getItem(tourKey(username, tourId)) === String(TOUR_VERSION);
  } catch {
    return true;
  }
}

export function markTourSeen(storage: TourStorage | null, username: string, tourId: TourId = "main"): void {
  try {
    storage?.setItem(tourKey(username, tourId), String(TOUR_VERSION));
  } catch {
    // Không lưu được thì lần sau hiện lại, không sao.
  }
}

export function resetTour(storage: TourStorage | null, username: string, tourId: TourId = "main"): void {
  try {
    storage?.removeItem(tourKey(username, tourId));
  } catch {
    // bỏ qua
  }
}

/** Đặt lại trạng thái đã xem của toàn bộ tour (tour chính + các tour theo trang). */
export function resetAllTours(storage: TourStorage | null, username: string): void {
  for (const id of ALL_TOUR_IDS) resetTour(storage, username, id);
}

/** Mục sidebar có thật để làm nổi không (khi vai trò hoặc cấu hình ẩn mục thì bỏ bước đó). */
export function availableSteps(hrefs: ReadonlySet<string>, steps: readonly TourStep[] = TOUR_STEPS): TourStep[] {
  return steps.filter((s) => s.href === null || hrefs.has(s.href));
}
