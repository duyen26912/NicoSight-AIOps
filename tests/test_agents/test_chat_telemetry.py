"""G5-07: tool chat chỉ đọc — incident / alert / post-mortem, PromQL, log (che dữ liệu nhạy cảm), K8s events, deployment.

Datasource, service và client K8s đều giả: không gọi cluster hay Prometheus thật.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj

import pytest

from src.agents.tools import chat_tools as ct
from src.agents.tools.chat_telemetry import redact_sensitive
from src.config import Settings
from src.datasources.base import LogLine
from src.hitl.audit import AuditLog
from src.hitl.executor import FakeExecutor
from src.hitl.proposals import ProposalService, _IncidentServiceGateway
from src.models.incident import Alert
from src.services.incident_service import IncidentService
from src.services.postmortem import MemoryStore, PostMortemService
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource

NOW = FakeDataSource().window().end
CARD_LOG = ('{"severity":"info","message":"payment request received","request":{"amount":{"units":12},'
            '"credit_card":{"credit_card_number":"4432-8015-6152-0454","credit_card_cvv":672,'
            '"credit_card_expiration_year":2030,"credit_card_expiration_month":1}},"email":"someone@example.com"}')


class PromDS(FakeDataSource):
    def __init__(self, result=None, logs=None):
        super().__init__()
        self.result = result if result is not None else []
        self.log_lines = logs or []

    def query(self, promql, at):
        self.calls.append(("query", (promql, at)))
        return self.result

    def query_range(self, promql, window, step=None):
        self.calls.append(("query_range", (promql, window, step)))
        return self.result

    def logs(self, service, window, limit=200):
        self.calls.append(("logs", (service, window, limit)))
        return self.log_lines


class FakeK8s:
    def __init__(self, events=(), deployment=None):
        self.events, self.deployment, self.calls = list(events), deployment, []

    def list_namespaced_event(self, namespace):
        self.calls.append(("events", namespace))
        return Obj(items=self.events)

    def read_namespaced_deployment(self, name, namespace):
        self.calls.append(("deployment", name, namespace))
        return self.deployment


def event(name, reason, minutes_ago, type_="Warning", kind="Pod", message="m"):
    return Obj(involved_object=Obj(kind=kind, name=name), reason=reason, type=type_, count=2, message=message,
              last_timestamp=NOW - timedelta(minutes=minutes_ago), event_time=None, first_timestamp=None,
              metadata=Obj(creation_timestamp=None))


class World:
    def __init__(self, ds=None, k8s=None):
        self.ds = ds or PromDS()
        self.k8s = k8s or FakeK8s()
        self.audit = AuditLog()
        self.incidents = IncidentService()
        self.proposals = ProposalService(audit=self.audit, executor=FakeExecutor(),
                                         incidents=_IncidentServiceGateway(self.incidents), runner=lambda fn: fn())
        self.pm = PostMortemService(self.incidents, self.proposals, self.audit, memory=MemoryStore())
        self.ctx = ct.ChatContext(
            settings=Settings(_env_file=None, rag_enabled=False), datasource_factory=lambda: self.ds,
            clock=lambda: NOW, incidents_factory=lambda: self.incidents, proposals_factory=lambda: self.proposals,
            postmortems_factory=lambda: self.pm, k8s_factory=lambda: (self.k8s, self.k8s))

    def run(self, name, **args):
        return ct.run_chat_tool(self.ctx, name, args)

    def alert(self, key, service=ROOT_CAUSE, **kw):
        return self.incidents.ingest(Alert(source="alertmanager", dedup_key=key, name="HighErrorRate",
                                           service=service, severity="critical", **kw))


def test_new_tools_are_registered_read_only():
    for name in ("list_incidents", "get_incident", "list_active_alerts", "get_postmortem", "query_promql",
                 "fetch_logs", "get_k8s_events", "get_deployment", "get_diagnosis_trace", "find_similar_incidents"):
        assert name in ct.CHAT_TOOLS
    assert "kubectl" not in " ".join(ct.CHAT_TOOLS)


# ---------------- AIOps ----------------
def test_incident_tools_read_backend_state():
    w = World()
    inc = w.alert("fp1", summary="Lỗi 5xx tăng").incident.id
    res = w.run("list_incidents", status="new")
    assert res.ok and inc in res.content and "chưa có kết luận" in res.content
    assert "Không có incident" in w.run("list_incidents", status="resolved").content
    detail = w.run("get_incident", incident_id=inc)
    assert detail.ok and f"/incidents/{inc}" in detail.content and "Lỗi 5xx tăng" in detail.content
    assert "Chẩn đoán: chưa có kết quả" in detail.content and "Đề xuất: không có" in detail.content
    alerts = w.run("list_active_alerts")
    assert alerts.ok and "HighErrorRate" in alerts.content and inc in alerts.content


def test_get_incident_explains_proposal():
    """G5-33: chat biết VÌ SAO có đề xuất (lý do agent ghi) + dry-run / hoàn tác, không phải tự suy từ root cause."""
    from src.models.proposal import ProposalCreate

    w = World()
    inc = w.alert("fp1", summary="Lỗi 5xx tăng").incident.id
    w.proposals.create(inc, ProposalCreate(action="rollout_restart", target=ROOT_CAUSE), "agent",
                       rationale="Restart giải phóng bộ nhớ trong lúc tìm nguyên nhân rò rỉ")
    detail = w.run("get_incident", incident_id=inc).content
    assert f"rollout_restart {ROOT_CAUSE}: draft" in detail
    assert "NicoSight (agent) tạo từ kết luận chẩn đoán" in detail
    assert "lý do: Restart giải phóng bộ nhớ trong lúc tìm nguyên nhân rò rỉ" in detail
    assert "dry-run đạt" in detail and "hoàn tác:" in detail


@pytest.mark.parametrize("incident_id, msg", [("inc-khongco", "không có incident"), ("../etc/passwd", "sai dạng"),
                                              ("inc-'; DROP TABLE", "sai dạng")])
def test_get_incident_bad_ids(incident_id, msg):
    res = World().run("get_incident", incident_id=incident_id)
    assert not res.ok and res.error == "bad_args" and msg in res.content


def test_postmortem_tool_only_for_ended_incidents():
    w = World()
    inc = w.alert("fp1").incident.id
    assert "chỉ có post-mortem khi đã kết thúc" in w.run("get_postmortem", incident_id=inc).content
    w.incidents.ingest(Alert(source="alertmanager", dedup_key="fp1", name="HighErrorRate", service=ROOT_CAUSE,
                             status="resolved"), action="resolve")
    res = w.run("get_postmortem", incident_id=inc)
    assert res.ok and "bản nháp tự sinh" in res.content and "## Timeline" in res.content


# ---------------- PromQL ----------------
def test_promql_instant_and_range_are_summarized():
    series = [{"metric": {"__name__": "up", "job": f"j{i}"}, "values": [[NOW.timestamp() - 60, "1"],
                                                                        [NOW.timestamp(), "3"]]} for i in range(25)]
    w = World(PromDS(series))
    res = w.run("query_promql", query='up{namespace="boutique"}', minutes=30)
    assert res.ok and "25 series, hiện 20 đầu" in res.content and "min 1, max 3" in res.content
    kind, (q, window, step) = w.ds.calls[-1]
    assert kind == "query_range" and window.duration == timedelta(minutes=30) and step >= 15
    w.ds.result = [{"metric": {"job": "a"}, "value": [NOW.timestamp(), "0.25"]}]
    res = w.run("query_promql", query="sum(rate(x[1m]))")
    assert res.ok and "instant" in res.content and "0.25" in res.content and w.ds.calls[-1][0] == "query"


@pytest.mark.parametrize("args, msg", [
    ({"query": "x" * 501}, "tối đa 500"),
    ({"query": "up", "minutes": 361}, "phải trong"),
    ({"query": "up", "minutes": 10, "step": 5}, "phải trong"),
    ({"query": "   "}, "rỗng"),
])
def test_promql_limits(args, msg):
    w = World()
    res = w.run("query_promql", **args)
    assert not res.ok and res.error == "bad_args" and msg in res.content
    assert not any(c[0].startswith("query") for c in w.ds.calls)


# ---------------- log ----------------
def test_logs_are_redacted_filtered_and_limited():
    lines = [LogLine(ROOT_CAUSE, f"{ROOT_CAUSE}-abc", CARD_LOG),
             LogLine(ROOT_CAUSE, f"{ROOT_CAUSE}-abc", "error: connection refused"),
             LogLine(ROOT_CAUSE, f"{ROOT_CAUSE}-old", "OOM soon", previous=True)]
    w = World(PromDS(logs=lines))
    res = w.run("fetch_logs", service=ROOT_CAUSE, minutes=10)
    assert res.ok and "4432" not in res.content and "672" not in res.content and "someone@example.com" not in res.content
    assert "2 dòng log" in res.content and "INFO payment request received" in res.content
    _, (svc, window, _limit) = w.ds.calls[-1]
    assert svc == ROOT_CAUSE and window.duration == timedelta(minutes=10)
    assert "1 dòng" in w.run("fetch_logs", service=ROOT_CAUSE, contains="REFUSED").content
    prev = w.run("fetch_logs", service=ROOT_CAUSE, container="previous")
    assert "OOM soon" in prev.content and "trước khi restart" in prev.content
    assert w.run("fetch_logs", service=ROOT_CAUSE, minutes=61).error == "bad_args"
    assert w.run("fetch_logs", service="kube-apiserver").error == "bad_args"


@pytest.mark.parametrize("raw, leaked", [
    ("card 4111 1111 1111 1111 ok", "4111 1111"),
    ("Authorization: Bearer abcdefghijklmnop1234", "abcdefghijklmnop"),
    ('{"password": "hunter22"}', "hunter22"),
    ("token=eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.sig", "eyJzdWIi"),
    ("key sk-abcdefghijklmnopqrstuv", "sk-abcdefghijklmnop"),
    ("mail a.b+c@shop.example.com", "a.b+c@"),
])
def test_redaction(raw, leaked):
    assert leaked not in redact_sensitive(raw)


def test_redaction_keeps_normal_log_lines():
    line = "2026-12-01T07:55:12.123456789Z severity=error msg=failed to charge order 42 after 3 retries in 250ms"
    assert redact_sensitive(line) == line


# ---------------- K8s ----------------
def test_events_filtered_by_service_time_and_type():
    k8s = FakeK8s([event(f"{ROOT_CAUSE}-7c9d-x2k9p", "OOMKilling", 5),
                   event(ROOT_CAUSE, "ScalingReplicaSet", 10, "Normal", "Deployment"),
                   event("frontend-abc12-zz", "BackOff", 3),
                   event(f"{ROOT_CAUSE}-7c9d-old", "Killing", 200)])
    w = World(k8s=k8s)
    res = w.run("get_k8s_events", service=ROOT_CAUSE, minutes=60)
    assert res.ok and "OOMKilling" in res.content and "ScalingReplicaSet" in res.content
    assert "BackOff" not in res.content and f"{ROOT_CAUSE}-7c9d-old" not in res.content  # service khác / quá cũ
    assert k8s.calls == [("events", "boutique")]  # namespace cố định theo app profile
    assert "ScalingReplicaSet" not in w.run("get_k8s_events", type="Warning").content


def test_deployment_hides_env_and_reports_resources():
    container = Obj(name="server", image="gcr.io/x/cartservice:v0.10.7",
                   resources=Obj(requests={"cpu": "200m", "memory": "64Mi"}, limits={"memory": "128Mi"}),
                   env=[Obj(name="REDIS_ADDR", value="redis-cart:6379"), Obj(name="DB_PASSWORD", value="hunter22")])
    dep = Obj(metadata=Obj(annotations={"deployment.kubernetes.io/revision": "3"}),
             spec=Obj(replicas=2, strategy=Obj(type="RollingUpdate"),
                     template=Obj(metadata=Obj(annotations={"kubectl.kubernetes.io/restartedAt": "2026-12-01T07:00:00Z"}),
                                 spec=Obj(containers=[container]))),
             status=Obj(ready_replicas=1, available_replicas=1, updated_replicas=2,
                       conditions=[Obj(type="Available", status="False", reason="MinimumReplicasUnavailable",
                                      last_update_time=datetime(2026, 12, 1, 7, 1, tzinfo=UTC), message="x")]))
    w = World(k8s=FakeK8s(deployment=dep))
    res = w.run("get_deployment", service=ROOT_CAUSE)
    assert res.ok and "replicas mong muốn 2, ready 1" in res.content and "limits memory=128Mi" in res.content
    assert "revision 3" in res.content and "2026-12-01T07:00:00Z" in res.content
    assert "hunter22" not in res.content and "REDIS_ADDR" not in res.content
    assert w.k8s.calls == [("deployment", ROOT_CAUSE, "boutique")]


# ---------------- G5-09: chất lượng ----------------
def test_list_incidents_open_filter_in_one_call():
    w = World()
    a = w.alert("fp1").incident.id
    w.incidents.ingest(Alert(source="alertmanager", dedup_key="fp1", name="HighErrorRate", service=ROOT_CAUSE,
                             status="resolved"), action="resolve")
    b = w.alert("fp2", service="frontend").incident.id
    res = w.run("list_incidents", status="open")
    assert res.ok and b in res.content and a not in res.content
    assert a in w.run("list_incidents", status="resolved").content


def test_promql_description_names_real_labels():
    desc = ct.CHAT_TOOLS["query_promql"].description
    for needle in ("aiops:service_request_rate:1m", "`service`", "`client`, `server`", "`service_name`",
                   "KHÔNG có nhãn `namespace`", "container_memory_working_set_bytes"):
        assert needle in desc


def test_json_logs_are_compacted_and_newest_kept_within_budget():
    from src.agents.tools.chat_telemetry import LOG_BUDGET, compact_log_line

    big = ('2026-12-01T08:30:01.123456789Z {"severity":"info","time":"x","message":"Transaction processed: visa '
           'ending 0454","pid":1,"hostname":"paymentservice-abc","name":"paymentservice-charge","request":'
           + '{"a":"' + "y" * 400 + '"}}')
    assert compact_log_line(big) == "08:30:01 INFO Transaction processed: visa ending 0454"
    assert compact_log_line('2026-12-01T08:30:02Z {"level":"error","msg":"charge failed","error":"card 4111 1111 '
                            '1111 1111 declined"}') == "08:30:02 ERROR charge failed error=card [masked-card] declined"
    assert compact_log_line("plain line credit 4111-1111-1111-1111") == "plain line credit [masked-card]"
    lines = [LogLine(ROOT_CAUSE, f"{ROOT_CAUSE}-abc", f"2026-12-01T08:00:{i:02d}Z " + "z" * 300) for i in range(40)]
    w = World(PromDS(logs=lines))
    res = w.run("fetch_logs", service=ROOT_CAUSE, limit=40)
    assert res.ok and "bỏ" in res.content and "dòng cũ hơn" in res.content
    assert "08:00:39" in res.content and "08:00:00" not in res.content  # giữ dòng mới nhất
    assert len(res.content) <= LOG_BUDGET + 300 and "cắt bớt" not in res.content
    real = [LogLine(ROOT_CAUSE, f"{ROOT_CAUSE}-abc", big.replace("08:30:01", f"08:30:{i:02d}")) for i in range(20)]
    short = World(PromDS(logs=real))
    out = short.run("fetch_logs", service=ROOT_CAUSE, limit=20)
    assert out.content.count("\nabc | ") == 20 and "bỏ" not in out.content


# Dòng log thật của paymentservice trên testing (01/12), số thẻ / CVV đã thay bằng số giả.
REAL_CHARGE = ('2026-12-01T15:52:42.960125946+07:00 {"severity":"info","time":1796111562960,"pid":1,'
               '"hostname":"paymentservice-cf7d8c6f4-qqfjq","name":"paymentservice-server","message":"PaymentService#'
               'Charge invoked with request {\\"amount\\":{\\"currency_code\\":\\"USD\\",\\"units\\":\\"12\\"},'
               '\\"credit_card\\":{\\"credit_card_number\\":\\"4432-8015-6152-0454\\",\\"credit_card_cvv\\":672,'
               '\\"credit_card_expiration_year\\":2030,\\"credit_card_expiration_month\\":1}}"}')


def test_real_payment_log_with_offset_timestamp_is_compacted_and_masked():
    from src.agents.tools.chat_telemetry import compact_log_line

    out = compact_log_line(REAL_CHARGE)
    assert out == "15:52:42 INFO PaymentService#Charge invoked with request {…}"
    for leak in ("4432", "8015", "0454", "672", "2030", "hostname", "1796111562960"):
        assert leak not in out, leak
    escaped = 'msg {\\"credit_card_cvv\\":123,\\"password\\":\\"hunter22\\"}'
    red = redact_sensitive(escaped)
    assert "123" not in red and "hunter22" not in red


def test_twenty_real_payment_lines_fit():
    lines = []
    for i in range(10):
        lines.append(LogLine(ROOT_CAUSE, f"{ROOT_CAUSE}-cf7d8c6f4-qqfjq", REAL_CHARGE.replace("15:52:42", f"15:52:{i:02d}")))
        lines.append(LogLine(ROOT_CAUSE, f"{ROOT_CAUSE}-cf7d8c6f4-qqfjq",
                             f'2026-12-01T15:52:{i:02d}.5+07:00 {{"severity":"info","time":1,"pid":1,"name":"x",'
                             f'"message":"Transaction processed: visa ending 7521 Amount: CAD1363.273001315"}}'))
    out = World(PromDS(logs=lines)).run("fetch_logs", service=ROOT_CAUSE, limit=20).content
    assert out.startswith("20 dòng log") and "bỏ" not in out


def test_events_never_show_chaos_mesh():
    """G5-22: chaos không đưa cho agent — event của object chaos-mesh.org bị lọc, hệ quả trên pod vẫn giữ."""
    chaos = event("pod-kill-cart", "Applied", 2, kind="PodChaos")
    chaos.involved_object.api_version = "chaos-mesh.org/v1alpha1"
    k8s = FakeK8s([chaos, event(f"{ROOT_CAUSE}-7c9d-x2k9p", "Killing", 2)])
    res = World(k8s=k8s).run("get_k8s_events", minutes=60)
    assert res.ok and "Killing" in res.content and "PodChaos" not in res.content and "pod-kill" not in res.content
