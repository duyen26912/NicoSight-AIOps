# Prompts — external file pattern (C2)

Thư mục này chứa prompt dưới dạng `.md` file tách khỏi code (inspire team 004 —
`prompts/*.md` với `{{placeholder}}`). Lợi ích:

- Đổi prompt KHÔNG cần sửa code / deploy lại.
- Copywriter / mentor review được prompt mà không cần đọc Python.
- Diff history rõ ràng trên git.

## Cấu trúc

- `system_prompt.md` — system prompt đầy đủ, XML tags (`<role>` / `<context>` /
  `<instructions>` / `<rules>` / `<safeguards>` / `<output_format>` /
  `<verification>`). Inspire team 002, 004, 007.
- `safeguards.md` — quy tắc an toàn tách bạch khỏi personality (inspire team 005).
- `citation_rules.md` — contract citation với frontend (inspire team 006).
- `rca_mvp.md` + `rca_mvp_context.md` — investigator 1 lần gọi (MVP-03): system + context sự cố.
- `rca_react.md` + `rca_react_protocol_json.md` / `rca_react_protocol_native.md` — investigator ReAct có giới hạn
  (G4-02, v2 G4-12: dấu hiệu phân biệt loại lỗi + tool `search_knowledge`): `{{tools}}`, `{{protocol}}`,
  `{{max_iterations}}`, `{{max_calls_per_round}}`; context sự cố dùng chung
  `rca_mvp_context.md`. Không nêu service / fault type học từ Dev; chỉ chỉnh trên Dev.

## Placeholder

Dùng `{{tên_biến}}` — `src/agents/prompts.py` sẽ substitute. Ví dụ:
`{{shared_rules}}`, `{{safeguards}}`.

## Loader

```python
from src.agents.prompts import load_prompt, SHARED_RULES

prompt = load_prompt("system_prompt.md").format(
    shared_rules=SHARED_RULES,
    safeguards=load_prompt("safeguards.md"),
)
```

Loader cache (`@lru_cache`) để không đọc disk nhiều lần (inspire team 003).
