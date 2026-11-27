---
id: rb-07-datastore
title: Datastore lỗi hoặc chậm (datastore không có tracing)
fault_type: [delay, loss]
signals: [errors, latency]
allowed_actions: []
sources:
  - https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/
  - https://github.com/GoogleCloudPlatform/microservices-demo
  - https://sre.google/sre-book/monitoring-distributed-systems/
written: 2026-11-20
author: Nguyễn Thị Duyên
---

# Datastore lỗi hoặc chậm (datastore không có tracing)

Datastore (vd. Redis làm cache / lưu giỏ hàng) chậm, mất gói hoặc không truy cập được. Datastore thường **không gửi trace**, nên mọi dấu hiệu chỉ hiện ở **service gọi datastore**. Dễ kết luận nhầm root cause là caller.

## Triệu chứng

- Alert `ServiceErrorRateHigh` / `ServiceLatencyP99High` trên service gọi datastore và các caller phía trên.
- Datastore không có alert latency / error riêng (không có span, không có cạnh trong service graph).
- Caller không có dấu hiệu tự thân: CPU, memory, restart bình thường.

## Cần xem

- **Logs của caller:** lỗi khi gọi datastore (timeout, connection reset / refused, lỗi client Redis). Đây là bằng chứng chính.
- **Pods của datastore:** restart, Ready, CPU / memory của pod datastore (vẫn có metrics container dù không có trace).
- **Traces của caller:** span server của caller chậm / lỗi trong khi các callee **có trace** của nó bình thường.
- **Metrics:** latency và error của caller tăng mà không có callee nào (có trace) giải thích được.

## Phân biệt với lỗi giống

| Lỗi giống | Khác ở đâu |
|---|---|
| Caller tự lỗi | Caller có dấu hiệu tự thân (throttle, OOM, restart) hoặc log lỗi không liên quan tới datastore |
| Callee có trace bị lỗi | Callee đó có span lỗi / chậm của riêng nó |
| Packet loss / partition giữa service có trace ([rb-04](rb-04-packet-loss.md), [rb-05](rb-05-network-partition.md)) | Thấy được trên cạnh trong service graph; với datastore thì không có cạnh |

**Khi kết luận:** nếu log của caller chỉ ra lỗi khi gọi datastore và caller không có dấu hiệu tự thân, root cause là **datastore**, không phải caller. Thiếu trace của datastore không phải lý do loại trừ nó.

## Khắc phục (trong allowlist)

- **Không tự đề xuất restart datastore.** Datastore chạy một instance, lưu dữ liệu trong bộ nhớ hoặc volume tạm: restart có thể **mất dữ liệu** (vd. giỏ hàng của người dùng).
- Không scale datastore: nhiều replica của một Redis độc lập không chia sẻ dữ liệu.
- Restart hoặc scale caller không sửa lỗi ở datastore.

## Khi nào đưa cho người

- Luôn đưa cho người, kèm bằng chứng: dòng log lỗi của caller, trạng thái pod datastore, thời điểm bắt đầu.
- Người xử lý quyết định có chấp nhận mất dữ liệu để restart datastore hay không.
