---
id: rb-04-packet-loss
title: Packet loss (mất gói một phần)
fault_type: loss
signals: [errors, latency]
allowed_actions: [rollout_restart]
sources:
  - https://chaos-mesh.org/docs/simulate-network-chaos-on-kubernetes/
  - https://grpc.io/docs/guides/status-codes/
  - https://sre.google/sre-book/monitoring-distributed-systems/
written: 2026-11-20
author: Nguyễn Thị Duyên
---

# Packet loss (mất gói một phần)

Một phần gói tin giữa hai service bị mất. TCP gửi lại nên phần lớn request vẫn thành công nhưng chậm hơn; một phần vượt timeout và lỗi. Lỗi **rải rác**, không phải 100%.

## Triệu chứng

- Alert `ServiceErrorRateHigh` trên cạnh bị ảnh hưởng, kèm `ServiceLatencyP99High`.
- Lỗi xuất hiện không đều theo thời gian, cùng một request lúc được lúc không.
- Pod của hai bên vẫn Ready, không restart.

## Cần xem

- **Metrics theo cạnh:** `aiops:service_error_ratio:1m` và latency p99 của **từng cạnh** caller → callee. Mất gói thường chỉ ảnh hưởng một vài cạnh, không phải mọi cạnh của service.
- **Logs phía caller:** timeout, `DEADLINE_EXCEEDED`, `UNAVAILABLE`, connection reset, retry.
- **Traces:** span lỗi tập trung trên cùng một cạnh; span thành công trên cạnh đó có latency cao hơn mức nền.
- **Pods:** loại trừ restart, OOM, throttling ở cả hai bên.

## Phân biệt với lỗi giống

| Lỗi giống | Khác ở đâu |
|---|---|
| Network partition ([rb-05](rb-05-network-partition.md)) | Partition: 100% request trên cạnh đó lỗi; loss: chỉ một phần |
| Pod failure ([rb-06](rb-06-pod-failure.md)) | Có PodNotReady / restart, lỗi trên **mọi** cạnh tới service |
| Network delay ([rb-03](rb-03-latency.md)) | Chậm đều, gần như không có lỗi |
| Datastore lỗi ([rb-07](rb-07-datastore.md)) | Datastore không có trace; lỗi chỉ thấy trong log / metrics của caller |

## Khắc phục (trong allowlist)

- Mất gói do mạng thường **không có hành động nào trong allowlist sửa được**.
- **`rollout_restart`** chỉ hợp lý khi bằng chứng cho thấy lỗi nằm ở **một pod** (các pod khác cùng service bình thường), vd. pod giữ kết nối lỗi.
- Không scale: thêm replica không giảm mất gói.

## Khi nào đưa cho người

- Mặc định đưa cho người: kiểm tra network policy, CNI, node, chaos đang chạy.
- Ghi rõ cạnh bị ảnh hưởng (caller → callee) và tỉ lệ lỗi làm bằng chứng.
