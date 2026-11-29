# CLAUDE.md — Project context cho Claude Code (C4/C5)

> Inspire team 008 (CLAUDE.md structure).

## Quick Rehydrate (≤ 60s)

Đọc nhanh khi mất context:
- **Đây là**: AI20K Agent Template — starter code cho học viên VinUni build AI Agent.
- **Stack**: Python 3.12, FastAPI, LangGraph 1.x, LangChain 1.x, Pydantic v2.
- **Mock-first**: agent chạy được KHÔNG cần OPENAI_API_KEY (xem `src/services/llm.py`).
- **Chạy server**: `uvicorn src.main:app --reload` → http://localhost:8000/docs
- **Chạy test**: `pytest tests/ -v`
- **Chạy eval**: `python eval/run_eval.py`

## Current Invariants (để không drift)

- **Source of truth kỹ thuật**: code trong `src/`. File `.md` (kể cả file này) chỉ là
  tóm tắt — khi mâu thuẫn, CODE WINS (inspire team 011 source-of-truth rule).
- **Graph chẩn đoán**: `src/agents/graph.py` (LangGraph, state `DiagnosisState` ở `state.py`):
  topology → rank → investigate → verify → finalize; `diagnose()` là điểm vào duy nhất.
  Đừng thêm node mà không cập nhật state schema.
- **Agent chat của template** (trang "AI Agent", `POST /api/v1/chat`): `src/agents/chat_graph.py` +
  `chat_state.py`, nodes reason → act → human_review → assess → finalize trong `nodes/`.
- **Prompts**: nằm ở `prompts/*.md` (external file, `{{placeholder}}`). KHÔNG nhúng
  prompt dài trong Python string.
- **Guardrail agent chat**: `src/agents/guardrails.py` (chặn prompt injection trước LLM).
- **Logging hooks**: `.claude/.cursor/.codex/.gemini/.github` auto-log prompt vào
  `.ai-log/`. KHÔNG disable, KHÔNG bypass `--no-verify`.

## Commands hay dùng

```bash
make test          # pytest
make lint          # ruff check
make run           # uvicorn
python eval/run_eval.py
```

Slash commands (Claude Code): `/feature`, `/eval` (xem `.claude/commands/`).

## Kiến trúc

```
src/agents/
  diagnose.py         # diagnose(): điểm vào chẩn đoán, chạy graph.py
  graph.py, state.py  # LangGraph chẩn đoán: topology → rank → investigate → verify → finalize
  investigator.py, react_investigator.py  # investigator chỉ đọc (single / ReAct có giới hạn)
  chat_graph.py, chat_state.py, nodes/    # agent chat của template (POST /api/v1/chat)
  prompts.py          # loader + render_app_context
prompts/              # rca_*.md (investigator), postmortem.md
eval/                 # bench (Track A), live (Track C), runner mẫu + thresholds
```

## Quyết định kỹ thuật (ADR ngắn)

- **Mock-first LLM**: để template chạy được ngay khi clone → giảm friction sinh viên.
- **External prompt files**: tách prompt khỏi code → mentor review được, diff rõ.
- **Retry loop trong graph**: dùng conditional edge thay vì try/except đệ quy.
