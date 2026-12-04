"""Cổng HITL xác định — KHÔNG import LLM / LangChain.

- `executor.py` (MVP-07, G4-16): dry-run + thực thi rollout_restart / scale / delete_pod / rollout_undo bằng SA remediation-executor.
- `dry_run.py`, `rollback.py`: patch và kế hoạch hoàn tác (hàm thuần).
- `policy.py`, `proposals.py`, `audit.py` (MVP-06): RBAC, SoD, vòng đời đề xuất, audit hash chain.
"""
