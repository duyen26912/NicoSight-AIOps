---
id: rb-02-memory-oom
title: Memory leak và OOMKilled
fault_type: mem
signals: [saturation, availability, errors]
allowed_actions: [rollout_restart, scale]
sources:
  - https://kubernetes.io/docs/tasks/configure-pod-container/assign-memory-resource/
  - https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/
  - https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
written: 2026-11-20
author: Nguyễn Thị Duyên
---

# Memory leak và OOMKilled

Memory của container tăng tới memory limit, kernel kill container (`OOMKilled`), kubelet khởi động lại container. Trong lúc khởi động lại, request tới service đó lỗi.

## Triệu chứng

- Alert `ContainerMemoryNearLimit` (working set > 85% limit) xuất hiện **trước**, sau đó `ContainerOOMKilled` và `PodRestarting`.
- Có thể có `PodNotReady` ngắn trong lúc container khởi động lại.
- Caller báo lỗi (`UNAVAILABLE`, connection refused) đúng vào lúc restart; latency có thể tăng trước khi OOM (GC chạy nhiều).

## Cần xem

- **Metrics:** `container_memory_working_set_bytes / kube_pod_container_resource_limits{resource="memory"}` theo thời gian: tăng dần đều (leak) hay tăng vọt (spike do tải).
- **Pods:** `kube_pod_container_status_last_terminated_reason{reason="OOMKilled"}`; restart xảy ra **trong cửa sổ sự cố**, không tính restart tích luỹ từ trước.
- **Logs:** log của container trước khi bị kill có thể bị mất; log của container mới chỉ có dòng khởi động. Lỗi ở caller trùng thời điểm restart.
- **Traces:** lỗi trên các cạnh tới service này tập trung quanh thời điểm restart.

## Phân biệt với lỗi giống

| Lỗi giống | Khác ở đâu |
|---|---|
| Pod failure ([rb-06](rb-06-pod-failure.md)) | Pod bị kill từ bên ngoài: lý do không phải `OOMKilled`, memory không tăng dần trước đó, có thể ra pod mới (tên khác) |
| CPU saturation ([rb-01](rb-01-cpu-saturation.md)) | CPU throttle, không có restart |
| Spike do tải | Memory tăng cùng request rate và giảm khi tải giảm; leak thì tăng đều kể cả khi tải không đổi |

## Khắc phục (trong allowlist)

- **`rollout_restart`** với leak: pod mới bắt đầu lại từ memory thấp, mua thêm thời gian. Không sửa được nguyên nhân, leak sẽ quay lại.
- **`scale` lên 2–3 replica** khi memory cao do tải: mỗi pod nhận ít request hơn. Với leak thì scale không giúp, vì mọi replica đều leak.
- Sau khi thực thi: working set về thấp, không còn restart mới trong vài phút.

## Khi nào đưa cho người

- OOM lặp lại ngay sau khi restart (vài phút): cần tăng memory limit hoặc sửa code (ngoài allowlist).
- Memory limit rõ ràng quá thấp so với mức dùng bình thường.
- Nhiều service cùng gần limit: nghi node thiếu memory.
