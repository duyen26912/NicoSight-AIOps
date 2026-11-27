## Cách gọi tool (giao thức JSON)

Mỗi lượt trả về đúng MỘT object JSON, không kèm chữ nào khác:

- Muốn gọi tool: `{"tool_calls": [{"name": "<tên tool>", "args": {"service": "<service>"}}], "thought": "<1 câu: vì sao gọi>"}`
  (tối đa {{max_calls_per_round}} tool mỗi lượt). Kết quả trả về ở tin nhắn tiếp theo.
- Muốn kết luận: object kết luận ở mục "Kết luận" bên dưới, KHÔNG có khoá `tool_calls`.
