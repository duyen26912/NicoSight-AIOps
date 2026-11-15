"""Client Kubernetes theo từng ServiceAccount (rca-reader / remediation-executor / chaos-injector).

Module này KHÔNG tự chọn danh tính ghi: nó chỉ dựng client từ một kubeconfig được
truyền vào. Ai giữ kubeconfig nào do luật 3 quy định (tests/test_sa_isolation.py):

- `reader_client()` ở đây: danh tính chỉ đọc, dùng cho mọi chỗ.
- kubeconfig remediation: chỉ `hitl/executor.py` đọc và truyền vào `api_client()`.
- kubeconfig chaos: chỉ `services/chaos.py`.

Không bao giờ rơi về ~/.kube/config (thường là admin): thiếu kubeconfig thì chỉ
dùng được token trong cluster của chính pod, hoặc báo lỗi.
"""

from __future__ import annotations

import os
from functools import lru_cache

from src.config import get_settings


class K8sConfigError(RuntimeError):
    pass


def _in_cluster() -> bool:
    return bool(os.environ.get("KUBERNETES_SERVICE_HOST"))


def api_client(kubeconfig_path: str, *, allow_in_cluster: bool = False):
    """Dựng `kubernetes.client.ApiClient` từ một kubeconfig cụ thể.

    allow_in_cluster: khi kubeconfig rỗng, dùng token của pod. Chỉ bật cho danh tính
    chỉ đọc, vì pod backend chạy bằng SA rca-reader.
    """
    from kubernetes import client, config  # import muộn: test không cần cluster

    if kubeconfig_path:
        if not os.path.isfile(kubeconfig_path):
            raise K8sConfigError(f"Không thấy kubeconfig: {kubeconfig_path}")
        return config.new_client_from_config(config_file=kubeconfig_path)
    if allow_in_cluster and _in_cluster():
        cfg = client.Configuration()
        config.load_incluster_config(client_configuration=cfg)
        return client.ApiClient(cfg)
    raise K8sConfigError("Thiếu kubeconfig cho ServiceAccount này (xem infra: make kubeconfigs)")


@lru_cache
def reader_client():
    """ApiClient của SA rca-reader (chỉ đọc, không đọc secrets)."""
    return api_client(get_settings().kubeconfig_rca_reader, allow_in_cluster=True)


def core_v1(api=None):
    from kubernetes import client

    return client.CoreV1Api(api or reader_client())
