"""MVP-22: ghi lại một lần chẩn đoán rồi phát lại offline cho ra cùng kết quả tầng thống kê."""

from __future__ import annotations

import asyncio
import gzip
import json

import pytest

from src.agents.diagnose import DiagnoseConfig, diagnose
from src.config import get_settings
from src.datasources.base import PodStatus
from src.datasources.recording import RecordedDataSource, RecordingDataSource, save_recording
from src.models.incident import Alert
from tests.fixtures.fake_datasource import ROOT_CAUSE, FakeDataSource


class FakeWithPods(FakeDataSource):
    def pods(self, service: str) -> list[PodStatus]:
        return [PodStatus(service, f"{service}-abc-12345", ready=service != ROOT_CAUSE, restarts=3,
                          last_terminated_reason="OOMKilled" if service == ROOT_CAUSE else None)]

    def resources(self, window, services=None):
        return []


ALERTS = [Alert(source="alertmanager", dedup_key="fp1", name="HighLatency", service="checkoutservice")]


def _record(tmp_path, inner):
    rec = RecordingDataSource(inner)
    window = inner.window()
    rca = asyncio.run(diagnose(rec, incident_id="inc-test", mode="live", window=window, alerts=ALERTS,
                               config=DiagnoseConfig(model="mock")))
    path = save_recording(tmp_path, incident_id="inc-test", window=window, alerts=ALERTS, recorder=rec, rca=rca)
    return rec, rca, path


def test_recording_passes_results_through_and_records_calls(tmp_path):
    inner = FakeDataSource()
    rec, rca, path = _record(tmp_path, inner)
    assert rca.top5 and rca.top5[0].service == ROOT_CAUSE
    assert {c["method"] for c in rec.calls.values()} >= {"metrics", "topology"}
    assert path.name == "inc-test.json.gz" and path.exists()
    with gzip.open(path, "rt", encoding="utf-8") as f:
        doc = json.load(f)
    assert doc["incident_id"] == "inc-test" and doc["rca"]["incident_id"] == "inc-test"
    assert doc["alerts"][0]["dedup_key"] == "fp1"


def test_replay_reproduces_top5_without_touching_inner(tmp_path):
    _, live_rca, path = _record(tmp_path, FakeDataSource())
    ds = RecordedDataSource.load(path)
    replay = asyncio.run(diagnose(ds, incident_id=ds.incident_id, mode="live", window=ds.window(),
                                  alerts=ds.alerts, config=DiagnoseConfig(model="mock")))
    assert [s.service for s in replay.top5] == [s.service for s in live_rca.top5]
    assert [s.score for s in replay.top5] == pytest.approx([s.score for s in live_rca.top5])
    assert ds.misses == [] and ds.hits > 0
    assert ds.recorded_rca.top5 == live_rca.top5


def test_unrecorded_call_returns_empty_and_counts_miss(tmp_path):
    _, _, path = _record(tmp_path, FakeDataSource())
    ds = RecordedDataSource.load(path)
    assert ds.logs("adservice", ds.window(), limit=7) == []
    assert len(ds.misses) == 1 and ds.misses[0].startswith("logs:")


def test_optional_capabilities_follow_inner(tmp_path):
    # Không có pods/resources ở datasource gốc → recorder và replay cũng không lộ ra.
    rec = RecordingDataSource(FakeDataSource())
    assert getattr(rec, "pods", None) is None and getattr(rec, "resources", None) is None

    inner = FakeWithPods()
    rec = RecordingDataSource(inner)
    pods = rec.pods(ROOT_CAUSE)
    path = save_recording(tmp_path, incident_id="inc-p", window=inner.window(), alerts=[], recorder=rec)
    ds = RecordedDataSource.load(path)
    assert ds.pods(ROOT_CAUSE) == pods
    assert ds.pods(ROOT_CAUSE)[0].last_terminated_reason == "OOMKilled"


def test_services_order_does_not_change_key(tmp_path):
    inner = FakeDataSource()
    rec = RecordingDataSource(inner)
    w = inner.window()
    rec.metrics(w, ["paymentservice", "frontend"])
    path = save_recording(tmp_path, incident_id="inc-o", window=w, alerts=[], recorder=rec)
    ds = RecordedDataSource.load(path)
    assert ds.metrics(w, ["frontend", "paymentservice"]) and not ds.misses


def test_rejects_unknown_version(tmp_path):
    with pytest.raises(ValueError):
        RecordedDataSource({"version": 999})


def test_pipeline_saves_recording_when_enabled(tmp_path, monkeypatch):
    from tests.test_services.test_diagnosis_pipeline import Env, uncertain

    monkeypatch.setenv("RECORDINGS_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        env = Env(uncertain)
        seen = []
        orig = env.pipeline._diagnose

        def spy(ds, **kw):
            seen.append(ds)
            ds.window()  # FakeDS của test pipeline chỉ có window(); recorder vẫn phải chạy được
            return orig(ds, **kw)

        env.pipeline._diagnose = spy
        inc_id = env.open()
        env.pipeline.on_incident_created(inc_id)
        assert isinstance(seen[0], RecordingDataSource)
        assert (tmp_path / f"{inc_id}.json.gz").exists()
    finally:
        monkeypatch.delenv("RECORDINGS_DIR")
        get_settings.cache_clear()


def test_pipeline_does_not_record_by_default(tmp_path, monkeypatch):
    from tests.test_services.test_diagnosis_pipeline import Env, uncertain

    monkeypatch.delenv("RECORDINGS_DIR", raising=False)
    get_settings.cache_clear()
    env = Env(uncertain)
    seen = []
    orig = env.pipeline._diagnose
    env.pipeline._diagnose = lambda ds, **kw: (seen.append(ds), orig(ds, **kw))[1]
    env.pipeline.on_incident_created(env.open())
    assert not isinstance(seen[0], RecordingDataSource)


def test_regress_script_scores_recordings(tmp_path):
    import importlib.util

    from tests.fixtures.fake_datasource import FAULT_TYPE

    _record(tmp_path, FakeDataSource())
    labels = tmp_path / "labels.yaml"
    labels.write_text(f"inc-test: {{service: {ROOT_CAUSE}, fault_type: {FAULT_TYPE}}}\n", encoding="utf-8")
    out = tmp_path / "out.json"
    spec = importlib.util.spec_from_file_location("regress", "eval/live/regress.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    code = asyncio.run(mod.main([str(tmp_path), "--mock", "--labels", str(labels), "--out", str(out)]))
    assert code == 0
    summary = json.loads(out.read_text(encoding="utf-8"))["summary"]
    assert summary["n_recordings"] == 1 and summary["top5_mismatch"] == []
    assert summary["baro.ac1_service"] == 1.0 and summary["rca.ac1_service"] == 0.0  # mock luôn uncertain


def test_pod_timestamps_roundtrip_and_old_recordings_load(tmp_path):
    from datetime import UTC, datetime

    t = datetime(2026, 11, 18, 7, 48, 30, tzinfo=UTC)

    class Inner(FakeDataSource):
        def pods(self, service):
            return [PodStatus(service, "p-abc-12345", ready=True, restarts=1, last_terminated_reason="OOMKilled",
                              created_at=t, started_at=t, last_terminated_at=t)]

    inner = Inner()
    rec = RecordingDataSource(inner)
    rec.pods("paymentservice")
    path = save_recording(tmp_path, incident_id="inc-t", window=inner.window(), alerts=[], recorder=rec)
    (p,) = RecordedDataSource.load(path).pods("paymentservice")
    assert p.last_terminated_at == t and p.created_at == t

    # recording trước MVP-27: không có các trường thời gian → None
    with gzip.open(path, "rt", encoding="utf-8") as f:
        doc = json.load(f)
    for c in doc["calls"]:
        for item in c["result"]:
            for k in ("created_at", "started_at", "last_terminated_at"):
                item.pop(k, None)
    (old,) = RecordedDataSource(doc).pods("paymentservice")
    assert old.created_at is None and old.last_terminated_reason == "OOMKilled"
