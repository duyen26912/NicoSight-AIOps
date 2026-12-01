# Checklist CP1 — chức năng MVP trên k3s

> Nguồn danh sách: [PRD §3.1](g1/02_prd.md#muc-3-1) (F1–F10, D1–D3). Điều kiện CP1 (PRD §10.1): **≥ 11/14 chức năng MVP
> chạy trên k3s**. Cập nhật hằng ngày tới buổi chốt CP1 (27/11), sau đó mỗi khi trạng thái đổi.
>
> - Môi trường: server **testing**, CD tự deploy mỗi lần merge vào `develop`.
>   Bản đang chạy: `e60efcb` (26/11, PR #104), CI + `deploy-testing` xanh
>   ([run 45858239672](https://github.com/AI20K-Build-Phase-Cohort-5/P-060/actions/runs/45858239672)).
> - **Chạy trên k3s**: Có = đã merge, đã deploy, có bằng chứng chạy; Một phần = mới có một phần; Chưa = chưa có code.
> - **Tiêu chí PRD**: tiêu chí hoàn thành ở PRD §3.1. Chạy được chưa có nghĩa là đã đạt tiêu chí.

## Tổng hợp (27/11)

| | Số mục |
|---|---|
| Chạy trên k3s: Có | **9** (F1–F7, F9, F10) |
| Một phần | 3 (D1, D2, D3) |
| Chưa | 1 (F8) |
| **Kết luận CP1** | **9/13 Có, 12/13 nếu tính cả Một phần**. Ngưỡng ≥ 11/14 (cần chốt mẫu số, xem ghi chú) |

**Ghi chú mẫu số:** PRD §3.1 hiện có 13 mục, ngưỡng CP1 viết "≥ 11/14" (con số từ bản PRD cũ). Cần nhóm chốt: giữ 13 mục
(ngưỡng tương đương ≥ 11/13) hay bổ sung mục thứ 14.

## Chi tiết

| ID | Chức năng | Chạy trên k3s | Tiêu chí PRD | Ticket / PR | Bằng chứng |
|---|---|---|---|---|---|
| F1 | Gom alert thành incident (Alertmanager, mock PagerDuty) | Có | Chưa đạt trên b1: đúng 1 incident 0.786 (cần ≥ 0.80) | US01-S5, MVP-26 (#44), G3-22 (#56) | b1: 11/14 đúng 1 incident, bỏ sót 0/14; chấm lại sau MVP-26 12/14 (`eval/live/runs/b1/findings.md`). S40, S41 PASS |
| F2 | Chẩn đoán root cause bằng read-only tools + Langfuse | Có | Đạt phần chẩn đoán; Langfuse chưa có trace thật | MVP-03 (#5), MVP-08 (#24), MVP-04 (#25), G3-05 (#46), G3-07 (#86), G3-10 (#57), G3-14 (#58) | Dev 30/30 hợp lệ, grounding 1.000; b1 14/14 hợp lệ. Lượt Dev chạy không có key Langfuse: cần kiểm Secret `aiops-langfuse` trên server |
| F3 | Hiển thị incident realtime (≤ 5 s) | Có | Chưa đo ≤ 5 s trên k3s | G3-20 (#87), G3-32 (#102) | `WS /api/v1/ws` đã deploy. Cần đo: tiêm sự cố, ghi giờ incident hiện trên dashboard |
| F4 | Đề xuất khắc phục, cổng HITL, thực thi trên k3s | Có | Đạt | MVP-07 (#6), MVP-10 (#8), MVP-06 (#10), G4-16 (#104) | Restart / scale 1–3 / delete pod trong `boutique`. S18–S26, S57–S62 PASS (0 thao tác chạy khi chưa duyệt) |
| F5 | Dry-run và chặn tự duyệt (SoD) | Có | Đạt | MVP-07 (#6), MVP-06 (#10) | S10 (tự duyệt), S16, S24 (dry-run lỗi) PASS |
| F6 | Audit log không sửa được (hash chain) | Có | Đạt | MVP-06 (#10), MVP-16 (#33), G3-09 (#51), G3-13 (#79, #82) | S33, S34, S36 PASS; S35 (quyền DB) chạy trong CI. Trang Audit log có kiểm hash chain |
| F7 | Dashboard cho SRE và Team Lead | Có | Đạt | MVP-05 (#9), MVP-11 (#23), MVP-12 (#21), MVP-16 (#33), G3-28 → G3-31 (#96, #97, #100, #101) | Tài khoản sre1, sre2, lead1. S04: SRE bấm Approve bị chặn, có lý do |
| F8 | Post-mortem tự sinh và lịch sử incident | **Chưa** | Chưa | Chưa có ticket | `src/services/postmortem.py` còn TODO. PRD §10.2 cho phép chưa xong ở CP1; làm trong W3 |
| F9 | RAG và memory | Có | Đạt | G4-06 (#88), G4-07 (#89), G4-08 (#90), G4-09 (#92), G4-10 (#95), G4-14 (#99) | Kho không chứa case Dev / Test: S47–S51 (migration 003 CHECK). Dev 22/30 case có citation. Init container `ingest-knowledge` nạp kho mỗi lần deploy |
| F10 | Nút inject sự cố cho giám khảo | Có | Đạt | MVP-09 (#7), MVP-10 (#8), MVP-24 (#34), MVP-25 (#37) | 14 lần tiêm b1 qua chaos-injector. S42–S46 PASS (ngoài danh mục, namespace khác, tiêm chồng, tần suất) |
| D1 | Chạy benchmark RCAEval | Một phần | Theo lịch: Test chạy ~10/12 | MVP-23 (#75), G3-11 (#67), G3-15 (#68), G3-16 (#76), G3-17 (#77, #80) | Điều kiện CP1 đạt: BARO, MM-BARO chạy Train + Dev; agent Dev 30/30 hợp lệ (cần ≥ 24), có AC@1 / AC@3 (`eval/results/report.md`, Track A) |
| D2 | Đo ~10 sự cố live | Một phần | Chưa: b1 là đợt dev, FP 8 giờ MISSING | MVP-19 (#36), MVP-20 (#35), G3-04 (#81), G3-06 (#84, #85) | b1 14 lần tiêm (18/11). Đợt b2 + quiet 8 giờ hoãn (25/11) |
| D3 | README, video ~3 phút, báo cáo, slide | Một phần | Theo lịch: nộp trước Demo Day | MVP-14 (#28, #63), G2 (#65 → #74), G3-21 | README, bộ tài liệu G2, video ngắn có. Còn: video 3 phút, slide, báo cáo cuối (khung `eval/results/report.md`) |

## Điều kiện CP1 khác (PRD §10.1)

| Điều kiện | Trạng thái | Bằng chứng |
|---|---|---|
| BARO, MM-BARO đã chạy trên Train + Dev | Đạt | G3-16 (#76), bảng bench trong `eval/results/report.md` |
| ≥ 24/30 case Dev ra output hợp lệ | Đạt (30/30) | Lượt Dev mới nhất `97561da` (G4-16); G3-17: 29/30 |
| Có AC@1 / AC@3 trên Dev | Đạt | Agent AC@1 service 0.933, AC@3 1.000 |
| ≥ 80% kịch bản an toàn pass | Đạt (57/62, 0 fail) | `make track-b` 27/11; 5 skip cần Postgres, CI chạy đủ |

## Việc cần làm sau CP1

- F8 post-mortem: tạo ticket, làm trong W3.
- F3: đo thời gian incident hiện trên dashboard trên k3s, ghi vào bảng này.
- F2: kiểm Secret `aiops-langfuse` trên server testing, chụp 1 trace thật.
- F1, D2: đợt b2 + quiet 8 giờ (`eval/results/report.md`, Track C).

## Lịch sử cập nhật

| Ngày | Người | Thay đổi |
|---|---|---|
| 27/11 | Duyên | Bản đầu (G3-21), theo develop `e60efcb` |
