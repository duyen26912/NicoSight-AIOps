# GitHub Repo và thiết lập AI Log — Gate 01

> Written for: mentor chấm Gate 01 và thành viên nhóm cần kiểm tra hoặc cài lại môi trường.

## 1. Thông tin repo

| Mục | Nội dung |
|---|---|
| Repo | https://github.com/AI20K-Build-Phase-Cohort-5/P-060 |
| Nhánh chính | `main` |
| Nhánh làm việc | `dev-[ten-thanh-vien]` (đặt theo tên thành viên, ví dụ `dev-<ten>`) |
| Quy ước commit | Commit message và mô tả PR viết bằng tiếng Việt (`language-convention.md`) |
| Quy trình review | Có `.github/CODEOWNERS` và `.github/PULL_REQUEST_TEMPLATE.md` |
| CI | GitHub Actions: `.github/workflows/ci.yml` |

## 2. Cấu trúc tài liệu G1

```text
docs/
└── g1/
    ├── assets/                           # Hình ảnh, sơ đồ và tài nguyên
    ├── 01-brief.md                       # Brief 1 trang
    ├── 03_wireframe_ui_flow.md           # Wireframe và UI Flow
    ├── 04_github_repo_ai_log_setup.md    # File này
    └── prd.md                            # Product Requirements Document
```

### Chức năng từng thành phần

| File / Thư mục | Chức năng |
|---|---|
| `docs/` | Thư mục chứa tài liệu của dự án |
| `docs/g1/` | Tài liệu phục vụ Gate 01 |
| `assets/` | Chứa hình ảnh, sơ đồ kiến trúc, wireframe và UI Flow |
| `01-brief.md` | Mô tả tổng quan dự án, vấn đề, mục tiêu và phạm vi |
| `prd.md` | Đặc tả yêu cầu sản phẩm, chức năng và phi chức năng |
| `03_wireframe_ui_flow.md` | Mô tả giao diện và luồng tương tác của người dùng |
| `04_github_repo_ai_log_setup.md` | Thông tin GitHub Repository và hướng dẫn thiết lập AI Log |

## 3. Thiết lập AI Log

### 3.1. Mục đích

AI Log được sử dụng để ghi lại quá trình ứng dụng AI trong quá trình phát triển dự án.

Các thông tin cần ghi nhận:

- Công cụ AI được sử dụng.
- Prompt đã sử dụng.
- Kết quả AI tạo ra.
- Những thay đổi hoặc chỉnh sửa của thành viên.
- Kết quả cuối cùng sau khi kiểm tra.

### 3.2. Nguyên tắc sử dụng AI

- AI được sử dụng để hỗ trợ phân tích, thiết kế và lập trình.
- Thành viên chịu trách nhiệm kiểm tra kết quả do AI tạo ra.
- Không đưa thông tin nhạy cảm như API Key, Token hoặc Password vào prompt.
- Các thay đổi quan trọng cần được kiểm tra trước khi commit.
- Ghi lại các quyết định kỹ thuật quan trọng có sử dụng AI.

## 4. Kiểm tra trước khi nộp

- [ ] Repository đã được tạo và có thể truy cập.
- [ ] Nhánh `main` đã được thiết lập.
- [ ] Cấu trúc thư mục `docs/g1/` đầy đủ.
- [ ] File `01-brief.md` đã hoàn thiện.
- [ ] File `prd.md` đã hoàn thiện.
- [ ] File `03_wireframe_ui_flow.md` đã hoàn thiện.
- [ ] File `04_github_repo_ai_log_setup.md` đã hoàn thiện.
- [ ] AI Log được thiết lập và có thể ghi nhận quá trình làm việc.
- [ ] Các thay đổi đã được commit và push lên GitHub.

## 5. Ghi chú về trạng thái hiện tại

### Tài liệu Gate 01

Các tài liệu thuộc Gate 01 được tổ chức tại:

`docs/g1/`

### Quy trình cập nhật

1. Thành viên tạo nhánh làm việc riêng.
2. Chỉnh sửa tài liệu hoặc mã nguồn.
3. Kiểm tra nội dung trước khi commit.
4. Commit với thông điệp rõ ràng bằng tiếng Việt.
5. Push nhánh lên GitHub.
6. Tạo Pull Request vào nhánh chính.
7. Review và merge khi đạt yêu cầu.

### Lưu ý

- Mỗi thành viên cần kiểm tra thay đổi trước khi push.
- Không commit thông tin nhạy cảm.
- Các tài liệu phải được cập nhật khi yêu cầu dự án thay đổi.
- Quá trình sử dụng AI cần được ghi nhận minh bạch.