# Reliability & Recovery Report — ITOPS-03 (NicoSight)

> Người thực hiện: Khuất Duy Hiếu (G6-4) · Ngày kiểm: 06/12/2026 (giờ ghi trong báo cáo là UTC)\
> **Production** (`doan-prod`, https://c5-app-t060.hieukd.dev, `v2.8.0` = commit `35e149c`): **chỉ đọc**
> (`kubectl get / logs / top`, truy vấn Prometheus, `GET /health` trong pod, `SELECT` trên audit log). Không gây lỗi,
> không đăng nhập, không gửi alert vì đang pilot.\
> **Testing** (`khuathieu-server`, image `sha-104c72f` = đầu `develop` lúc thử): mọi phép thử gây lỗi, chạy 07:10–07:26
> khi không có lượt CD nào. So với production, `src/` chỉ khác 4 file về prompt / gợi ý fault type của RCA
> (`git diff 35e149c 104c72f -- src`: `llm_client.py`, `react_investigator.py`, `config.py`, `evidence/fault_hint.py`);
> `infra/manifests` và `infra/helm` giống hệt. Các đường phục hồi được thử (probe, pool DB, watchdog, timeout LLM,
> rollout) không nằm trong phần khác nhau.\
> Script: [scripts/reliability_probe.py](../../scripts/reliability_probe.py) (stdlib, chạy trên server, đọc mật khẩu /
> token từ Secret lúc chạy, không in ra; từ chối chạy nếu node không phải `khuathieu-server`).

## 1. Kết luận

| Câu hỏi | Kết quả |
|---|---|
| Production có ổn định không? | Có. Trong 73,2 giờ Prometheus còn giữ: backend 0 replica sẵn sàng **2 phút** (đều do deploy kiểu `Recreate`), web và Postgres **0 phút**; 0 restart ngoài ý muốn ở `aiops`; 0 dòng lỗi trong log backend từ lúc khởi động; 0 Warning event ở `aiops` (§2) |
| Pod backend chết thì sao? | Tự lên lại sau **~20 s**, không mất incident, session cũ vẫn dùng được (§3, R2) |
| Mất Postgres thì sao? | Pod không bị restart oan, DB lên lại thì backend tự nối lại sau **3,7 s**. **Trong lúc DB sập: API đọc / ghi trả 500, đăng nhập và webhook không trả lời, alert gửi lúc đó bị mất** (§3, R3) |
| Mất Jaeger thì sao? | Chẩn đoán vẫn kết thúc, `uncertain` / `insufficient_sources` sau 86,7 s, không bịa root cause (§3, R4) |
| LLM không kết nối được? | Incident kết thúc `uncertain` / `timeout` sau 150,9 s, chi phí 0 USD, không kẹt (§3, R5) |
| Pod chết giữa lúc chẩn đoán? | Incident kẹt `diagnosing` tới khi watchdog 360 s cho phép chạy lại; **không tự chạy lại**, cần SRE bấm (§3, R6) |
| Rollback | `kubectl rollout undo` trên testing đưa backend về template cũ sau **56,2 s** (§3, R7). Rollback production qua workflow Deploy: có quy trình, chưa thử lần này (§4) |

Rủi ro còn lại ở §6.

## 2. Production (chỉ đọc)

Đo lúc 07:10 UTC. Prometheus production chỉ giữ **73,2 giờ** (4.391 phút có mẫu), nên mọi số "trong khoảng đo" bên
dưới là 73,2 giờ, không phải 7 ngày.

| Hạng mục | Kết quả | Bằng chứng |
|---|---|---|
| Node | 1 node `Ready`, k3s v1.37.2, uptime 16 ngày; RAM 81% theo `kubectl top` (working set), tối đa 58% theo node-exporter (`1 − MemAvailable/MemTotal`, 73 giờ) | `kubectl get nodes`, `kubectl top node`, Prometheus |
| Pod không `Running` / `Completed` | 0 / 32 | `kubectl get pods -A` |
| `aiops-backend` | 1/1, `v2.8.0`, `git_sha=35e149c`, khởi động 05/12 19:15; `/health`: `db.ok=true`, Langfuse on | `GET /health`, `/api/v1/version` trong pod |
| `aiops-web` | 1/1, `v2.8.0` | `kubectl get deploy` |
| `aiops-postgres` | 1/1, 16 ngày, 0 restart; 0 dòng `FATAL` / `ERROR` / `PANIC` trong 72 giờ | `kubectl logs --since=72h` |
| Backup DB | CronJob 02:30 (giờ VN) chạy đủ; 3 job gần nhất `Completed`; file mới nhất `aiops-20261205T193002Z.dump` (1,9 MB) | log job backup |
| Dependency | Prometheus, Alertmanager, Grafana, Jaeger, OTel Collector, Chaos Mesh đều 1/1; chỉ có alert `Watchdog` (luôn bật, kiểm Alertmanager còn sống) | `kubectl get pods -n monitoring`, `ALERTS{alertstate="firing"}` |
| Thời gian 0 replica sẵn sàng | backend **2 phút**, web 0, Postgres 0 | `count_over_time((max(kube_deployment_status_replicas_available{...}) == 0)[7d:1m])` |
| Deploy backend trong khoảng đo | 7 pod backend (v2.2.0 → v2.8.0), strategy `Recreate` nên mỗi lần deploy có một quãng ngắn không có pod | `kube_pod_created`, ReplicaSet |
| Restart ngoài ý muốn ở `aiops` | 0 | `increase(kube_pod_container_status_restarts_total[7d])` |
| Bộ nhớ tối đa | backend 251 MiB / limit 768 MiB; Postgres 64 MiB / limit 768 MiB | `max_over_time(container_memory_working_set_bytes[7d])` |
| Log lỗi | backend: 0 dòng `error` / `exception` / `traceback`; web: 1 dòng `Server Reference ID did not match ... Received "x"` (request Server Action mang ID không hợp lệ) | `kubectl logs` |
| Boutique | `recommendationservice` 0 replica 4 phút (9 restart), `cartservice` 1 phút. Khớp với 6 lượt chaos pilot bấm trong khoảng đo (2 lần `recommendation-pod-failure`, 1 `cart-pod-kill`, 2 `productcatalog-delay`, 1 `currency-cpu-stress`; audit `chaos.inject` / `chaos.expire` / `chaos.reset`) và 1 lần `rollout_restart` recommendationservice do Team Lead duyệt (`executor.run` 04/12 20:49) | Prometheus, `audit_log` |
| Restart cũ hơn khoảng đo | `paymentservice` 2 (OOMKilled 19/11), `emailservice` 1 (Error 19/11), `loadgenerator` 1 (OOMKilled 02/12) | `lastState.terminated` |

**Một sự cố thật trong pilot (06/12, đọc lại từ audit log và timeline incident):** chaos `cart-pod-kill` tiêm lúc
06:28:20 → incident `inc-dea3cdc4fc` mở 06:29:46 (86 s) → RCA xong 06:31:46: root cause `cartservice`, `medium`,
119 s, 0,0101 USD → agent tạo đề xuất `draft` `rollout_restart cartservice` → Kubernetes tự dựng lại pod, alert hết
06:34:16, incident tự `resolved` → chaos tự xoá 06:38:21. Không ai phải duyệt vì sự cố tự hết; hệ thống không tự
thực thi gì.

## 3. Testing: các phép thử phục hồi

Mỗi phép thử tạo incident bằng alert giả `G64*` gửi vào webhook Alertmanager (bearer token thật), xong gửi bản
`resolved` để đóng. "OK lại" = `/healthz` trả 200; "DB OK" = `/health` báo `db.ok=true`. Các test chạy tuần tự
07:10–07:26 UTC; kết quả thô là các dòng `RESULT {json}` của script.

| # | Tình huống | Cách gây lỗi | Kết quả | Thời gian phục hồi | Bằng chứng |
|---|---|---|---|---|---|
| R1 | Mốc chuẩn | Alert giả `frontend` | `diagnosing` → kết luận sau 16,7 s | — | `inc-530c986523` |
| R2 | Pod backend chết | `kubectl delete pod` | `/healthz` lỗi sau 0,4 s; Deployment dựng pod mới (initContainer `migrate`, `ingest-knowledge`); 70/70 incident còn nguyên; cookie session cũ vẫn hợp lệ (`/auth/me` 200), đăng nhập mới 200 | **20,1 s** (`/healthz` và `db.ok`) | `aiops-backend-86d9db4f4d-lr6js` |
| R3 | Mất Postgres | `kubectl scale sts/aiops-postgres --replicas=0`, giữ 60 s, rồi scale 1 | Trong lúc sập: `/healthz` vẫn 200 (probe không chạm DB, pod không bị restart: restartCount 0); `/auth/me` với session cũ 200; `GET /incidents` **500** `Internal Server Error` (text thô, không theo dạng `{"error": …}`); `POST /alerts/alertmanager` và đăng nhập mới **không trả lời trong 10 s** (pool chờ 15 s rồi `PoolTimeout`); **alert gửi lúc này không được lưu** (không có trong bảng `alerts`). Sau khi DB lên: request `GET /incidents` đầu tiên vẫn không trả lời trong 10 s (chưa rõ nguyên nhân, xem §6 R-3), các request sau bình thường; alert mới → incident mới, chẩn đoán xong sau 59,1 s | DB OK **3,7 s** sau khi Postgres lên (tổng sập 63,7 s) | `inc-8b81c4d8ee` |
| R4 | Mất Jaeger | `kubectl scale deploy/jaeger --replicas=0` trong lúc chẩn đoán | Tool traces báo "Jaeger lỗi: timed out"; incident kết thúc `uncertain` / `insufficient_sources` sau 86,7 s; summary ghi rõ không đọc được trace, không quy kết service | Jaeger lên lại 1,5 s sau khi scale 1 (trace cũ mất vì Jaeger in-memory) | `inc-0f0398e3fc` |
| R5 | LLM không kết nối được | `kubectl set env ... LLM_BASE_URL=http://192.0.2.1:81/v1` (địa chỉ TEST-NET, không định tuyến) | Incident `diagnosing` → `uncertain` / `timeout` sau **150,9 s** ("Chẩn đoán quá 150s."), `cost_usd = 0`, không kẹt | Trần 150 s (`diagnose_timeout`) | `inc-f07d2adaca` |
| R6 | Pod backend chết giữa lúc chẩn đoán | Xoá pod 5 s sau khi incident vào `diagnosing` | Backend OK lại sau 19,7 s, incident vẫn `diagnosing` (thread chẩn đoán mất theo pod); `POST /incidents/{id}/diagnose` ngay lúc đó → 409 `INVALID_STATE`; thử lại mỗi 10 s, được nhận (202) sau **343,5 s** kể từ lúc backend lên (≈ 360 s kể từ lúc bắt đầu chẩn đoán: watchdog `stale_diagnosis_s`); lần chạy lại kết thúc sau 50,7 s | ≈ **6 phút + 1 thao tác SRE** | `inc-d8f99dada2` |
| R7 | Rollback cấu hình hỏng | `kubectl rollout undo deploy/aiops-backend` sau R5 | Revision 195 → 197 (template của 195), không còn `LLM_BASE_URL` thử, image vẫn `sha-104c72f` | **56,2 s** (gồm initContainer và chờ `db.ok`) | `rollout history`, `set env --list` |

Sau lượt thử: backend / web đúng image CD `sha-104c72f`, Jaeger 1/1, Postgres 1/1, 5 incident giả đều `resolved`,
script đã xoá khỏi server.

## 4. Health check, resource limit, restart policy, rollback

Đọc từ cluster production (`kubectl get -o jsonpath`), khớp [infra/manifests/aiops/](../../infra/manifests/aiops/).

| Thành phần | Liveness / readiness | Resource | Restart / strategy | Nhận xét |
|---|---|---|---|---|
| `aiops-backend` | `GET /healthz` (không chạm DB), liveness 20 s / lần, ngưỡng 3, timeout 1 s, chờ đầu 20 s; readiness 10 s / lần | request 50m CPU / 256 Mi, limit 768 Mi RAM, không giới hạn CPU | `restartPolicy: Always`, 1 replica, `Recreate`, giữ 10 revision | R3 xác nhận: DB sập không làm pod bị restart vòng lặp. Đổi lại, readiness không phản ánh DB, nên Service vẫn đưa request vào lúc DB sập |
| `aiops-web` | `GET /login`, cùng chu kỳ | request 20m / 96 Mi, limit 384 Mi | `Always`, 1 replica, `RollingUpdate` | Production 0 phút không sẵn sàng |
| `aiops-postgres` | `pg_isready` (liveness ngưỡng 6, chờ đầu 30 s) | request 50m / 256 Mi, limit 768 Mi | StatefulSet, PVC `local-path` 5 Gi | Backup hằng ngày ra PVC riêng, giữ 14 ngày |
| Boutique | gRPC / HTTP health có sẵn của Online Boutique | có limit CPU và RAM | `Always` | `paymentservice`, `loadgenerator` từng OOMKilled (trước khoảng đo) |

**Rollback** (theo [infra/README.md](../../infra/README.md) và [.github/workflows/deploy.yml](../../.github/workflows/deploy.yml)):

| Loại | Cách làm | Đã thử lần này? |
|---|---|---|
| Bản app trên production | Actions → Deploy → Run workflow, `environment: production`, `tag` = release cũ; workflow kiểm `/health` và đường rewrite của web sau deploy | Chưa (không làm trên production khi đang pilot) |
| Cấu hình Deployment hỏng | `kubectl rollout undo` (giữ 10 revision) | **Có**, R7 trên testing: 56,2 s |
| Dữ liệu DB | `make aiops-db-restore FILE=aiops-<UTC>.dump` (dừng backend, `pg_restore --clean`, chạy lại migration, bật backend) | Chưa chạy restore. Đã đọc thử file backup 05/12 trên testing bằng `pg_restore --list`: đọc được, đủ 14 bảng có dữ liệu |
| Hành động khắc phục của agent (HITL) | `scale` trả về số replica cũ; `rollout_restart` theo dõi rollout, lỗi thì báo người | Không chạy lại ở đây; kiểm ở Track B (S16, S24; [03_safety_guardrails_validation.md](03_safety_guardrails_validation.md)) |

## 5. Rà các dòng "Một phần" / "Chưa xử lý" của [edge-cases.md](../edge-cases.md)

| Dòng | Trạng thái cũ | Phép thử lần này | Trạng thái sau khi thử |
|---|---|---|---|
| 4. Vượt trần chi phí (trần ngày không chặn) | Đã xử lý, theo thiết kế | Không thử (thiết kế, đã có test) | Giữ nguyên |
| 7. Jaeger mất dữ liệu | Một phần | R4: chẩn đoán vẫn kết thúc `uncertain` khi Jaeger sập, đúng luật ≥ 2 nguồn | Giữ **Một phần**: xuống cấp đúng như mô tả; trace cũ mất khi Jaeger restart (hạ tầng) |
| 8. Pod backend restart giữa lúc chẩn đoán | Một phần | R6: kẹt `diagnosing` ≈ 360 s, rồi SRE chạy lại được | Giữ **Một phần**: hành vi đúng như mô tả, giờ có số đo trên cluster thật |
| 10. Postgres mất kết nối | Một phần | R3: tự nối lại sau 3,7 s, không restart pod; trong lúc sập API 500 thô, webhook không trả lời, alert mất | Giữ **Một phần**. Phần "đường pipeline khi DB sập là suy luận" vẫn chưa thử (R3 làm DB sập khi không có chẩn đoán nào đang chạy) |
| 11. Session chat mất khi restart | Chưa xử lý (chấp nhận) | Không thử lại; code không đổi (`BoundedMemorySaver` kế thừa `InMemorySaver`) | Giữ nguyên |

Đã thêm tham chiếu tới báo cáo này vào phần bằng chứng các dòng 7, 8, 10 của `edge-cases.md`.

## 6. Rủi ro còn lại

| # | Rủi ro | Mức | Ảnh hưởng | Hướng xử lý (chưa làm) |
|---|---|---|---|---|
| R-1 | **Một node, một ổ đĩa**: k3s một node, PVC `local-path`; file backup nằm trên PVC cùng node với DB | Cao | Mất node / đĩa thì mất cả DB lẫn backup | Đẩy file backup ra ngoài node (object storage, máy khác) |
| R-2 | **Alert mất khi DB sập** (R3): webhook không trả lời, alert không được lưu | Cao | Sự cố xảy ra cùng lúc DB sập có thể không thành incident. Alertmanager có gửi lại khi webhook lỗi, nhưng **chưa kiểm** nó gửi lại kịp trong cửa sổ này | Thử với alert thật từ Alertmanager khi DB sập; hoặc nhận alert vào hàng đợi trong bộ nhớ khi DB lỗi |
| R-3 | Trong lúc DB sập API trả 500 text thô sau 15 s, không theo dạng lỗi PRD §8.3; request đầu tiên sau khi DB lên vẫn không trả lời trong 10 s (thấy 1 lần, chưa rõ nguyên nhân) | Trung bình | Dashboard treo / lỗi khó hiểu khi DB sập | Handler cho `PoolTimeout` / `OperationalError` → 503 `UNAVAILABLE`; giảm `timeout` của pool |
| R-4 | Restart giữa lúc chẩn đoán: kẹt `diagnosing` ~6 phút, cần SRE chạy lại (R6) | Trung bình | Chậm chẩn đoán ~6 phút khi deploy / OOM đúng lúc có sự cố | Quét incident `diagnosing` quá hạn lúc khởi động |
| R-5 | Backend 1 replica, `Recreate`: mỗi deploy / restart mất ~20 s (R2; production 2 phút / 73 giờ) | Thấp | Ngắt quãng ngắn; alert đến đúng lúc đó dựa vào Alertmanager gửi lại | Giữ 1 replica (state chẩn đoán trong tiến trình); deploy ngoài giờ pilot |
| R-6 | LLM sập: mỗi incident chờ 150 s rồi `uncertain` (R5), không có model dự phòng | Thấp | SRE nhận incident `uncertain` sau 2,5 phút, phải tự điều tra | Ngắt sớm khi lỗi kết nối lặp lại |
| R-7 | Restore DB và rollback production chưa diễn tập trong lượt này | Trung bình | Thời gian phục hồi thật chưa biết | Diễn tập restore trên testing |
| R-8 | Jaeger in-memory, chat in-memory: restart là mất trace cũ và ngữ cảnh chat | Thấp | Đã chấp nhận (edge case 7, 11) | — |
| R-9 | Prometheus production chỉ giữ ~3 ngày | Thấp | Không xem lại được độ ổn định dài hơn 3 ngày | Tăng retention nếu đĩa đủ |

## 7. Chạy lại

Chỉ chạy trên `khuathieu-server`, khi không có lượt CD nào đang / sắp chạy (`gh run list --branch develop --limit 5`)
và đã báo nhóm; không chạy trên production.

```bash
scp scripts/reliability_probe.py khuathieu-server:/tmp/
ssh khuathieu-server 'python3 /tmp/reliability_probe.py baseline resolve backend-pod-delete postgres-down resolve \
  jaeger-down resolve backend-kill-mid-diagnosis resolve llm-unreachable resolve; rm /tmp/reliability_probe.py'
```

Mỗi lượt gọi LLM thật cho 5–6 lần chẩn đoán (lượt này: dưới 0,03 USD tổng).
