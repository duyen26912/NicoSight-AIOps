# Prompts — external file pattern (C2)

Thư mục này chứa prompt dưới dạng `.md` file tách khỏi code (inspire team 004 —
`prompts/*.md` với `{{placeholder}}`). Lợi ích:

- Đổi prompt KHÔNG cần sửa code / deploy lại.
- Copywriter / mentor review được prompt mà không cần đọc Python.
- Diff history rõ ràng trên git.

## Cấu trúc

- `rca_mvp.md` + `rca_mvp_context.md` — investigator 1 lần gọi (MVP-03): system + context sự cố.
- `rca_react.md` + `rca_react_protocol_json.md` / `rca_react_protocol_native.md` — investigator ReAct có giới hạn
  (G4-02, v2 G4-12: dấu hiệu phân biệt loại lỗi + tool `search_knowledge`): `{{tools}}`, `{{protocol}}`,
  `{{max_iterations}}`, `{{max_calls_per_round}}`; context sự cố dùng chung
  `rca_mvp_context.md`. Không nêu service / fault type học từ Dev; chỉ chỉnh trên Dev.

## Placeholder

Dùng `{{tên_biến}}`; code render thay thế bằng `str.replace` (vd. `render_app_context()` trong
`src/agents/prompts.py` điền `{{app_description}}`, `{{telemetry_notes}}` từ app profile).

## Loader

```python
from src.agents.prompts import load_prompt, render_app_context

system = render_app_context(load_prompt("rca_react.md"))
```

Loader cache (`@lru_cache`) để không đọc disk nhiều lần.
