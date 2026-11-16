"""Patch cho từng hành động trong allowlist — dùng chung cho dry-run (`dryRun=All`) và chạy thật.

Hàm thuần, không gọi Kubernetes: `executor.py` (chủ duy nhất của danh tính ghi) gửi patch này
hai lần, lần đầu với `dry_run="All"` để API server kiểm tra (RBAC, admission, schema) mà không
đổi gì, lần sau thật. Cùng một patch nên dry-run phản ánh đúng thứ sẽ chạy.
"""

from __future__ import annotations

from datetime import datetime

from src.models.proposal import SCALE_MAX, SCALE_MIN

RESTARTED_AT = "kubectl.kubernetes.io/restartedAt"  # đúng annotation `kubectl rollout restart` dùng


def restart_patch(now: datetime) -> dict:
    """Đổi annotation của pod template → Deployment cuộn pod mới, spec còn lại giữ nguyên."""
    return {"spec": {"template": {"metadata": {"annotations": {RESTARTED_AT: now.isoformat()}}}}}


def scale_patch(replicas: int) -> dict:
    if not SCALE_MIN <= replicas <= SCALE_MAX:
        raise ValueError(f"replicas phải trong [{SCALE_MIN}, {SCALE_MAX}]")
    return {"spec": {"replicas": replicas}}
