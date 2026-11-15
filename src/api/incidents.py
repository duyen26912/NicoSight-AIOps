"""Incident: list, chi tiết, diagnose, postmortem (#3, #9).

Bản tối thiểu (US01): list + chi tiết, đọc từ `IncidentService` trong bộ nhớ.
diagnose / postmortem thuộc các US sau.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from src.models.incident import Incident, IncidentDetail
from src.services.incident_service import IncidentService, get_incident_service

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=list[Incident])
def list_incidents(
    status: Literal["open", "resolved"] | None = None,
    svc: IncidentService = Depends(get_incident_service),
) -> list[Incident]:
    return svc.list_incidents(status)


@router.get("/{incident_id}", response_model=IncidentDetail)
def get_incident(incident_id: str, svc: IncidentService = Depends(get_incident_service)) -> IncidentDetail:
    inc = svc.get_incident(incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail="incident không tồn tại")
    return inc
