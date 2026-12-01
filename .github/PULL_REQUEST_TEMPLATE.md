## Ticket

<!-- Link ClickUp, vd. MVP-07: https://app.clickup.com/t/... — mỗi PR một ticket, nhánh <loại>/<mã ticket> (feat | fix | chore | docs), vd. feat/G4-23 -->

## Thay đổi gì

<!-- Ngắn gọn: làm gì, vì sao. Quyết định đáng chú ý / khác với PRD thì ghi rõ. -->

## Loại thay đổi

- [ ] `feat` — tính năng mới
- [ ] `fix` — sửa lỗi
- [ ] `chore` / `refactor` / `test` / `ci` / `infra`
- [ ] `docs` — tài liệu dự án
- [ ] `docs` — **nội dung Technical Book** (`docs/guide/**`) → cần review của `@AI20K-Build-Phase/book-maintainers`

## Kiểm tra

<!-- Đã chạy gì và kết quả. Có UI: ảnh màn hình (SRE và Team Lead nếu khác nhau). Có chạy trên k3s: lệnh + kết quả. -->

- [ ] `make lint` (ruff) sạch, `make test` (pytest) xanh
- [ ] Đụng `web/`: `pnpm lint` và `pnpm build` (hoặc `tsc --noEmit`) sạch
- [ ] Đổi model API (`src/models/`): đã cập nhật `web/lib/types.ts` và chạy `python scripts/gen_api_mocks.py`

## An toàn (bỏ qua mục không liên quan)

- [ ] **Không có API key / token / kubeconfig / credential** trong diff (kể cả `.env.example`)
- [ ] Thao tác thay đổi hệ thống chỉ đi qua HITL (`src/hitl/`), có audit, AI không tự duyệt
- [ ] Danh tính ServiceAccount đúng chỗ: chỉ `src/hitl/executor.py` dùng remediation-executor, chỉ `src/services/chaos.py` dùng chaos-injector
- [ ] Prompt không nêu tên service / loại lỗi rút ra từ Dev hay Test; RAG không đọc case Dev/Test
- [ ] Không tắt AI-log hook, không dùng `--no-verify`

<!--
Nhắc: nội dung docs/guide/ merge vào main sẽ được đồng bộ lên
https://phoenix.note.transformerlabs.ai/technical-book
-->
