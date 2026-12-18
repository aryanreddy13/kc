from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, UserRole, require_roles
from app.models.stage7 import RerouteEvent
from app.schemas.stage7 import (
    ManualOverrideRequest,
    RerouteDecisionRequest,
    RerouteEvaluateRequest,
    RerouteEventResponse,
)
from app.services import rerouting_service

router = APIRouter(
    prefix="/rerouting",
    tags=["Dynamic Emergency Rerouting"],
)


@router.post(
    "/evaluate/{case_id}",
    response_model=RerouteEventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Re-run FCAW & Ranking to evaluate dynamic rerouting for an active case",
)
def evaluate_reroute(
    case_id: UUID,
    payload: RerouteEvaluateRequest,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> RerouteEventResponse:
    event = rerouting_service.evaluate_case_rerouting(
        db,
        case_id,
        trigger_reason=payload.trigger_reason,
        exclude_hospital_ids=payload.exclude_hospital_ids,
        eta_minutes_by_hospital=payload.eta_minutes_by_hospital or None,
    )
    return RerouteEventResponse.model_validate(event)


@router.get(
    "/cases/{case_id}/history",
    response_model=list[RerouteEventResponse],
    summary="Get complete rerouting history for an emergency case",
)
def get_case_reroute_history(
    case_id: UUID,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(
        require_roles(UserRole.DISPATCHER, UserRole.AMBULANCE_CREW, UserRole.ADMIN)
    ),
) -> list[RerouteEventResponse]:
    if user.role == UserRole.AMBULANCE_CREW:
        if not user.case_id or str(case_id) != user.case_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Ambulance crew cannot access rerouting history for another case.",
            )
    rerouting_service.get_case_or_404(db, case_id)
    rows = list(
        db.scalars(
            select(RerouteEvent)
            .where(RerouteEvent.case_id == case_id)
            .order_by(RerouteEvent.created_at.desc())
        ).all()
    )
    return [RerouteEventResponse.model_validate(r) for r in rows]


@router.post(
    "/events/{event_id}/approve",
    response_model=RerouteEventResponse,
    summary="Dispatcher approves proposed reroute (diverts old hospital & pre-alerts new)",
)
def approve_reroute(
    event_id: UUID,
    payload: RerouteDecisionRequest | None = None,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> RerouteEventResponse:
    req = payload or RerouteDecisionRequest()
    event = rerouting_service.approve_reroute_event(
        db, event_id, approver_id=user.subject, notes=req.notes
    )
    return RerouteEventResponse.model_validate(event)


@router.post(
    "/events/{event_id}/reject",
    response_model=RerouteEventResponse,
    summary="Dispatcher rejects proposed reroute and keeps current destination",
)
def reject_reroute(
    event_id: UUID,
    payload: RerouteDecisionRequest | None = None,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> RerouteEventResponse:
    req = payload or RerouteDecisionRequest()
    event = rerouting_service.reject_reroute_event(
        db, event_id, approver_id=user.subject, notes=req.notes
    )
    return RerouteEventResponse.model_validate(event)


@router.post(
    "/events/{event_id}/manual-override",
    response_model=RerouteEventResponse,
    summary="Dispatcher manually overrides destination hospital with recorded reason",
)
def manual_override_reroute(
    event_id: UUID,
    payload: ManualOverrideRequest,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> RerouteEventResponse:
    event = rerouting_service.manual_override_reroute_event(
        db,
        event_id,
        hospital_id=payload.hospital_id,
        approver_id=user.subject,
        reason=payload.reason,
    )
    return RerouteEventResponse.model_validate(event)
