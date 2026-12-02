"""Lọc K8s event dùng chung cho trang incident (G5-22, `/context`) và tool chat `get_k8s_events`.

Chaos không được hiện trên trang incident hay đưa cho agent (quyết định G5-22): Chaos Mesh ghi event ngay trong
namespace của app, trên object `chaos-mesh.org/*` (PodChaos, NetworkChaos, StressChaos, ...) và do
`chaos-controller-manager` báo. Event của pod bị chaos tác động (Killing, BackOff, Unhealthy) là hệ quả thật mà SRE
cần thấy, nên vẫn giữ.
"""

from __future__ import annotations

CHAOS_API_GROUP = "chaos-mesh.org"


def is_chaos_event(event) -> bool:
    """Event về object của Chaos Mesh, hoặc do controller của Chaos Mesh báo."""
    obj = getattr(event, "involved_object", None)
    api_version = str(getattr(obj, "api_version", None) or "")
    if api_version.split("/", 1)[0] == CHAOS_API_GROUP:
        return True
    source = getattr(event, "source", None)
    components = (getattr(source, "component", None), getattr(event, "reporting_component", None))
    return any("chaos" in str(c or "").lower() for c in components)
