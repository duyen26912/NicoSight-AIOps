# G4-02 — lượt chạy tham khảo bằng model free (26/11)

**Không phải số cho quyết định 03/12.** Model khoá cho bản nộp là `gpt-6-luna`; tài khoản OpenRouter của nhóm chưa có
credit nên lượt này chạy `nvidia/nemotron-3.5-super-vl:free` qua OpenRouter (`MODEL_RCA` ghi đè bằng biến môi trường,
`.env` giữ `openai/gpt-6-luna`). Mục đích: chứng minh vòng ReAct chạy trọn với LLM thật, không đo chất lượng.

| File | Nội dung |
|---|---|
| `smoke_tool_calling.json` | G4-02.1: `scripts/smoke_tool_calling.py`, mọi mục chạy (native, parallel, tool_choice, nhiều vòng, JSON + tools, giao thức JSON); gợi ý `native` |
| `dev-20261126T074344/` | G4-02.4: `compare.py --split dev --limit 3 --max-iterations 6`, single vs react trên 3 case Dev đầu (`sorted(case_id)`), code `2cab5c6` |

Cột chi phí là **ước tính theo bảng giá `gpt-6-luna`** (`LLM_PRICE_*` mặc định) trên số token của model free; chi phí thật
0 USD. Thời gian phản ánh model free (~16 s / lời gọi), không phải `gpt-6-luna`.

Giới hạn: n = 3 (mọi chênh lệch đều không có ý nghĩa thống kê), khác model, free tier giới hạn ~50 lời gọi / ngày nên không
chạy đủ 30 case.
