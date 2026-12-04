"""Patch cho từng hành động trong allowlist (rollout_undo: JSON patch, G5-27) — dùng chung cho dry-run (`dryRun=All`) và chạy thật.

Hàm thuần, không gọi Kubernetes: `executor.py` (chủ duy nhất của danh tính ghi) gửi patch này
hai lần, lần đầu với `dry_run="All"` để API server kiểm tra (RBAC, admission, schema) mà không
đổi gì, lần sau thật. Cùng một patch nên dry-run phản ánh đúng thứ sẽ chạy.
"""

from __future__ import annotations

import copy
from datetime import datetime

from src.models.proposal import SCALE_MAX, SCALE_MIN

RESTARTED_AT = "kubectl.kubernetes.io/restartedAt"  # đúng annotation `kubectl rollout restart` dùng
REVISION = "deployment.kubernetes.io/revision"
POD_TEMPLATE_HASH = "pod-template-hash"  # label controller thêm vào template của ReplicaSet, không thuộc Deployment


def restart_patch(now: datetime) -> dict:
    """Đổi annotation của pod template → Deployment cuộn pod mới, spec còn lại giữ nguyên."""
    return {"spec": {"template": {"metadata": {"annotations": {RESTARTED_AT: now.isoformat()}}}}}


def scale_patch(replicas: int) -> dict:
    if not SCALE_MIN <= replicas <= SCALE_MAX:
        raise ValueError(f"replicas phải trong [{SCALE_MIN}, {SCALE_MAX}]")
    return {"spec": {"replicas": replicas}}


def undo_template(rs_template: dict) -> dict:
    """Pod template của ReplicaSet đích (dict JSON) → template cho Deployment: bỏ label `pod-template-hash`
    (như `kubectl rollout undo`), giữ nguyên phần còn lại."""
    tmpl = copy.deepcopy(rs_template)
    labels = (tmpl.get("metadata") or {}).get("labels")
    if labels:
        labels.pop(POD_TEMPLATE_HASH, None)
    return tmpl


def undo_patch(template: dict, from_revision: int) -> list[dict]:
    """JSON patch (RFC 6902) cho rollout_undo (G5-27). Op `test` làm việc kiểm "Deployment vẫn ở revision đã chốt"
    nguyên tử phía API server: có ai deploy / hoàn tác giữa lúc duyệt và lúc chạy → 422, không đổi gì.
    `replace /spec/template` thay cả template (strategic merge gộp env theo tên nên không bỏ được biến thừa).
    Chỉ đụng `spec.template`: không đổi replicas, selector, strategy."""
    return [
        {"op": "test", "path": "/metadata/annotations/" + REVISION.replace("~", "~0").replace("/", "~1"),
         "value": str(from_revision)},
        {"op": "replace", "path": "/spec/template", "value": template},
    ]
