#!/usr/bin/env python3
"""Render manifest theo target (G4-19): một bộ nguồn, nhiều cluster, không sửa file nguồn.

    python3 scripts/render.py out/render        # đọc tham số từ biến môi trường (Makefile export từ targets/*.env)

Tham số (mặc định = server của nhóm; không đặt gì → output giống hệt nguồn về ngữ nghĩa, test_render.py kiểm):
    APP_NAMESPACE  namespace của app được giám sát / khắc phục        (mặc định boutique)
    WITH_BOUTIQUE  1: nhóm quản lý namespace app (dựng Online Boutique)  (mặc định 1)
                   0: namespace app là của khách, ĐÃ có sẵn → không nằm trong manifests/namespaces, nên
                      `make down` không bao giờ xoá nó; không gắn nhãn / annotation lên nó.
    APP_PROFILE    app profile của backend (G4-20, profiles/*.yaml trong image; hoặc đường dẫn .yaml tuyệt đối trong
                   pod). Rỗng (mặc định): online-boutique khi WITH_BOUTIQUE=1, generic khi WITH_BOUTIQUE=0
    WITH_CHAOS     1: Chaos Mesh + quyền chaos-injector + CHAOS_MODE=k8s (mặc định 1); 0: bỏ hết, CHAOS_MODE=fake
    EXPOSE         nodeport (mặc định) | clusterip: Service aiops-web + jaeger-ui không mở NodePort
    AIOPS_IMAGE_TAG rỗng (mặc định): giữ tag trong manifest; khác rỗng: thay tag image backend/web + APP_VERSION
                   như deploy.yml (cluster không có CD, vd. k3s của khách)
    AIOPS_APP_ENV  rỗng (mặc định): giữ; khác rỗng: thay APP_ENV của backend/web

Biến đổi theo cấu trúc YAML (không envsubst): file nguồn vẫn là YAML hợp lệ cho CD (deploy.yml đọc thẳng
manifests/aiops/*.yaml) và cho `kubectl apply -f` trực tiếp.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import yaml

INFRA = Path(__file__).resolve().parents[1]
SOURCE_NS = "boutique"
RESERVED_NS = {"aiops", "monitoring", "chaos-mesh", "kube-system", "kube-public", "kube-node-lease", "default"}
DNS1123 = re.compile(r"^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$")
PROFILE = re.compile(r"^([a-z0-9][a-z0-9-]{0,62}|/[A-Za-z0-9_./-]+\.ya?ml)$")
# Thư mục có nội dung phụ thuộc target. aiops-db, boutique, chaos-examples: Makefile apply thẳng từ nguồn.
DIRS = ("manifests/namespaces", "manifests/rbac", "manifests/monitoring", "manifests/aiops")
CHAOS_RBAC = {"aiops-chaos-injector"}


class Params:
    def __init__(self, env: dict[str, str]):
        self.ns = env.get("APP_NAMESPACE") or SOURCE_NS
        self.with_boutique = _flag(env, "WITH_BOUTIQUE")
        self.with_chaos = _flag(env, "WITH_CHAOS")
        self.profile = env.get("APP_PROFILE") or ("online-boutique" if self.with_boutique else "generic")
        self.expose = env.get("EXPOSE") or "nodeport"
        self.image_tag = env.get("AIOPS_IMAGE_TAG") or ""
        self.app_env = env.get("AIOPS_APP_ENV") or ""
        if not DNS1123.match(self.ns) or self.ns in RESERVED_NS:
            raise SystemExit(f"APP_NAMESPACE không hợp lệ: {self.ns!r} (DNS-1123, không phải namespace hệ thống/của stack)")
        if self.with_boutique and self.ns != SOURCE_NS:
            raise SystemExit("WITH_BOUTIQUE=1 chỉ đi với APP_NAMESPACE=boutique (Online Boutique dựng vào boutique)")
        if not PROFILE.match(self.profile) or ".." in self.profile:
            raise SystemExit(f"APP_PROFILE không hợp lệ: {self.profile!r} (tên profile hoặc đường dẫn .yaml tuyệt đối)")
        if self.expose not in ("nodeport", "clusterip"):
            raise SystemExit(f"EXPOSE phải là nodeport | clusterip, nhận {self.expose!r}")
        if self.image_tag and not re.match(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$", self.image_tag):
            raise SystemExit(f"AIOPS_IMAGE_TAG không hợp lệ: {self.image_tag!r}")


def _flag(env: dict[str, str], name: str) -> bool:
    v = env.get(name) or "1"
    if v not in ("0", "1"):
        raise SystemExit(f"{name} phải là 0 | 1, nhận {v!r}")
    return v == "1"


def _strings(node, fn):
    """Áp fn lên mọi chuỗi lá (PromQL trong PrometheusRule, ...)."""
    if isinstance(node, dict):
        return {k: _strings(v, fn) for k, v in node.items()}
    if isinstance(node, list):
        return [_strings(v, fn) for v in node]
    if isinstance(node, str):
        return fn(node)
    return node


def _containers(doc: dict) -> list[dict]:
    spec = ((doc.get("spec") or {}).get("template") or {}).get("spec") or {}
    return list(spec.get("initContainers") or []) + list(spec.get("containers") or [])


def transform(doc: dict, p: Params) -> dict | None:
    """Trả về doc đã biến đổi, hoặc None để bỏ doc."""
    kind, meta = doc.get("kind"), doc.get("metadata") or {}

    if kind == "Namespace" and meta.get("name") == SOURCE_NS and not p.with_boutique:
        return None  # namespace của khách: không quản lý (không tạo, không gắn nhãn, không xoá)
    if kind == "Namespace" and meta.get("name") == "chaos-mesh" and not p.with_chaos:
        return None
    if kind in ("Role", "RoleBinding") and meta.get("name") in CHAOS_RBAC and not p.with_chaos:
        return None
    if p.expose == "clusterip" and kind == "Service" and meta.get("name") == "jaeger-ui":
        return None  # Service này chỉ để mở NodePort cho Jaeger UI

    if p.ns != SOURCE_NS:
        if meta.get("namespace") == SOURCE_NS:
            meta["namespace"] = p.ns
        doc = _strings(doc, lambda s: s.replace(f'namespace="{SOURCE_NS}"', f'namespace="{p.ns}"'))

    if kind == "Service" and p.expose == "clusterip" and (doc.get("spec") or {}).get("type") == "NodePort":
        doc["spec"]["type"] = "ClusterIP"
        for port in doc["spec"].get("ports") or []:
            port.pop("nodePort", None)

    if kind == "Deployment" and (doc.get("metadata") or {}).get("namespace") == "aiops":
        for c in _containers(doc):
            if p.image_tag and isinstance(c.get("image"), str) and "/aiops-" in c["image"]:
                c["image"] = c["image"].rsplit(":", 1)[0] + ":" + p.image_tag
            for e in c.get("env") or []:
                name = e.get("name")
                if name == "BOUTIQUE_NAMESPACE":
                    e["value"] = p.ns
                elif name == "APP_PROFILE":
                    e["value"] = p.profile
                elif name == "APP_VERSION" and p.image_tag:
                    e["value"] = p.image_tag
                elif name == "APP_ENV" and p.app_env:
                    e["value"] = p.app_env
                elif name == "CHAOS_MODE" and not p.with_chaos:
                    e["value"] = "fake"
    return doc


def render_file(src: Path, p: Params) -> list[dict]:
    docs = [d for d in yaml.safe_load_all(src.read_text()) if d]
    return [d for d in (transform(d, p) for d in docs) if d is not None]


def render(out: Path, env: dict[str, str]) -> None:
    p = Params(env)
    for rel in DIRS:
        # Chỉ dọn file *.yaml do chính script này sinh (dòng đầu GENERATED), không xoá cây thư mục.
        for old in (out / rel).glob("*.yaml"):
            if old.read_text().startswith(("# GENERATED by infra/scripts/render.py", "# (target này bỏ")):
                old.unlink()
        for src in sorted((INFRA / rel).glob("*.yaml")):
            docs = render_file(src, p)
            dst = out / rel / src.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(
                f"# GENERATED by infra/scripts/render.py từ {rel}/{src.name} — KHÔNG sửa, sửa file nguồn.\n"
                + yaml.safe_dump_all(docs, sort_keys=False, allow_unicode=True, width=10_000)
                if docs else "# (target này bỏ hết object của file nguồn)\n"
            )
    print(f"rendered -> {out}  (APP_NAMESPACE={p.ns} WITH_BOUTIQUE={int(p.with_boutique)} "
          f"APP_PROFILE={p.profile} WITH_CHAOS={int(p.with_chaos)} EXPOSE={p.expose} AIOPS_IMAGE_TAG={p.image_tag or '-'} AIOPS_APP_ENV={p.app_env or '-'})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    render(Path(sys.argv[1]), dict(os.environ))
