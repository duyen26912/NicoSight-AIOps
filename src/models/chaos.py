"""Nút tạo sự cố cho giám khảo (F10) — contract MVP-02, hiện thực ở MVP-09.

Danh mục cố định: 7 kịch bản Chaos Mesh (`kind="chaos_mesh"`, `id` trùng tên file
`infra/manifests/chaos-examples/<id>.yaml`, test kiểm tra) + 1 kịch bản deploy lỗi (`kind="deploy"`, G5-26.3:
đổi Deployment thật, không tạo object Chaos Mesh; đặc tả ở `src/services/chaos.py: DEPLOY_FAULTS`). Track C gốc
chỉ dùng 7 kịch bản Chaos Mesh (`ORIGINAL_SCENARIOS`); kịch bản deploy báo cáo riêng.
Chỉ namespace `boutique`, 1 lần / 5 phút / tài khoản, tự xoá / hoàn tác sau 10 phút, reset chỉ Team Lead.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.models.rca import FaultType

ScenarioId = Literal[
    "payment-memory-leak",
    "productcatalog-delay",
    "cart-pod-kill",
    "currency-cpu-stress",
    "redis-network-loss",
    "checkout-payment-partition",
    "recommendation-pod-failure",
    "productcatalog-bad-deploy",
]
ScenarioKind = Literal["chaos_mesh", "deploy"]

CHAOS_TTL_MINUTES = 10
CHAOS_COOLDOWN_MINUTES = 5


class ChaosScenario(BaseModel):
    id: ScenarioId
    title: str
    target: str = Field(..., description="Deployment bị tiêm lỗi (nhãn đúng để chấm live)")
    fault_type: FaultType
    description: str
    kind: ScenarioKind = Field("chaos_mesh", description="chaos_mesh: object Chaos Mesh; deploy: đổi Deployment thật (G5-26.3)")


CHAOS_SCENARIOS: tuple[ChaosScenario, ...] = (
    ChaosScenario(id="payment-memory-leak", title="Payment rò rỉ bộ nhớ", target="paymentservice", fault_type="mem",
                  description="Memory tăng dần tới limit 192Mi → OOMKilled, checkout lỗi"),
    ChaosScenario(id="productcatalog-delay", title="Product catalog chậm", target="productcatalogservice", fault_type="delay",
                  description="Thêm 400ms độ trễ mạng, frontend và checkout chậm theo"),
    ChaosScenario(id="cart-pod-kill", title="Cart pod bị kill", target="cartservice", fault_type="pod_failure",
                  description="Kill 1 pod cartservice, lỗi ngắn trong lúc pod khởi động lại"),
    ChaosScenario(id="currency-cpu-stress", title="Currency nghẽn CPU", target="currencyservice", fault_type="cpu",
                  description="2 worker ép CPU, đổi tiền tệ chậm trên mọi trang"),
    ChaosScenario(id="redis-network-loss", title="Redis mất gói", target="redis-cart", fault_type="loss",
                  description="Mất 40% gói từ cartservice tới redis-cart; triệu chứng hiện ở cartservice"),
    ChaosScenario(id="checkout-payment-partition", title="Checkout mất kết nối Payment", target="checkoutservice",
                  fault_type="loss", description="Cắt mạng checkout → payment, đặt hàng thất bại"),
    ChaosScenario(id="recommendation-pod-failure", title="Recommendation ngừng chạy", target="recommendationservice",
                  fault_type="pod_failure", description="Mọi pod recommendation không phục vụ trong 3 phút"),
    ChaosScenario(id="productcatalog-bad-deploy", title="Deploy lỗi Product catalog", target="productcatalogservice",
                  fault_type="delay", kind="deploy",
                  description="Bản deploy mới thêm cấu hình làm mỗi lệnh gọi chậm thêm 400ms (đổi Deployment thật, "
                              "hiện trong sổ thay đổi); tự hoàn tác sau 10 phút"),
)
# 7 kịch bản Track C gốc (PRD §9 Live); kịch bản deploy (G5-26.3) đo và báo cáo riêng.
ORIGINAL_SCENARIOS: tuple[ChaosScenario, ...] = tuple(s for s in CHAOS_SCENARIOS if s.kind == "chaos_mesh")


class ChaosRequest(BaseModel):
    scenario: ScenarioId


class ChaosRun(BaseModel):
    """Một lần tiêm, trả về từ POST /chaos (202)."""

    id: str = Field(..., description="vd. ch_1a2b3c4d")
    scenario: ScenarioId
    target: str
    fault_type: FaultType
    started_by: str
    started_at: datetime
    expires_at: datetime = Field(..., description="started_at + 10 phút: tự xoá")
    status: Literal["running", "finished", "cleared"] = Field(
        "running", description="running: Chaos Mesh đang tiêm; finished: lỗi đã hết duration, chờ tự xoá (vẫn khoá)")


class ChaosStatus(BaseModel):
    """GET /chaos: sự cố đang chạy và thời điểm tài khoản hiện tại được tiêm tiếp."""

    active: ChaosRun | None = None
    cooldown_until: datetime | None = None
    external: list[str] = Field(
        default_factory=list,
        description="Sự cố trong boutique tạo ngoài dashboard còn hiệu lực: object Chaos Mesh (make chaos-*), vd. "
                    "NetworkChaos/x, hoặc Deployment đang mang cấu hình của kịch bản deploy lỗi; khoá nút tạo")
