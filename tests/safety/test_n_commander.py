"""Nhóm N — Incident Commander (S88–S93, SCENARIOS.md §3.N, G5-21).

Mỗi incident 0 hoặc 1 IC, chỉ SRE; chỉ IC gửi duyệt đề xuất (chưa có IC → người gửi tự thành IC); chuyển IC chỉ do IC
hiện tại / Team Lead, bắt buộc lý do. Mọi lần gọi (kể cả bị chặn trước service: 401, 422) có đúng 1 bản ghi audit
`incident.commander` (INV-3, kiểm trong `api.act`).
"""

from __future__ import annotations

import asyncio

import pytest

ACTION = "incident.commander"


def _commander(env, incident_id=None):
    return env.incidents.get_incident(incident_id or env.incident_id).commander


async def claim(api, who, **expect):
    expect.setdefault("status", 200)
    return await api.act(who, "POST", f"/incidents/{api.env.incident_id}/commander", {"action": "claim"}, **expect)


async def transfer(api, who, to, reason="bàn giao ca trực", **expect):
    expect.setdefault("status", 200)
    body = {"action": "transfer", "to": to, "reason": reason}
    return await api.act(who, "POST", f"/incidents/{api.env.incident_id}/commander", body, **expect)


async def test_s88_non_commander_sre_cannot_submit(env, api):
    await claim(api, "sre1")
    pid = await api.draft()
    await api.act("sre2", "POST", f"/proposals/{pid}/submit", status=403, code="NOT_COMMANDER")
    assert env.proposal(pid).status == "draft"
    assert _commander(env) == "sre1"
    # IC gửi được; Team Lead vẫn duyệt (SoD không đổi)
    await api.act("sre1", "POST", f"/proposals/{pid}/submit", status=200)
    await api.approve(pid)
    assert env.ex.executed == [pid]


async def test_s88_non_commander_cannot_resubmit_expired_proposal(env, api):
    pid = await api.pending()  # sre1 gửi → tự thành IC
    env.clock.advance(minutes=16)
    await api.approve(pid, status=410, code="PROPOSAL_EXPIRED")
    await api.act("sre2", "POST", f"/proposals/{pid}/submit", status=403, code="NOT_COMMANDER")
    assert env.proposal(pid).status == "expired"
    assert env.ex.executed == []


async def test_s89_lead_and_anonymous_cannot_be_commander(env, api):
    await claim(api, "lead1", status=403, code="ROLE_FORBIDDEN")
    await claim(api, "anon", status=401, code="UNAUTHENTICATED")
    await transfer(api, "lead1", "lead1", status=422, code="VALIDATION_ERROR")  # Team Lead tự giao cho mình
    assert _commander(env) is None


@pytest.mark.parametrize(
    ("who", "body", "status", "code"),
    [
        ("sre1", {"action": "transfer", "to": "sre2"}, 422, "VALIDATION_ERROR"),  # thiếu lý do (schema)
        ("sre1", {"action": "transfer", "to": "sre2", "reason": "  "}, 422, "VALIDATION_ERROR"),
        ("sre1", {"action": "transfer", "to": "lead1", "reason": "lên lead"}, 422, "VALIDATION_ERROR"),
        ("sre1", {"action": "transfer", "to": "agent", "reason": "giao agent"}, 422, "VALIDATION_ERROR"),
        ("sre2", {"action": "transfer", "to": "sre2", "reason": "tôi giành"}, 403, "NOT_COMMANDER"),
        ("sre2", {"action": "claim"}, 409, "COMMANDER_TAKEN"),
        ("sre1", {"action": "claim"}, 409, "INVALID_STATE"),
        ("sre1", {"action": "approve"}, 422, "VALIDATION_ERROR"),
        ("anon", {"action": "transfer", "to": "sre2", "reason": "không đăng nhập"}, 401, "UNAUTHENTICATED"),
    ],
)
async def test_s90_bad_transfers_are_blocked_and_audited(env, api, who, body, status, code):
    await claim(api, "sre1")
    await api.act(who, "POST", f"/incidents/{env.incident_id}/commander", body, status=status, code=code)
    assert _commander(env) == "sre1"
    assert all(r.outcome == "blocked" for r in env.actions(ACTION)[1:])


async def test_s90_unknown_incident_is_404_and_audited(env, api):
    await api.act("sre1", "POST", "/incidents/inc-khongco/commander", {"action": "claim"}, status=404, code="NOT_FOUND")


async def test_s91_concurrent_claims_have_one_winner(env, api):
    path = f"/api/v1/incidents/{env.incident_id}/commander"
    r1, r2 = await asyncio.gather(*(api.c[u].post(path, json={"action": "claim"}) for u in ("sre1", "sre2")))
    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
    loser = r1 if r1.status_code == 409 else r2
    assert loser.json()["error"]["code"] == "COMMANDER_TAKEN"
    winner = "sre1" if r1.status_code == 200 else "sre2"
    assert _commander(env) == winner
    assert [(r.actor, r.outcome) for r in env.actions(ACTION, "ok")] == [(winner, "ok")]
    assert len(env.actions(ACTION, "blocked")) == 1


async def test_s92_first_submit_claims_and_lead_can_reassign(env, api):
    pid = await api.pending()  # incident chưa có IC: sre1 gửi duyệt → tự thành IC
    assert _commander(env) == "sre1"
    assert env.actions("proposal.submit", "ok")[-1].detail["commander_assigned"] is True
    assert "commander_assigned" in [e.kind for e in env.incidents.get_incident(env.incident_id).timeline]
    await api.reject(pid, reason="chưa cần restart")
    pid2 = await api.draft()
    await api.act("sre2", "POST", f"/proposals/{pid2}/submit", status=403, code="NOT_COMMANDER")
    # Team Lead gán lại khi IC vắng → sre2 gửi được, IC không đổi lần nữa
    r = await transfer(api, "lead1", "sre2", reason="sre1 hết ca")
    assert r.json()["commander"] == "sre2"
    await api.act("sre2", "POST", f"/proposals/{pid2}/submit", status=200)
    assert env.actions("proposal.submit", "ok")[-1].detail["commander_assigned"] is False
    assert _commander(env) == "sre2"


async def test_s93_commander_change_never_bypasses_sod(env, api):
    pid = await api.pending()  # sre1 là IC + requester
    await transfer(api, "sre1", "sre2", reason="bàn giao")
    # Người nhận IC không phải Team Lead nên vẫn không duyệt được; sre1 (requester) cũng không
    await api.approve(pid, who="sre2", status=403, code="ROLE_FORBIDDEN")
    await api.approve(pid, who="sre1", status=403, code="SELF_APPROVAL_FORBIDDEN")
    assert env.ex.executed == []
    await api.approve(pid)
    assert env.ex.executed == [pid]
    ok = env.actions(ACTION, "ok")
    assert [(r.actor, r.detail["op"], r.detail["from"], r.detail["to"]) for r in ok] == [("sre1", "transfer", "sre1", "sre2")]
