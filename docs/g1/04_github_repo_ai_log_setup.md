# GitHub Repo và thiết lập AI Log — Gate 01

> Dành cho mentor chấm Gate 01 và thành viên cần cài lại môi trường.

## 1. Repo

| Mục | Nội dung |
|---|---|
| Repo | https://github.com/AI20K-Build-Phase-Cohort-5/P-060 |
| Nhánh | `main` (bản nộp) · `develop` (tích hợp) · `docs` (tài liệu) · `feat/<mã>` (tính năng, ví dụ `feat/US01`) |
| CI | `.github/workflows/ci.yml`: lint + test (Python 3.11) khi push `main` / `develop` và khi mở PR vào `main` |
| Review | `.github/CODEOWNERS`, `.github/PULL_REQUEST_TEMPLATE.md` |
| Quy ước | Commit message và mô tả PR bằng tiếng Việt |

Tài liệu Gate 01 nằm ở `docs/g1/`: `README.md` (mục lục), `01_brief.md`, `02_prd.md`, `03_wireframe_ui_flow.md`, file này, và ảnh trong `assets/`. Brief và PRD là nguồn sự thật về phạm vi.

## 2. AI Log

**Ghi tự động.** Mỗi lần thành viên gửi prompt, hook của công cụ AI gọi `scripts/log_hook.py` để ghi vào `.ai-log/session.jsonl` (công cụ, prompt, thời điểm, nhánh, commit).

| Công cụ | Cấu hình hook |
|---|---|
| Claude Code | `.claude/settings.json` |
| Cursor · Codex · Gemini CLI | `.cursor/hooks.json` · `.codex/hooks.json` · `.gemini/settings.json` |
| GitHub Copilot · Antigravity | `.github/hooks/hooks.json` · `.agents/hooks.json` |
| Công cụ khác (ChatGPT web, ...) | Ghi tay: `python scripts/log_manual.py` |

**Nộp khi push.**
1. Cài pre-push hook một lần: `bash scripts/setup_hooks.sh` (Windows: `scripts/setup_hooks.ps1`).
2. Điền `AI_LOG_SERVER`, `AI_LOG_API_KEY` vào `.env` (mẫu ở `.env.example`).
3. Mỗi lần `git push`, `scripts/submit_log.py` gửi log lên server chấm rồi lưu vào `.ai-log/archive/`. Gửi lỗi thì giữ lại cho lần sau; hook không chặn push.

**Nguyên tắc.**
- Không tắt hook, không dùng `--no-verify`.
- Không đưa API key, token, mật khẩu, kubeconfig vào prompt hay commit.
- Kiểm tra kết quả AI trước khi commit; ghi quyết định quan trọng vào `JOURNAL.md`.

## 3. Checklist trước khi nộp

- [ ] Repo truy cập được; có nhánh `main` và `docs`.
- [ ] `docs/g1/` đủ README, 4 tài liệu và `assets/`.
- [ ] Mỗi thành viên đã chạy `setup_hooks.sh`, cấu hình `.env`, và `.ai-log/session.jsonl` có ghi prompt.
- [ ] Đã commit và push lên GitHub.
