"""G3-09: manifest Postgres (infra/manifests/aiops-db/) khớp với backend, CD và môi trường local / CI."""

import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
DB_DIR = ROOT / "infra/manifests/aiops-db"


def _docs(path: Path) -> list[dict]:
    return [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]


def _find(docs: list[dict], kind: str, name: str) -> dict:
    return next(d for d in docs if d["kind"] == kind and d["metadata"]["name"] == name)


DB_DOCS = [d for p in sorted(DB_DIR.glob("*.yaml")) for d in _docs(p)]
BACKEND = _find(_docs(ROOT / "infra/manifests/aiops/backend.yaml"), "Deployment", "aiops-backend")


def test_postgres_service_is_internal_only():
    svc = _find(DB_DOCS, "Service", "aiops-postgres")
    assert svc["spec"].get("type", "ClusterIP") == "ClusterIP"
    assert all("nodePort" not in p for p in svc["spec"]["ports"])


def test_networkpolicy_admits_backend_and_backup_only_by_label():
    np = _find(DB_DOCS, "NetworkPolicy", "aiops-postgres")
    assert np["spec"]["podSelector"]["matchLabels"] == {"app": "aiops-postgres"}
    assert np["spec"]["policyTypes"] == ["Ingress"]
    (rule,) = np["spec"]["ingress"]
    (peer,) = rule["from"]
    assert set(peer) == {"podSelector"}  # không namespaceSelector / ipBlock
    allowed = peer["podSelector"]["matchLabels"]
    assert rule["ports"] == [{"protocol": "TCP", "port": 5432}]

    def admitted(labels: dict) -> bool:
        return all(labels.get(k) == v for k, v in allowed.items())

    assert admitted(BACKEND["spec"]["template"]["metadata"]["labels"])
    backup = _find(DB_DOCS, "CronJob", "aiops-postgres-backup")
    assert admitted(backup["spec"]["jobTemplate"]["spec"]["template"]["metadata"]["labels"])
    web = _find(_docs(ROOT / "infra/manifests/aiops/web.yaml"), "Deployment", "aiops-web")
    assert not admitted(web["spec"]["template"]["metadata"]["labels"])


def test_backend_loads_runtime_secret_only():
    container = BACKEND["spec"]["template"]["spec"]["containers"][0]
    refs = [e["secretRef"]["name"] for e in container["envFrom"] if "secretRef" in e]
    assert "aiops-db" in refs
    assert "aiops-db-app" not in refs and "aiops-postgres" not in refs
    # container backend không có secretKeyRef / volume nào trỏ tới secret của owner/superuser
    key_refs = {e["valueFrom"]["secretKeyRef"]["name"] for e in container.get("env", []) if "valueFrom" in e}
    assert not key_refs & {"aiops-db-app", "aiops-postgres"}
    vols = {v.get("secret", {}).get("secretName") for v in BACKEND["spec"]["template"]["spec"]["volumes"]}
    assert not vols & {"aiops-db-app", "aiops-postgres"}


def test_backend_runs_migration_in_init_container():
    """Migration tự chạy mỗi lần CD deploy: init container cùng image, chỉ nó có Secret aiops-db-app."""
    spec = BACKEND["spec"]["template"]["spec"]
    init, _ingest = spec["initContainers"]
    assert init["command"] == ["python", "scripts/migrate_db.py"]
    assert init["image"] == spec["containers"][0]["image"]  # deploy.yml thay tag cho cả hai dòng image
    assert init["env"][0] == {
        "name": "DATABASE_URL_APP",
        "valueFrom": {"secretKeyRef": {"name": "aiops-db-app", "key": "DATABASE_URL"}},
    }
    assert "envFrom" not in init
    # không token SA (như Job migration): thư mục token bị che bằng emptyDir, không mount kubeconfig của SA ghi
    mounts = {m["mountPath"]: m["name"] for m in init["volumeMounts"]}
    assert set(mounts) == {"/var/run/secrets/kubernetes.io/serviceaccount"}
    vol = next(v for v in spec["volumes"] if v["name"] == mounts["/var/run/secrets/kubernetes.io/serviceaccount"])
    assert "emptyDir" in vol
    assert all(m["name"] != vol["name"] for m in spec["containers"][0]["volumeMounts"])
    sc = init["securityContext"]
    assert sc["readOnlyRootFilesystem"] is True and sc["allowPrivilegeEscalation"] is False
    deploy = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
    pattern = re.search(r's\|(image: ghcr\.io/\.\*/aiops-\$\{app\}:\.\*)\|', deploy).group(1)
    regex = pattern.replace("${app}", "backend")
    lines = (ROOT / "infra/manifests/aiops/backend.yaml").read_text(encoding="utf-8").splitlines()
    assert sum(bool(re.search(regex, line)) for line in lines) == 3  # migrate, ingest-knowledge, backend


@pytest.mark.parametrize(
    ("tag", "policy"),
    [
        ("v2.18.2", "IfNotPresent"),
        ("sha-" + "a" * 40, "IfNotPresent"),
        ("develop", "Always"),
        ("main", "Always"),
    ],
)
def test_deploy_pull_policy_follows_tag(tag, policy):
    """Sự cố production 14/12: reboot lúc GHCR timeout, imagePullPolicy Always làm pod không lên dù image đã có sẵn.

    Chạy đúng đoạn shell của bước Deploy (kubectl giả in lại manifest)."""
    deploy = yaml.safe_load((ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8"))
    step = next(s for s in deploy["jobs"]["deploy"]["steps"] if s.get("name") == "Deploy")
    script = step["run"].replace("${{ inputs.environment }}", "testing")
    out = subprocess.run(
        ["bash", "-c", 'kubectl() { if [ "$1" = apply ]; then cat; echo; echo ---; fi; }\n' + script],
        cwd=ROOT,
        env={"PATH": os.environ["PATH"], "TAG": tag, "ENVIRONMENT": "testing", "GITHUB_REPOSITORY": "Org/Repo"},
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    containers = [
        c
        for doc in yaml.safe_load_all(out.split("\n", 1)[1])
        if doc and doc["kind"] == "Deployment"
        for key in ("initContainers", "containers")
        for c in doc["spec"]["template"]["spec"].get(key, [])
    ]
    assert len(containers) == 4  # migrate, ingest-knowledge, backend, web
    assert {c["imagePullPolicy"] for c in containers} == {policy}
    assert all(c["image"].endswith(f":{tag}") for c in containers)


def test_backend_ingests_knowledge_after_migration():
    """G4-06: init container thứ hai nạp runbook bằng aiops_app, sau migrate, không token SA, không chặn deploy khi
    OpenAI lỗi; container backend vẫn không thấy Secret của owner."""
    spec = BACKEND["spec"]["template"]["spec"]
    migrate, ingest = spec["initContainers"]
    assert migrate["name"] == "migrate" and ingest["name"] == "ingest-knowledge"
    assert ingest["command"] == ["python", "scripts/ingest_knowledge.py", "--non-fatal-embedding"]
    assert ingest["image"] == spec["containers"][0]["image"]
    assert ingest["env"][0] == migrate["env"][0]  # DATABASE_URL_APP từ aiops-db-app
    assert [e["secretRef"]["name"] for e in ingest["envFrom"]] == ["aiops-llm"]
    assert [m["mountPath"] for m in ingest["volumeMounts"]] == ["/var/run/secrets/kubernetes.io/serviceaccount"]
    assert ingest["securityContext"]["readOnlyRootFilesystem"] is True


def test_image_ships_runbooks():
    """.dockerignore bỏ *.md nhưng phải giữ runbook cho init container ingest-knowledge."""
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "*.md" in ignore and "!knowledge/runbooks/*.md" in ignore
    assert ignore.index("!knowledge/runbooks/*.md") > ignore.index("*.md")


def test_postgres_pod_has_no_sa_token_and_runs_non_root():
    sts = _find(DB_DOCS, "StatefulSet", "aiops-postgres")
    spec = sts["spec"]["template"]["spec"]
    assert spec["automountServiceAccountToken"] is False
    assert spec["securityContext"]["runAsNonRoot"] is True
    assert spec["containers"][0]["securityContext"]["readOnlyRootFilesystem"] is True


def test_same_pgvector_image_everywhere():
    sts = _find(DB_DOCS, "StatefulSet", "aiops-postgres")
    image = sts["spec"]["template"]["spec"]["containers"][0]["image"]
    assert re.fullmatch(r"pgvector/pgvector:\d+\.\d+\.\d+-pg16", image)
    for path in ("infra/manifests/aiops-db/backup.yaml", "docker-compose.yml", ".github/workflows/ci.yml"):
        found = set(re.findall(r"pgvector/pgvector:[\w.-]+", (ROOT / path).read_text(encoding="utf-8")))
        assert found == {image}, f"{path}: {found} khác {image}"


def test_cd_cannot_manage_postgres():
    """Postgres không đi qua CD: aiops-deployer không có quyền StatefulSet / NetworkPolicy / PVC / CronJob."""
    role = _find(_docs(ROOT / "infra/manifests/rbac/deployer.yaml"), "Role", "aiops-deployer")
    resources = {r for rule in role["rules"] for r in rule["resources"]}
    assert not resources & {"statefulsets", "networkpolicies", "persistentvolumeclaims", "cronjobs", "secrets"}
    # deploy.yml chỉ áp manifests/aiops/{backend,web}.yaml
    deploy = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
    assert "manifests/aiops-db" not in deploy


def test_only_optional_secrets_are_langfuse_turnstile_notify_changes():
    """G3-10: testing không có key Langfuse → Secret aiops-langfuse tuỳ chọn. G5-25: aiops-turnstile chỉ có trên
    production (không có = Turnstile tắt). G5-01: thông báo Slack tuỳ chọn (aiops-notify, thiếu thì tắt).
    G5-26.1: token webhook sổ thay đổi tuỳ chọn (aiops-changes, thiếu thì webhook từ chối mọi request).
    Các Secret khác vẫn bắt buộc."""
    env_from = BACKEND["spec"]["template"]["spec"]["containers"][0]["envFrom"]
    optional = {e["secretRef"]["name"] for e in env_from if "secretRef" in e and e["secretRef"].get("optional")}
    assert optional == {"aiops-langfuse", "aiops-turnstile", "aiops-notify", "aiops-changes"}


def test_public_configmap_is_optional_and_holds_no_secret():
    """G4-25: ConfigMap aiops-public (chỉ production) tuỳ chọn; chỉ chứa biến cookie / host, không bí mật.

    G5-25: thêm site key Turnstile (khoá công khai) + hostname; TURNSTILE_SECRET_KEY không bao giờ nằm ở đây.
    """
    env_from = BACKEND["spec"]["template"]["spec"]["containers"][0]["envFrom"]
    cms = [e["configMapRef"] for e in env_from if "configMapRef" in e]
    assert cms == [{"name": "aiops-public", "optional": True}, {"name": "aiops-demo", "optional": True}]
    for env_file in (ROOT / "infra/public").glob("*/backend.env"):
        keys = {ln.split("=", 1)[0] for ln in env_file.read_text().splitlines() if ln and not ln.startswith("#")}
        assert keys <= {
            "SESSION_COOKIE_DOMAIN", "SESSION_COOKIE_SECURE", "SESSION_REDIRECT_HOSTS",
            "TURNSTILE_SITE_KEY", "TURNSTILE_HOSTNAMES",
        }, env_file


def test_migration_job_uses_owner_secret_without_serviceaccount_token():
    job = _docs(ROOT / "infra/jobs/aiops-db-migrate.yaml")[0]
    template = job["spec"]["template"]
    spec = template["spec"]
    assert template["metadata"]["labels"]["aiops.io/db-client"] == "true"
    assert spec["automountServiceAccountToken"] is False
    assert spec["securityContext"]["runAsNonRoot"] is True
    container = spec["containers"][0]
    assert container["command"] == ["python", "scripts/migrate_db.py"]
    assert container["env"][0] == {
        "name": "DATABASE_URL_APP",
        "valueFrom": {"secretKeyRef": {"name": "aiops-db-app", "key": "DATABASE_URL"}},
    }
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
