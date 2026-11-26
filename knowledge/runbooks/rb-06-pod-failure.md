---
id: rb-06-pod-failure
title: Pod failure (pod bị kill hoặc ngừng phục vụ)
fault_type: pod_failure
signals: [availability, errors, traffic]
allowed_actions: [rollout_restart, scale]
sources:
  - https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/
  - https://kubernetes.io/docs/tasks/debug/debug-application/debug-pods/
  - https://chaos-mesh.org/docs/simulate-pod-chaos-on-kubernetes/
written: 2026-11-20
author: Nguyễn Thị Duyên
---

# Pod failure (pod bị kill hoặc ngừng phục vụ)

Một hoặc nhiều pod của service bị kill hoặc không Ready. Nếu service chỉ có 1 replica, nó **không phục vụ được** cho tới khi pod mới Ready; mọi caller nhận lỗi.

## Triệu chứng

- Alert `PodNotReady` và / hoặc `PodRestarting` trên service; `ServiceTrafficDrop` (request rate tới service giảm mạnh).
- Mọi caller của service báo lỗi (`UNAVAILABLE`, connection refused) cùng lúc.
- Bị kill một lần thì lỗi ngắn rồi tự hết khi pod mới Ready; ngừng phục vụ kéo dài thì lỗi kéo dài.

## Cần xem

- **Pods:** pod mới tạo trong cửa sổ sự cố (tên khác, tuổi nhỏ); `kube_pod_status_ready`; lý do kết thúc (`last_terminated_reason`) **không phải** `OOMKilled`; trạng thái `CrashLoopBackOff` / `ImagePullBackOff` nếu có.
- **Metrics:** request rate tới service về gần 0; error ratio của **mọi** cạnh tới service tăng.
- **Logs:** log khởi động của pod mới; lỗi kết nối ở mọi caller.
- **Events Kubernetes:** Killing, Started, BackOff, FailedScheduling.

## Phân biệt với lỗi giống

| Lỗi giống | Khác ở đâu |
|---|---|
| OOMKilled ([rb-02](rb-02-memory-oom.md)) | Lý do `OOMKilled`, memory tăng tới limit trước đó |
| Network partition ([rb-05](rb-05-network-partition.md)) | Chỉ một cạnh lỗi; pod vẫn Ready và phục vụ caller khác |
| Lỗi cấu hình / code lúc khởi động | `CrashLoopBackOff` với lỗi rõ trong log khởi động; restart không giúp |

## Khắc phục (trong allowlist)

- **Pod đã tự hồi phục** (bị kill một lần, pod mới Ready): không cần thao tác; ghi nhận và theo dõi.
- **`rollout_restart`** khi pod kẹt không Ready mà không phải `CrashLoopBackOff` do cấu hình.
- **`scale` lên 2–3 replica** để service còn phục vụ khi một pod chết (giảm thời gian gián đoạn lần sau).

## Khi nào đưa cho người

- `CrashLoopBackOff` / `ImagePullBackOff`: lỗi cấu hình, image hoặc code, ngoài allowlist.
- Pod không được lên lịch (`FailedScheduling`): node thiếu tài nguyên.
- Pod liên tục bị kill dù không OOM: nghi có tác nhân bên ngoài (chaos, node lỗi).
