"""Bối cảnh tức thời của một incident (G5-22): `GET /api/v1/incidents/{id}/context`.

Trang incident mở ra là SRE thấy ngay: người dùng bị ảnh hưởng ra sao (golden signals của service đầu vào so với nền
trước alert), vừa có gì thay đổi (pod restart / OOM, K8s Warning, rollout / đổi image, đề xuất đã chạy), và dữ liệu
này đọc được từ đâu. Dựng hoàn toàn bằng code (`src/services/incident_context.py`), chỉ đọc qua `rca-reader`, không LLM.
Không có gì về chaos: event của object `chaos-mesh.org` bị lọc bỏ.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ImpactSignal = Literal["request_rate", "error_ratio", "latency_p99_seconds"]
ChangeKind = Literal[
    "oom_killed",  # container kết thúc với lý do OOMKilled trong cửa sổ
    "container_restart",  # container kết thúc (lý do khác) trong cửa sổ
    "crash_loop",  # container đang chờ CrashLoopBackOff
    "pod_created",  # pod mới (thay pod bị kill / rollout)
    "k8s_warning",  # K8s event type Warning (gộp theo object + reason)
    "rollout",  # ReplicaSet mới của Deployment (rollout restart / đổi cấu hình)
    "image_change",  # ReplicaSet mới đổi image so với revision trước
    "proposal_executed",  # đề xuất HITL của incident đã chạy / rollback
    "config_change",  # G5-26.1: revision mới đổi env (chỉ tên biến) / resources
    "scale",  # G5-26.1: spec.replicas đổi
    "external_change",  # G5-26.1: thay đổi do nguồn ngoài K8s báo (POST /changes: CD, hệ khác)
]
ContextSource = Literal["prometheus", "k8s_pods", "k8s_events", "k8s_replicasets", "proposals", "change_log"]


class ImpactSeries(BaseModel):
    """Một golden signal của một service: chuỗi điểm + nền trước alert (median) + giá trị hiện tại."""

    service: str
    signal: ImpactSignal
    points: list[tuple[datetime, float]] = Field(default_factory=list, description="(thời điểm, giá trị), tăng dần")
    baseline: float | None = Field(default=None, description="Median các điểm trước alert_time; None khi thiếu nền")
    current: float | None = Field(default=None, description="Điểm cuối cùng")
    ratio: float | None = Field(default=None, description="Trung bình sau alert / nền (như deviation.py)")
    level: int = Field(default=0, ge=0, le=2, description="0 bình thường, 1 lệch, 2 lệch rất mạnh (deviation.level)")
    query: str | None = Field(default=None, description="PromQL để mở trên Prometheus")


class Change(BaseModel):
    at: datetime
    kind: ChangeKind
    service: str | None = None
    object: str = Field(default="", description="Kind/name, vd. Pod/cartservice-6d9f-abcde")
    message: str = Field(default="", max_length=300)
    count: int = Field(default=1, ge=1, description="Số lần (event gộp)")
    source: str | None = Field(default=None, description="Sổ thay đổi (G5-26.1): k8s | cicd | hitl | manual; snapshot = ảnh chụp lúc chẩn đoán (G6-17)")


class SourceCoverage(BaseModel):
    source: ContextSource
    ok: bool
    detail: str = Field(default="", description="Lỗi / timeout, hoặc ghi chú (vd. không có dữ liệu)")


class IncidentContext(BaseModel):
    incident_id: str
    generated_at: datetime
    alert_time: datetime = Field(..., description="Alert sớm nhất của incident (mốc chia nền / sau alert)")
    window_start: datetime
    window_end: datetime
    impact_services: list[str] = Field(default_factory=list, description="Service đầu vào (người dùng gọi trực tiếp)")
    impact: list[ImpactSeries] = Field(default_factory=list)
    changes: list[Change] = Field(default_factory=list, description="Mới nhất trước")
    coverage: list[SourceCoverage] = Field(default_factory=list)
    untraced: list[str] = Field(default_factory=list, description="Service liên quan không có trace của chính nó")
    partial: bool = Field(default=False, description="Có nguồn lỗi / quá giờ: thiếu một phần")
