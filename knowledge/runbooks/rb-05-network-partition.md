---
id: rb-05-network-partition
title: Network partition (mất kết nối giữa hai service)
fault_type: loss
signals: [errors, traffic]
allowed_actions: []
sources:
  - https://chaos-mesh.org/docs/simulate-network-chaos-on-kubernetes/
  - https://kubernetes.io/docs/concepts/services-networking/network-policies/
  - https://grpc.io/docs/guides/status-codes/
written: 2026-11-20
author: Nguyễn Thị Duyên
---

# Network partition (mất kết nối giữa hai service)

Hai service không nói chuyện được với nhau: mọi request trên **một cạnh** (caller → callee) đều lỗi, trong khi cả hai service vẫn chạy bình thường và phục vụ được các service khác.

## Triệu chứng

- Alert `ServiceErrorRateHigh` trên caller; tính năng phụ thuộc cạnh đó hỏng hoàn toàn (vd. một bước trong luồng đặt hàng).
- Callee có thể bị `ServiceTrafficDrop` vì không còn nhận request từ caller đó.
- Không có restart, không PodNotReady, CPU / memory bình thường ở cả hai bên.

## Cần xem

- **Metrics theo cạnh:** error ratio của cạnh caller → callee gần 100%; các cạnh khác **tới cùng callee** vẫn bình thường.
- **Logs phía caller:** connection timeout / refused, `UNAVAILABLE`, `DEADLINE_EXCEEDED` khi gọi đúng callee đó.
- **Traces:** span client của caller lỗi; **không có** span server tương ứng ở callee (request không tới nơi).
- **Pods / cluster:** network policy hoặc object chaos mới xuất hiện trong namespace.

## Phân biệt với lỗi giống

| Lỗi giống | Khác ở đâu |
|---|---|
| Callee chết ([rb-06](rb-06-pod-failure.md)) | Callee chết thì **mọi** caller đều lỗi, callee có PodNotReady / restart |
| Packet loss ([rb-04](rb-04-packet-loss.md)) | Loss chỉ lỗi một phần request; partition lỗi gần 100% |
| Lỗi logic ở callee | Callee nhận request (có span server) nhưng trả lỗi; partition thì không có span server |

**Khi kết luận:** ghi rõ **cạnh** bị cắt và cả hai đầu. Bằng chứng chính là caller lỗi 100% trên cạnh này trong khi callee vẫn khoẻ với caller khác.

## Khắc phục (trong allowlist)

- **Không có hành động nào trong allowlist sửa được partition.** Restart hoặc scale caller / callee không khôi phục đường mạng.
- Agent chỉ chẩn đoán, không đề xuất thao tác.

## Khi nào đưa cho người

- Luôn đưa cho người: kiểm tra network policy, CNI, chaos đang chạy trên cạnh đó.
- Ghi kèm bằng chứng: cạnh, tỉ lệ lỗi, thời điểm bắt đầu, dòng log lỗi kết nối của caller.
