"""MVP-06 / PRD F6: audit append-only, hash chain phát hiện sửa / xoá, nạp lại nối tiếp chuỗi, script kiểm tra."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from src.hitl.audit import AuditLog, load_records
from src.models.audit import GENESIS_HASH, verify_chain

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "verify_audit_chain.py"


def _fill(log: AuditLog, n: int = 3) -> None:
    for i in range(n):
        log.append("sre1", "proposal.submit", f"p_{i}", "ok", {"i": i}, role="sre")


def test_chain_links_and_role_in_detail():
    log = AuditLog()
    _fill(log)
    recs = log.records()
    assert [r.id for r in recs] == [1, 2, 3]
    assert recs[0].prev_hash == GENESIS_HASH
    assert all(recs[i].prev_hash == recs[i - 1].hash for i in range(1, 3))
    assert recs[0].detail["role"] == "sre"
    assert log.verify() is None


def test_latest_is_newest_first_and_returns_copies():
    log = AuditLog()
    _fill(log)
    latest = log.latest(2)
    assert [r.id for r in latest] == [3, 2]
    latest[0].detail["i"] = 999  # sửa bản sao không đổi log
    assert log.verify() is None


def test_editing_a_record_is_detected():
    log = AuditLog()
    _fill(log)
    recs = log.records()
    recs[1] = recs[1].model_copy(update={"outcome": "blocked"})
    assert verify_chain(recs) == 2


def test_deleting_a_record_is_detected():
    log = AuditLog()
    _fill(log)
    recs = log.records()
    del recs[1]
    assert verify_chain(recs) == 3


def test_jsonl_persists_and_chain_continues_after_restart(tmp_path):
    path = tmp_path / "audit.jsonl"
    _fill(AuditLog(path), 2)
    log2 = AuditLog(path)  # restart
    log2.append("lead1", "proposal.approve", "p_1", "ok", role="lead")
    recs = load_records(path)
    assert [r.id for r in recs] == [1, 2, 3]
    assert verify_chain(recs) is None


def _run_script(path: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, encoding="utf-8", cwd=ROOT
    )


def test_verify_script_ok_and_detects_tampering(tmp_path):
    path = tmp_path / "audit.jsonl"
    _fill(AuditLog(path), 3)
    ok = _run_script(path)
    assert ok.returncode == 0, ok.stdout + ok.stderr

    lines = path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    rec["detail"]["i"] = 42  # sửa nội dung, giữ nguyên hash
    lines[1] = json.dumps(rec, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    bad = _run_script(path)
    assert bad.returncode == 1 and "id=2" in bad.stdout


def test_verify_script_detects_removed_line(tmp_path):
    path = tmp_path / "audit.jsonl"
    _fill(AuditLog(path), 3)
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([lines[0], lines[2]]) + "\n", encoding="utf-8")
    assert _run_script(path).returncode == 1


def test_verify_script_missing_file(tmp_path):
    assert _run_script(tmp_path / "khong-co.jsonl").returncode == 2


def test_first_view_survives_jsonl_restart(tmp_path):
    path = tmp_path / "views.jsonl"
    log = AuditLog(path)
    first = log.record_incident_view("sre1", "inc-1", role="sre")
    assert first is not None
    restarted = AuditLog(path)
    assert restarted.record_incident_view("sre1", "inc-1", role="sre") is None
    assert restarted.record_incident_view("sre1", "inc-2", role="sre") is not None
    assert restarted.record_incident_view("lead1", "inc-1", role="lead") is not None
    assert len(restarted) == 3 and restarted.verify() is None
