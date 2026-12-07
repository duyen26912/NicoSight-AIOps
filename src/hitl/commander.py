"""Incident Commander (G5-21): nhận / chuyển IC của một incident, có audit.

- Luật (code, không LLM) ở `policy.check_claim` / `policy.check_transfer`; service này chỉ gọi luật dưới khoá và ghi
  audit. Kiểm + đổi là compare-and-set trong `IncidentService.change_commander` (DB: cùng advisory STATE_LOCK với
  proposal), nên hai SRE nhận cùng lúc chỉ một người thắng, người kia nhận 409 `COMMANDER_TAKEN`.
- Mọi lần gọi, kể cả bị chặn, ghi đúng 1 bản ghi audit `incident.commander` (target = incident id, `detail.op` =
  claim | transfer). Lỗi ném ra là `CommanderError` với `audited=True` để tầng API không ghi lần nữa.
- Tự nhận IC khi gửi duyệt đề xuất nằm ở `ProposalService.submit` (`hitl/proposals.py`), ghi trong audit của submit.
"""

from __future__ import annotations

from collections.abc import Callable

from src.hitl import policy
from src.hitl.audit import AuditLog, get_audit_log
from src.hitl.policy import PolicyError
from src.models.incident import Incident
from src.services.auth import ACCOUNTS
from src.services.incident_service import IncidentService

AUDIT_ACTION = "incident.commander"


class CommanderError(Exception):
    """Lỗi nghiệp vụ đã ghi audit. API map sang `{"error": {"code", "message"}}`."""

    audited = True

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def account_role(username: str) -> str | None:
    account = ACCOUNTS.get(username)
    return account.role if account else None


class CommanderService:
    def __init__(
        self,
        incidents: IncidentService,
        *,
        audit: AuditLog | None = None,
        role_of: Callable[[str], str | None] = account_role,
    ):
        self.incidents = incidents
        self.audit = audit if audit is not None else get_audit_log()
        self.role_of = role_of

    def claim(self, incident_id: str, actor: str, role: str | None) -> Incident:
        def check(inc: Incident) -> None:
            policy.check_claim(actor, role or "", inc.commander)
            policy.check_commander_open(inc.status)

        return self._change(
            incident_id, actor, role, "claim", check, actor,
            kind="commander_assigned", message=f"{actor} nhận làm Incident Commander", detail={"to": actor},
        )

    def transfer(self, incident_id: str, actor: str, role: str | None, to: str, reason: str) -> Incident:
        previous: dict[str, str | None] = {}

        def check(inc: Incident) -> None:
            previous["from"] = inc.commander
            policy.check_transfer(actor, role or "", inc.commander, to, self.role_of(to), reason)
            policy.check_commander_open(inc.status)

        verb = "giao" if role == "lead" else "chuyển"
        return self._change(
            incident_id, actor, role, "transfer", check, to,
            kind="commander_transferred", message=f"{actor} {verb} Incident Commander cho {to}: {reason}",
            detail={"to": to, "reason": reason}, previous=previous,
        )

    def _change(
        self,
        incident_id: str,
        actor: str,
        role: str | None,
        op: str,
        check: Callable[[Incident], None],
        new_commander: str,
        *,
        kind: str,
        message: str,
        detail: dict,
        previous: dict | None = None,
    ) -> Incident:
        with self.incidents.transaction():
            try:
                res = self.incidents.change_commander(incident_id, check, new_commander, kind, message)
                if res is None:
                    raise PolicyError(404, "NOT_FOUND", "Incident không tồn tại")
            except PolicyError as e:
                self.audit.append(
                    actor, AUDIT_ACTION, incident_id, "blocked",
                    {"op": op, "code": e.code, "message": e.message, **detail}, role=role,
                )
                raise CommanderError(e.status, e.code, e.message) from e
            incident, _changed = res
            extra = {"from": previous.get("from")} if previous is not None else {}
            self.audit.append(actor, AUDIT_ACTION, incident_id, "ok", {"op": op, **extra, **detail}, role=role)
        return incident

