"""App profile (G4-20): kiến thức riêng của app được giám sát, tách khỏi code và prompt.

Trước G4-20, hiểu biết về Online Boutique nằm cứng trong code (cạnh bù topology, service không tracing, target
cấm của HITL, namespace `boutique`) và trong prompt. Giờ nằm trong `profiles/<name>.yaml`, chọn bằng `APP_PROFILE`:

- `online-boutique` (mặc định): đúng hành vi cũ (server của nhóm, benchmark RCAEval).
- `generic`: rỗng, cho app bất kỳ trên k3s của khách; namespace lấy từ `APP_NAMESPACE`.
- đường dẫn tới một file `.yaml` (vd. ConfigMap mount vào pod): profile tự viết theo cùng schema.
- `train-ticket`, `sock-shop` (G6-19): chỉ cho bench replay RCAEval, chọn theo bộ dữ liệu của từng case bằng
  `use_profile()` (một đợt chạy có thể lẫn nhiều app), không đặt qua APP_PROFILE.

Namespace hiệu lực = `APP_NAMESPACE` (tên cũ `BOUTIQUE_NAMESPACE`) nếu đặt, không thì `namespace` của profile. Đây
cũng là allowlist namespace của HITL: policy vẫn là code (`src/hitl/policy.py`), vẫn đúng 1 namespace, chỉ giá trị
lấy từ cấu hình. Profile hỏng / thiếu namespace → lỗi ngay lúc nạp (fail closed), không chạy với giá trị đoán.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml

from src.config import Settings, get_settings

PROFILES_DIR = Path(__file__).resolve().parents[1] / "profiles"
DEFAULT_PROFILE = "online-boutique"
_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_DNS1123 = re.compile(r"^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$")
_SYSTEM_NAMESPACES = frozenset({"aiops", "monitoring", "chaos-mesh", "kube-system", "kube-public", "kube-node-lease"})
_FIELDS = frozenset({
    "name", "namespace", "pod_label_selector", "app_description", "uninstrumented", "static_edges", "known_edges",
    "protected_targets", "stateful_targets", "telemetry_notes", "chaos",
})


class ProfileError(ValueError):
    """Profile không nạp được hoặc sai schema."""


@dataclass(frozen=True)
class ProtectedTarget:
    actions: frozenset[str]
    reason: str  # {action}, {target} được thay


@dataclass(frozen=True)
class AppProfile:
    name: str
    namespace: str
    pod_label_selector: str = "app={service}"
    app_description: str = "ứng dụng microservice (namespace `{namespace}`)"
    uninstrumented: frozenset[str] = frozenset()
    static_edges: tuple[tuple[str, str], ...] = ()
    known_edges: tuple[tuple[str, str], ...] = ()
    protected_targets: MappingProxyType = field(default_factory=lambda: MappingProxyType({}))
    stateful_targets: frozenset[str] = frozenset()
    telemetry_notes: str = ""
    chaos: bool = False

    def pod_selector(self, service: str) -> str:
        return self.pod_label_selector.replace("{service}", service)

    def describe_app(self) -> str:
        return self.app_description.replace("{namespace}", self.namespace)


def _str_list(raw: Any, key: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(x, str) and x for x in raw):
        raise ProfileError(f"{key}: phải là danh sách chuỗi khác rỗng")
    return raw


def _edges(raw: Any, key: str) -> tuple[tuple[str, str], ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ProfileError(f"{key}: phải là danh sách cạnh [client, server]")
    out = []
    for e in raw:
        if not (isinstance(e, list) and len(e) == 2 and all(isinstance(x, str) and x for x in e)) or e[0] == e[1]:
            raise ProfileError(f"{key}: cạnh không hợp lệ {e!r}")
        out.append((e[0], e[1]))
    return tuple(out)


def parse_profile(data: Any, *, namespace_override: str = "", source: str = "profile") -> AppProfile:
    """Dựng AppProfile từ dict đã đọc từ YAML. Raise ProfileError khi sai schema."""
    from src.models.proposal import ALLOWED_ACTIONS  # import muộn: proposal.py import module này

    if not isinstance(data, dict):
        raise ProfileError(f"{source}: phải là mapping YAML")
    unknown = set(data) - _FIELDS
    if unknown:
        raise ProfileError(f"{source}: khoá lạ {sorted(unknown)}")
    name = data.get("name")
    if not isinstance(name, str) or not _NAME.match(name):
        raise ProfileError(f"{source}: name không hợp lệ {name!r}")

    namespace = namespace_override or data.get("namespace") or ""
    if not isinstance(namespace, str) or not namespace:
        raise ProfileError(f"{source}: chưa có namespace (đặt APP_NAMESPACE)")
    if not _DNS1123.match(namespace) or namespace in _SYSTEM_NAMESPACES:
        raise ProfileError(f"{source}: namespace không hợp lệ {namespace!r}")

    selector = data.get("pod_label_selector", "app={service}")
    if not isinstance(selector, str) or "{service}" not in selector:
        raise ProfileError(f"{source}: pod_label_selector phải chứa {{service}}")

    protected: dict[str, ProtectedTarget] = {}
    raw_protected = data.get("protected_targets") or {}
    if not isinstance(raw_protected, dict):
        raise ProfileError(f"{source}: protected_targets phải là mapping")
    for target, spec in raw_protected.items():
        if not isinstance(spec, dict) or set(spec) - {"actions", "reason"}:
            raise ProfileError(f"{source}: protected_targets.{target} cần actions, reason")
        actions = frozenset(_str_list(spec.get("actions"), f"protected_targets.{target}.actions"))
        if not actions or not actions <= ALLOWED_ACTIONS:
            raise ProfileError(f"{source}: protected_targets.{target}.actions phải thuộc {sorted(ALLOWED_ACTIONS)}")
        reason = spec.get("reason") or "{action} bị cấm với {target} theo app profile"
        protected[str(target)] = ProtectedTarget(actions, str(reason))

    for key in ("app_description", "telemetry_notes"):
        if not isinstance(data.get(key, ""), str):
            raise ProfileError(f"{source}: {key} phải là chuỗi")
    if not isinstance(data.get("chaos", False), bool):
        raise ProfileError(f"{source}: chaos phải là true | false")

    kwargs: dict[str, Any] = {}
    if data.get("app_description"):
        kwargs["app_description"] = data["app_description"]
    return AppProfile(
        name=name,
        namespace=namespace,
        pod_label_selector=selector,
        uninstrumented=frozenset(_str_list(data.get("uninstrumented"), "uninstrumented")),
        static_edges=_edges(data.get("static_edges"), "static_edges"),
        known_edges=_edges(data.get("known_edges"), "known_edges"),
        protected_targets=MappingProxyType(protected),
        stateful_targets=frozenset(_str_list(data.get("stateful_targets"), "stateful_targets")),
        telemetry_notes=(data.get("telemetry_notes") or "").strip("\n"),
        chaos=bool(data.get("chaos", False)),
        **kwargs,
    )


def profile_path(ref: str) -> Path:
    """`online-boutique` → profiles/online-boutique.yaml; giá trị kết thúc bằng .yaml / .yml là đường dẫn."""
    if ref.endswith((".yaml", ".yml")):
        return Path(ref)
    if not _NAME.match(ref):
        raise ProfileError(f"APP_PROFILE không hợp lệ: {ref!r}")
    return PROFILES_DIR / f"{ref}.yaml"


@lru_cache(maxsize=8)
def load_profile(ref: str = DEFAULT_PROFILE, namespace_override: str = "") -> AppProfile:
    path = profile_path(ref)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ProfileError(f"Không đọc được app profile {ref!r} ({path}): {e}") from e
    return parse_profile(data, namespace_override=namespace_override, source=str(path))


# Profile ghi đè trong một ngữ cảnh (G6-19, bench replay): asyncio task và asyncio.to_thread kế thừa contextvar,
# nên cả lượt diagnose của một case thấy cùng profile.
_OVERRIDE: ContextVar[AppProfile | None] = ContextVar("app_profile_override", default=None)


@contextmanager
def use_profile(ref: str) -> Iterator[AppProfile]:
    """Dùng profile `ref` thay cho APP_PROFILE trong khối `with` (bench replay: mỗi case một app)."""
    token = _OVERRIDE.set(load_profile(ref))
    try:
        yield _OVERRIDE.get()
    finally:
        _OVERRIDE.reset(token)


def get_profile(settings: Settings | None = None) -> AppProfile:
    """Profile hiệu lực: profile của `use_profile()` nếu đang trong khối đó (và không truyền `settings`); không thì
    theo cấu hình (APP_PROFILE, APP_NAMESPACE) của process."""
    if settings is None and (override := _OVERRIDE.get()) is not None:
        return override
    s = settings or get_settings()
    return load_profile(s.app_profile or DEFAULT_PROFILE, s.app_namespace)


def allowed_namespace() -> str:
    """Namespace duy nhất mà HITL được thao tác (và datasource live đọc)."""
    return get_profile().namespace
