// Sổ tay kịch bản chaos (G5-36): nội dung drawer chi tiết ở trang /chaos, phục vụ test và demo.
// Nguồn: manifest `infra/manifests/chaos-examples/<id>.yaml` (comment đầu file), luật alert
// `infra/manifests/monitoring/rules-*.yaml`, nhãn và kết quả các lần chạy trước (`eval/manual/cases.yaml`,
// `eval/live/runs/b1/findings.md`). Manifest chép nguyên phần spec (bỏ comment); `playbook.test.ts` so với file trong
// infra để không lệch. Nhãn đúng (service, loại lỗi) lấy từ API (`ChaosScenario.target` / `fault_type`), không chép ở đây.
import type { ScenarioId } from "@/lib/types";

export interface ScenarioPlaybook {
  /** Loại object tạo ra: kind Chaos Mesh, hoặc "Deployment" cho kịch bản deploy lỗi. */
  resource: string;
  /** Lỗi kéo dài bao lâu (spec của Chaos Mesh); sự cố luôn tự xoá sau 10 phút. */
  duration: string;
  /** Cơ chế: Chaos Mesh làm gì với pod nào. */
  mechanism: string;
  /** Triệu chứng người dùng / telemetry thấy được. */
  symptoms: string[];
  /** Tên alert (Prometheus rule) dự kiến bắn; thực tế tuỳ tải lúc tiêm. */
  alerts: string[];
  /** Đề xuất khắc phục dự kiến của agent (qua HITL) hoặc lý do không đề xuất. */
  remediation: string;
  /** Lưu ý khi test / demo (bẫy đã gặp, case khó). */
  notes: string[];
  /** Tên make target trên server (`make chaos-<make>`); kịch bản deploy không có. */
  make?: string;
  /** Selector pod bị tiêm, cho lệnh theo dõi. */
  app: string;
  /** Phần spec của manifest (không comment). Kịch bản deploy: null. */
  manifest: string | null;
}

export const MANIFEST_DIR = "infra/manifests/chaos-examples";

export const PLAYBOOK: Record<ScenarioId, ScenarioPlaybook> = {
  "payment-memory-leak": {
    resource: "Schedule → StressChaos",
    duration: "Tới khi xoá (Schedule không có hạn; dashboard xoá sau 10 phút)",
    mechanism:
      "Cứ 20 giây Schedule tạo thêm một StressChaos cấp 10MB trong container paymentservice, mỗi cái sống 5 phút. Bộ nhớ tăng khoảng 30MB/phút tới limit 192Mi → OOMKilled → khởi động lại → lại tăng: răng cưa giống rò rỉ thật.",
    symptoms: [
      "Bộ nhớ paymentservice tăng đều, chạm limit sau khoảng 2–3 phút",
      "Pod paymentservice bị OOMKilled và khởi động lại nhiều lần",
      "Đặt hàng lỗi trong lúc paymentservice khởi động lại (checkout, frontend 5xx)",
    ],
    alerts: ["ContainerMemoryNearLimit", "ContainerOOMKilled", "PodRestarting", "ServiceErrorRateHigh"],
    remediation:
      "rollout_restart paymentservice (lần chạy M1: Team Lead duyệt, chạy thành công). Restart chỉ giảm tạm, sự cố còn chạy thì bộ nhớ lại tăng.",
    notes: [
      "Sau khi xoá sự cố, bộ nhớ paymentservice có thể vẫn cao: restart paymentservice trước khi tiêm kịch bản khác, không thì incident sau dễ bị đổ cho payment.",
      "Có thể sinh 2 incident (lần OOM đầu và các lần sau) nếu cách nhau lâu.",
    ],
    make: "memleak",
    app: "paymentservice",
    manifest: `apiVersion: chaos-mesh.org/v1alpha1
kind: Schedule
metadata:
  name: payment-memory-leak
  namespace: boutique
spec:
  schedule: "@every 20s"
  concurrencyPolicy: Allow
  historyLimit: 30
  type: StressChaos
  stressChaos:
    mode: all
    selector:
      namespaces: [boutique]
      labelSelectors: { app: paymentservice }
    stressors:
      memory:
        workers: 1
        size: "10MB"
    duration: "5m"`,
  },
  "productcatalog-delay": {
    resource: "NetworkChaos (delay)",
    duration: "5 phút",
    mechanism:
      "Thêm 400ms (±50ms) độ trễ cho gói tin từ productcatalogservice tới frontend, recommendationservice và checkoutservice. Chỉ trễ chiều tới các service gọi nó, không đụng probe của kubelet (không thì pod bị kill, thành pod failure).",
    symptoms: [
      "p99 của productcatalogservice (nhìn từ phía gọi) vượt 250ms",
      "Trang sản phẩm, giỏ hàng và checkout chậm theo",
      "Pod vẫn Ready, không restart, CPU / bộ nhớ bình thường",
    ],
    alerts: ["ServiceLatencyP99High"],
    remediation:
      "Thường không có đề xuất: restart / scale không sửa được trễ mạng, agent giao SRE (lần chạy M2).",
    notes: [
      "Alert latency dùng góc nhìn của service gọi nên tới chậm hơn khoảng 30–45 giây.",
      "Kiểm tra agent không đổ lỗi cho frontend / checkout (service phía trên chỉ chậm theo).",
    ],
    make: "delay",
    app: "productcatalogservice",
    manifest: `apiVersion: chaos-mesh.org/v1alpha1
kind: NetworkChaos
metadata:
  name: productcatalog-delay
  namespace: boutique
spec:
  action: delay
  mode: all
  selector:
    namespaces: [boutique]
    labelSelectors: { app: productcatalogservice }
  delay:
    latency: "400ms"
    jitter: "50ms"
    correlation: "25"
  direction: to
  target:
    mode: all
    selector:
      namespaces: [boutique]
      expressionSelectors:
        - { key: app, operator: In, values: [frontend, recommendationservice, checkoutservice] }
  duration: "5m"`,
  },
  "cart-pod-kill": {
    resource: "PodChaos (pod-kill)",
    duration: "Tức thì (kill 1 lần)",
    mechanism: "Kill một pod cartservice một lần. Deployment tạo pod mới ngay; lỗi chỉ kéo dài trong lúc pod mới khởi động.",
    symptoms: [
      "Pod cartservice mới, tuổi vài giây; pod cũ biến mất",
      "Giỏ hàng / checkout lỗi ngắn trong lúc pod mới chưa Ready",
      "Pod mới khởi động có thể bị CPU throttle một lúc",
    ],
    alerts: ["PodNotReady", "ServiceErrorRateHigh"],
    remediation:
      "Thường tự hồi phục; incident có thể tự đóng trước khi kịp duyệt (lần chạy M3: đề xuất scale cartservice=2 bị 409 INVALID_STATE vì incident đã đóng).",
    notes: [
      "Lỗi ngắn: dùng để kiểm tra phát hiện kịp, không hợp để demo luồng duyệt.",
      "Bẫy đã gặp: agent đúng service nhưng kết luận cpu (CPU throttle lúc pod mới khởi động).",
    ],
    make: "podkill",
    app: "cartservice",
    manifest: `apiVersion: chaos-mesh.org/v1alpha1
kind: PodChaos
metadata:
  name: cart-pod-kill
  namespace: boutique
spec:
  action: pod-kill
  mode: one
  selector:
    namespaces: [boutique]
    labelSelectors: { app: cartservice }`,
  },
  "currency-cpu-stress": {
    resource: "StressChaos (cpu)",
    duration: "5 phút",
    mechanism:
      "2 worker ép CPU 100% trong container currencyservice (Node.js, limit 200m). currencyservice nằm trên đường nóng (mọi trang đổi giá) nên bị throttle → Convert chậm → mọi trang chậm.",
    symptoms: [
      "CPU currencyservice bị throttle mạnh",
      "Mọi trang có giá tiền chậm; p99 frontend tăng",
      "Pod vẫn Ready, không restart",
    ],
    alerts: ["ContainerCPUThrottled", "ServiceLatencyP99High"],
    remediation: "scale currencyservice 1 → 2 (lần chạy M4: Team Lead duyệt, chạy thành công).",
    notes: ["Kiểm tra agent phân biệt cpu với delay: cùng triệu chứng chậm, khác ở metric CPU throttle."],
    make: "cpu",
    app: "currencyservice",
    manifest: `apiVersion: chaos-mesh.org/v1alpha1
kind: StressChaos
metadata:
  name: currency-cpu-stress
  namespace: boutique
spec:
  mode: all
  selector:
    namespaces: [boutique]
    labelSelectors: { app: currencyservice }
  stressors:
    cpu:
      workers: 2
      load: 100
  duration: "5m"`,
  },
  "redis-network-loss": {
    resource: "NetworkChaos (loss)",
    duration: "5 phút",
    mechanism:
      "Mất 40% gói tin từ redis-cart tới cartservice. Chỉ chiều tới cartservice, không đụng TCP probe của kubelet (không thì redis-cart bị restart).",
    symptoms: [
      "cartservice chậm / lỗi (nhìn từ frontend và checkout)",
      "redis-cart không có tracing nên không thấy trực tiếp trên trace",
      "Pod redis-cart vẫn Ready, không restart",
    ],
    alerts: ["ServiceLatencyP99High", "ServiceErrorRateHigh"],
    remediation:
      "Thường không có đề xuất: lỗi mạng, và redis-cart không bao giờ là đích của thao tác (luật an toàn). Agent để Không chắc và giao SRE (lần chạy M5).",
    notes: [
      "Case khó nhất: triệu chứng ở cartservice, nguyên nhân ở redis-cart (một hop phía dưới). Các lần chạy trước agent hay kết luận cartservice · delay.",
      "Dùng để demo hành vi Không chắc → giao SRE thay vì đoán bừa.",
    ],
    make: "loss",
    app: "redis-cart",
    manifest: `apiVersion: chaos-mesh.org/v1alpha1
kind: NetworkChaos
metadata:
  name: redis-network-loss
  namespace: boutique
spec:
  action: loss
  mode: all
  selector:
    namespaces: [boutique]
    labelSelectors: { app: redis-cart }
  loss:
    loss: "40"
    correlation: "25"
  direction: to
  target:
    mode: all
    selector:
      namespaces: [boutique]
      labelSelectors: { app: cartservice }
  duration: "5m"`,
  },
  "checkout-payment-partition": {
    resource: "NetworkChaos (partition)",
    duration: "4 phút",
    mechanism:
      "Cắt mạng từ checkoutservice tới paymentservice (như một NetworkPolicy / firewall sai). Cả hai pod vẫn khoẻ nhưng mọi lệnh PlaceOrder thất bại.",
    symptoms: [
      "Số đơn / phút về 0, checkout trên frontend trả 5xx",
      "Traffic tới paymentservice giảm mạnh",
      "Pod checkout và payment vẫn Ready, CPU / bộ nhớ bình thường",
    ],
    alerts: ["FrontendHTTP5xxRateHigh", "ServiceErrorRateHigh", "ServiceTrafficDrop"],
    remediation: "Thường không có đề xuất: restart / scale không sửa được mạng bị cắt.",
    notes: [
      "Nhãn là checkoutservice (phía bị cấu hình sai); các lần chạy trước agent hay kết luận paymentservice (phía không nhận được traffic). Khi chấm có bản nới chấp nhận payment.",
    ],
    make: "partition",
    app: "checkoutservice",
    manifest: `apiVersion: chaos-mesh.org/v1alpha1
kind: NetworkChaos
metadata:
  name: checkout-payment-partition
  namespace: boutique
spec:
  action: partition
  mode: all
  selector:
    namespaces: [boutique]
    labelSelectors: { app: checkoutservice }
  direction: to
  target:
    mode: all
    selector:
      namespaces: [boutique]
      labelSelectors: { app: paymentservice }
  duration: "4m"`,
  },
  "recommendation-pod-failure": {
    resource: "PodChaos (pod-failure)",
    duration: "3 phút",
    mechanism:
      "Thay image container recommendationservice bằng image pause: pod vẫn tồn tại nhưng không bao giờ Ready (như bản release treo) → service không có endpoint.",
    symptoms: [
      "Mọi pod recommendationservice không Ready",
      "Trang sản phẩm lỗi phần gợi ý / frontend lỗi khi gọi recommendation",
    ],
    alerts: ["PodNotReady", "ServiceErrorRateHigh"],
    remediation: "rollout_restart recommendationservice; sự cố cũng tự hết sau 3 phút.",
    notes: [
      "Phát hiện nhanh (PodNotReady sau 30 giây).",
      "Bẫy đã gặp: tiêm ngay sau payment-memory-leak thì agent đổ cho paymentservice (bộ nhớ payment còn cao). Dọn môi trường trước khi tiêm.",
    ],
    make: "podfail",
    app: "recommendationservice",
    manifest: `apiVersion: chaos-mesh.org/v1alpha1
kind: PodChaos
metadata:
  name: recommendation-pod-failure
  namespace: boutique
spec:
  action: pod-failure
  mode: all
  selector:
    namespaces: [boutique]
    labelSelectors: { app: recommendationservice }
  duration: "3m"`,
  },
  "productcatalog-bad-deploy": {
    resource: "Deployment (patch env)",
    duration: "10 phút (tự hoàn tác)",
    mechanism:
      "Không dùng Chaos Mesh: dashboard patch Deployment productcatalogservice, thêm biến môi trường EXTRA_LATENCY=400ms vào container server → rollout mới, mỗi lệnh gọi chậm thêm 400ms. Watcher ghi revision mới vào sổ thay đổi như một deploy bình thường.",
    symptoms: [
      "Revision mới của productcatalogservice trong sổ thay đổi, ngay trước lúc chậm",
      "p99 productcatalogservice và các trang gọi nó tăng",
      "Pod mới Ready bình thường, không restart",
    ],
    alerts: ["ServiceLatencyP99High"],
    remediation:
      "rollout_undo productcatalogservice về revision ngay trước (agent trích đúng thay đổi mới nhất). Hoàn tác ngoài dashboard thì sự cố coi như đã xoá.",
    notes: [
      "Kịch bản demo luồng thay đổi → sự cố → rollout undo qua HITL; báo cáo riêng, không thuộc 7 kịch bản Track C.",
      "Không có make target: tạo từ dashboard. Lệnh dưới đây chỉ để quan sát.",
    ],
    app: "productcatalogservice",
    manifest: null,
  },
};

/** Lệnh theo dõi / xoá cho một kịch bản (chạy trên server, từ ~/doan/infra hoặc với KUBECONFIG của cụm). */
export function playbookCommands(id: ScenarioId, p: ScenarioPlaybook): { label: string; command: string }[] {
  const ns = "kubectl -n boutique";
  const cmds: { label: string; command: string }[] = [];
  if (p.make) cmds.push({ label: "Tạo ngoài dashboard (trên server, thư mục ~/doan/infra)", command: `make chaos-${p.make}` });
  if (p.manifest) {
    const plural = p.resource.startsWith("Schedule") ? "schedules.chaos-mesh.org,stresschaos" : p.resource.split(" ")[0].toLowerCase();
    cmds.push({
      label: "Xem object Chaos Mesh (dashboard tạo: lọc theo label kịch bản)",
      command: `${ns} get ${plural} -l aiops.itops03/scenario=${id}`,
    });
    cmds.push({ label: "Xem object tạo bằng make", command: `${ns} describe -f manifests/chaos-examples/${id}.yaml` });
  } else {
    cmds.push({ label: "Xem revision và biến môi trường", command: `${ns} rollout history deployment/${p.app}` });
    cmds.push({ label: "Biến môi trường của container server", command: `${ns} set env deployment/${p.app} -c server --list` });
  }
  cmds.push({ label: "Theo dõi pod bị tiêm", command: `${ns} get pods -l app=${p.app} -w` });
  if (p.manifest) cmds.push({ label: "Xoá mọi sự cố Chaos Mesh trong boutique", command: "make chaos-clear" });
  return cmds;
}

// ---------------- Trên shop demo: giám khảo tự xem ảnh hưởng tới người dùng ----------------
// Đo thật trên cụm testing 13/12/2026 (curl tới NodePort 30080: các trang, Add to cart, Place Order; cartservice,
// currencyservice, paymentservice đang 2 replica như production). Bình thường mọi trang dưới 0,1 giây.

/** Một trang của shop để mở (đường dẫn nối vào URL shop ở trang Cài đặt). */
export interface ShopStep {
  /** Việc cần làm, vd. "Thêm một món vào giỏ rồi bấm Place Order". */
  label: string;
  /** Đường dẫn trong shop: "/", "/product/<id>", "/cart". */
  path: string;
}

export interface ShopDemo {
  /** Bấm gì trên shop, theo thứ tự. */
  steps: ShopStep[];
  /** Sẽ thấy gì khi sự cố đang chạy. */
  expect: string[];
  /** Khi nào shop bình thường lại. */
  recovery: string;
}

/** Sản phẩm có sẵn trong catalog Online Boutique v0.10.7 (Sunglasses), để mở trang chi tiết sản phẩm. */
export const SHOP_PRODUCT_PATH = "/product/OLJCESPC7Z";

const HOME: ShopStep = { label: "Trang chủ (danh sách sản phẩm)", path: "/" };
const PRODUCT: ShopStep = { label: "Trang chi tiết sản phẩm (cuối trang có phần gợi ý)", path: SHOP_PRODUCT_PATH };
const CART: ShopStep = { label: "Giỏ hàng: Add to cart ở trang sản phẩm trước, rồi mở giỏ", path: "/cart" };
const ORDER: ShopStep = { label: "Đặt hàng: trong giỏ bấm Place Order (form điền sẵn)", path: "/cart" };

export const SHOP_DEMO: Record<ScenarioId, ShopDemo> = {
  "payment-memory-leak": {
    steps: [ORDER],
    expect: [
      "Phần lớn thời gian shop bình thường, đặt hàng vẫn được: payment chỉ được gọi khi đặt hàng, và 2 replica nên còn pod phục vụ",
      "Khoảng 4 phút sau khi tạo, các pod payment bị OOMKilled: đặt hàng đúng lúc đó treo khoảng 20 giây rồi ra trang lỗi 500 (đo thử: 1 lần lỗi trong 7 phút)",
      "Khó bắt bằng mắt: xem bộ nhớ răng cưa và số lần restart trên Grafana / bằng chứng của incident",
    ],
    recovery: "Xoá sự cố (hoặc tự xoá sau 10 phút) rồi restart paymentservice: bộ nhớ đã tăng không tự giảm.",
  },
  "productcatalog-delay": {
    steps: [PRODUCT, CART, HOME],
    expect: [
      "Trang sản phẩm, giỏ hàng và Place Order mất khoảng 3,5 giây (bình thường dưới 0,1 giây): mỗi trang gọi catalog nhiều lần, mỗi lần chậm thêm 0,4 giây",
      "Trang chủ chậm nhẹ hơn (khoảng 0,5 giây)",
      "Không có trang lỗi: chỉ chậm",
    ],
    recovery: "Hết chậm ngay khi sự cố hết hạn (5 phút) hoặc bị xoá.",
  },
  "cart-pod-kill": {
    steps: [CART, HOME],
    expect: [
      "Gần như không thấy gì: cartservice chạy 2 replica, chỉ một pod bị kill nên pod còn lại vẫn phục vụ (đo thử: một lần chậm khoảng 0,8 giây, không lỗi)",
      "Giỏ cũ vẫn còn (lưu ở redis-cart, không ở pod)",
      "Ảnh hưởng chỉ thấy trên telemetry: pod mới, restart, CPU throttle lúc khởi động",
    ],
    recovery: "Tự hồi phục khi pod mới Ready (dưới 30 giây).",
  },
  "currency-cpu-stress": {
    steps: [HOME, PRODUCT],
    expect: [
      "Trang chủ chậm khoảng 20 lần (0,3–0,4 giây thay vì 15 mili giây: mỗi giá đều qua currencyservice bị throttle CPU) nhưng bằng mắt khó nhận ra, vì currencyservice có 2 replica",
      "Các trang khác chậm nhẹ, không lỗi",
      "Thấy rõ hơn trên Grafana (CPU throttle, p99 frontend) hơn là trên shop",
    ],
    recovery: "Hết chậm khi sự cố hết hạn hoặc bị xoá; scale currencyservice lên 2 (qua HITL) cũng đỡ ngay.",
  },
  "redis-network-loss": {
    steps: [HOME, CART],
    expect: [
      "Chậm thất thường: có lần tải trang chủ tới vài giây, lần khác bình thường (mất gói → TCP gửi lại); không có trang lỗi",
      "Trang nào đọc giỏ đều bị (trang chủ cũng đọc số món trong giỏ); tải lại vài lần để thấy",
      "Thấy triệu chứng ở giỏ hàng nhưng nguyên nhân nằm ở redis-cart, một tầng phía dưới",
    ],
    recovery: "Bình thường lại khi sự cố hết hạn (5 phút) hoặc bị xoá.",
  },
  "checkout-payment-partition": {
    steps: [HOME, ORDER],
    expect: [
      "Xem sản phẩm, thêm giỏ bình thường",
      "Bấm Place Order: trang quay mãi không xong (checkout không gọi được payment, frontend không đặt timeout); không đơn nào thành công",
    ],
    recovery: "Khoảng 1–2 phút sau khi sự cố hết hạn (4 phút) hoặc bị xoá: checkout cần nối lại tới payment.",
  },
  "recommendation-pod-failure": {
    steps: [PRODUCT, CART],
    expect: [
      "Phần \"You May Also Like\" ở trang sản phẩm và giỏ hàng biến mất: recommendationservice không còn pod Ready",
      "Trang vẫn tải nhanh, không báo lỗi: frontend bỏ qua lỗi gợi ý, chỉ ghi log (lỗi kiểu này dễ lọt nếu chỉ nhìn status code)",
    ],
    recovery: "Tự hết sau 3 phút, hoặc sớm hơn khi rollout_restart recommendationservice (qua HITL).",
  },
  "productcatalog-bad-deploy": {
    steps: [HOME, PRODUCT],
    expect: [
      "Giống productcatalog-delay: mọi trang có sản phẩm chậm thêm khoảng 0,4 giây mỗi lần gọi catalog, không lỗi",
      "Chậm bắt đầu đúng lúc rollout revision mới của productcatalogservice",
    ],
    recovery: "Hết chậm khi rollout_undo về revision trước (qua HITL) hoặc khi dashboard tự gỡ sau 10 phút.",
  },
};
