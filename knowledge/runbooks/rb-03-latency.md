---
id: rb-03-latency
title: Latency tăng (network delay và độ trễ lan truyền)
fault_type: delay
signals: [latency]
allowed_actions: [rollout_restart, scale]
sources:
  - https://sre.google/sre-book/monitoring-distributed-systems/
  - https://chaos-mesh.org/docs/simulate-network-chaos-on-kubernetes/
  - https://opentelemetry.io/docs/concepts/signals/traces/
written: 2026-11-20
author: Nguyễn Thị Duyên
---

# Latency tăng (network delay và độ trễ lan truyền)

Một service hoặc đường mạng tới nó chậm đi. Vì caller phải chờ callee, latency **lan ngược lên** mọi caller trong chuỗi gọi, nên service có alert latency sớm nhất hoặc lớn nhất chưa chắc là root cause.

## Triệu chứng

- Alert `ServiceLatencyP99High` trên nhiều service cùng lúc, thường cả frontend / checkout.
- Error rate thấp hoặc không đổi; lỗi chỉ xuất hiện khi vượt timeout.
- Không có restart, không có throttling, memory bình thường.

## Cần xem

- **Traces:** đi theo chuỗi gọi từ frontend xuống, tìm service **sâu nhất** mà latency tăng trong khi các callee của nó bình thường.
- **Metrics theo cạnh:** `aiops:service_latency_p99_seconds:2m` (đo phía client của từng cạnh). So latency phía client với thời gian xử lý phía server của cùng service:
  - Client tăng, server bình thường: chậm ở **mạng** giữa hai bên.
  - Client và server cùng tăng: service **tự** chậm (xem CPU, memory, datastore).
- **Pods / logs:** loại trừ CPU throttling, OOM, restart trên service nghi lỗi.

## Phân biệt với lỗi giống

| Lỗi giống | Khác ở đâu |
|---|---|
| Caller khuếch đại latency | Caller có latency lớn hơn callee vì cộng dồn nhiều lần gọi; caller không có dấu hiệu tự thân. Root cause là callee |
| CPU saturation ([rb-01](rb-01-cpu-saturation.md)) | Có throttling, span phía server tăng |
| Packet loss ([rb-04](rb-04-packet-loss.md)) | Latency tăng kèm lỗi / retry rải rác, không chỉ chậm đều |
| Datastore chậm ([rb-07](rb-07-datastore.md)) | Datastore không có trace riêng; dấu hiệu chỉ thấy ở caller của datastore |

**Lưu ý:** thiếu cạnh trong traces không phải bằng chứng để loại trừ một service (có service không gửi trace). Ưu tiên service có dấu hiệu tự thân hơn caller của nó.

## Khắc phục (trong allowlist)

- **`rollout_restart`** khi chỉ 1 pod của service chậm (pod lỗi, kết nối kẹt), các pod khác bình thường.
- **`scale` lên 2–3 replica** khi service chậm vì quá tải (latency tăng cùng request rate).
- Độ trễ do **mạng** (client tăng, server bình thường) thì restart / scale thường không giúp: đưa cho người.

## Khi nào đưa cho người

- Bằng chứng chỉ ra độ trễ mạng: cần kiểm tra network policy, CNI, hoặc chaos đang chạy.
- Không tìm được service có dấu hiệu tự thân: kết luận Uncertain, không đề xuất hành động.
- Latency vẫn cao sau một lần restart / scale.
