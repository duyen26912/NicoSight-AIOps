# Pitch deck và video demo

## Pitch deck

### Slide thuyết trình của nhóm (PowerPoint / Google Slides)

| File | Dùng khi |
|---|---|
| [NicoSight_Pitching_Slide.pptx](NicoSight_Pitching_Slide.pptx) | Bản PowerPoint của nhóm (NicoSight Team P060), tải về để trình chiếu hoặc chỉnh sửa |
| [Xem trên Google Slides](https://docs.google.com/presentation/d/1KYfI8-Oyo9O9q4eft3nO-J-IuUbV3QUa/edit?slide=id.p8#slide=id.p8) | Xem online, không cần tải |

### Bản HTML / PDF

| File | Dùng khi |
|---|---|
| [pitch_deck.pdf](pitch_deck.pdf) | Xem nhanh trên GitHub, nộp Phoenix Portal, in (15 trang, 1280 × 720) |
| [pitch_deck.html](pitch_deck.html) | Trình chiếu: tải về rồi mở bằng trình duyệt (cần mạng để tải font). Phím `N` bật / tắt ghi chú người nói |

Số liệu trong deck là **số báo cáo** đo một lần trên bản freeze `v2.14.0` (08–09/12), cùng nguồn với
[eval/results/report.md](../eval/results/report.md) và
[docs/g3/02_evaluation_metrics_report.md](../docs/g3/02_evaluation_metrics_report.md). Dữ liệu biểu đồ nằm trong khối
`<script>` cuối file HTML (biến `DATA`).

| # | Slide | Nội dung |
|---|---|---|
| 1 | NicoSight | Tên sản phẩm, nhóm, vai trò |
| 2 | Bài toán | Alert storm, alert to nhất không phải nguyên nhân gốc, dữ liệu rời rạc, khắc phục có rủi ro |
| 3 | Giải pháp | Gom alert → tìm nguyên nhân gốc → đề xuất khắc phục; con người duyệt mọi thay đổi |
| 4 | Pipeline 6 lớp | Nguồn dữ liệu, thống kê, AI agent, HITL / Policy, backend, dashboard |
| 5 | RCA | Lượt 0 bằng code, ReAct ≤ 12 vòng, RAG, Verifier, trần 1 USD / incident |
| 6 | An toàn | Cổng HITL, allowlist, backend chặn SRE tự duyệt, audit hash chain; 127/127 kịch bản |
| 7 | Phương pháp đánh giá | Split RCAEval chốt trước, chỉnh trên Dev, Test chạy 1 lần, 95% CI, McNemar + Holm |
| 8–9 | Test chính (60 case) | AC@1 service 0.967, service + loại lỗi 0.767; so BARO, MM-BARO, reference agent |
| 10 | Quá trình phát triển | Dev từ 0.30 lên 0.72; ablation RAG |
| 11 | Chi phí, thời gian | 0.0036 USD / case (trung vị), thời gian chẩn đoán p50 / p90 |
| 12 | Generalization (120 case) | 97.5% output hợp lệ; thấp hơn reference agent trên TrainTicket |
| 13 | Live trên k3s | Phát hiện 98 s, chẩn đoán 47 s (trung vị `b2`), 0 false positive / 8 giờ |
| 14 | Khả thi, hướng phát triển | 2 môi trường k3s, CI chặn khi safety fail; self-consistency, RRF, ITBench |
| 15 | Tóm lại | 3 con số chính, hỏi đáp |

Tạo lại PDF sau khi sửa HTML (Chrome / Chromium):

```bash
google-chrome --headless=new --no-pdf-header-footer --virtual-time-budget=8000 \
  --print-to-pdf=presentation/pitch_deck.pdf "file://$PWD/presentation/pitch_deck.html"
```

Bản cũ: [archive/scope_deck_2026-11-15.html](archive/scope_deck_2026-11-15.html) là slide chốt scope G1 (15/11), giữ
làm lịch sử, không dùng cho Demo Day.

## Video demo

| Video | Thời lượng | Link |
|---|---|---|
| Giới thiệu NicoSight | 3:10 | <https://www.youtube.com/watch?v=fauwHYOVH2g> |
| Demo ngắn | 2:28 | <https://www.youtube.com/watch?v=DQGho07hCG0> |
| Demo đầy đủ | 8:29 | <https://youtu.be/VhdkPv_9JLo> |
| Video bổ sung | | <https://www.youtube.com/watch?v=GS6WvTVUu9U> |

## Demo trực tiếp

- Live URL: <https://c5-app-t060.hieukd.dev> (production). Cách vào cho người dùng pilot:
  [docs/g3/01_production_deployment_report.md §2](../docs/g3/01_production_deployment_report.md#2-truy-cập-cho-người-dùng-pilot).
- Kịch bản demo, checklist trước giờ demo và phương án dự phòng: [demo_script.md](demo_script.md).
