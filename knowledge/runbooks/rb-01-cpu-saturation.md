---
id: rb-01-cpu-saturation
title: CPU saturation và CPU throttling
fault_type: cpu
signals: [saturation, latency]
allowed_actions: [scale, rollout_restart]
sources:
  - https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
  - https://kubernetes.io/docs/tasks/configure-pod-container/assign-cpu-resource/
  - https://sre.google/sre-book/monitoring-distributed-systems/
written: 2026-11-20
author: Nguyễn Thị Duyên
---

# CPU saturation và CPU throttling

Container dùng hết CPU limit nên bị kernel throttle (CFS quota). Request vẫn được xử lý nhưng chậm hơn; lỗi thường chỉ xuất hiện khi caller hết timeout.

## Triệu chứng

- Alert `ContainerCPUThrottled` (tỉ lệ period bị throttle > 25% trong 2 phút) trên service nghi lỗi.
- Alert `ServiceLatencyP99High` trên chính service đó, sau đó lan lên các caller.
- Error rate thường thấp; nếu có thì là timeout / `DEADLINE_EXCEEDED` ở phía caller.

## Cần xem

- **Metrics:** `container_cpu_cfs_throttled_periods_total / container_cpu_cfs_periods_total` theo pod; `container_cpu_usage_seconds_total` so với `kube_pod_container_resource_limits{resource="cpu"}`; `aiops:service_latency_p99_seconds:2m`.
- **Traces:** thời gian xử lý phía server(span của chính service) tăng, không chỉ thời gian đo phía client.
- **Logs:** thường không có lỗi rõ ràng; có thể thấy request chậm, health check chậm.
- **Pods:** số replica, CPU usage có đều giữa các replica hay chỉ 1 pod.

## Phân biệt với lỗi giống

| Lỗi giống | Khác ở đâu |
|---|---|
| Network delay ([rb-03](rb-03-latency.md)) | Delay mạng: latency đo phía client tăng nhưng span phía server bình thường, không có throttling |
| Memory / OOM ([rb-02](rb-02-memory-oom.md)) | Memory gần limit, có restart `OOMKilled`; CPU không bị throttle |
| Caller chậm vì callee chậm | Caller không bị throttle; latency của caller tăng theo callee. Root cause là service **tự** có throttling |

## Khắc phục (trong allowlist)

- **`scale` lên 2–3 replica** khi CPU cao do tải (CPU tăng cùng request rate, các replica đều bận). Tải được chia nên mỗi pod bớt throttle.
- **`rollout_restart`** khi chỉ 1 pod dùng CPU bất thường trong khi request rate bình thường (vd. vòng lặp kẹt trong process). Pod mới thay pod cũ.
- Sau khi thực thi: throttling ratio và p99 phải về gần mức nền trong vài phút.

## Khi nào đưa cho người

- Đã scale lên 3 replica mà vẫn throttle: CPU limit quá thấp hoặc code tốn CPU, cần đổi config / code (ngoài allowlist).
- CPU cao ở mọi replica dù request rate không tăng: nghi lỗi code hoặc tiến trình lạ trong container.
- Node hết CPU (nhiều service cùng throttle): vấn đề hạ tầng, không phải một service.
