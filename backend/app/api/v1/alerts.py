from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, UserRole, require_roles
from app.models.stage7 import EscalationEvent, PreAlert, PreAlertStatus
from app.schemas.stage7 import (
    AcknowledgeRequest,
    BackgroundPollResultResponse,
    EscalateRequest,
    EscalationEventResponse,
    HospitalAcknowledgementResponse,
    PreAlertCreateRequest,
    PreAlertListResponse,
    PreAlertResponse,
    PreparationUpdateRequest,
    UnableToAcceptRequest,
)
from app.services import alert_service, background_worker, rerouting_service

router = APIRouter(prefix="/alerts", tags=["Hospital Pre-Alerts & Acknowledgements"])


@router.post(
    "/pre-alerts",
    response_model=PreAlertResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a structured hospital pre-alert",
)
def create_pre_alert(
    payload: PreAlertCreateRequest,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> PreAlertResponse:
    alert = alert_service.create_pre_alert(db, payload)
    return PreAlertResponse.model_validate(alert)


@router.get(
    "/pre-alerts",
    response_model=PreAlertListResponse,
    summary="List pre-alerts (Dispatchers, Admins, or case-scoped Ambulance Crew)",
)
def list_pre_alerts(
    case_id: UUID | None = None,
    hospital_id: UUID | None = None,
    alert_status: PreAlertStatus | None = None,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(
        require_roles(UserRole.DISPATCHER, UserRole.AMBULANCE_CREW, UserRole.ADMIN)
    ),
) -> PreAlertListResponse:
    if user.role == UserRole.AMBULANCE_CREW:
        if not user.case_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Ambulance crew token is missing assigned case_id.",
            )
        if case_id is not None and str(case_id) != user.case_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Ambulance crew cannot access unrelated emergency cases.",
            )
        try:
            case_id = UUID(user.case_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid case_id claim in authentication token.",
            ) from exc

    stmt = select(PreAlert).order_by(PreAlert.created_at.desc())
    if case_id is not None:
        stmt = stmt.where(PreAlert.case_id == case_id)
    if hospital_id is not None:
        stmt = stmt.where(PreAlert.hospital_id == hospital_id)
    if alert_status is not None:
        stmt = stmt.where(PreAlert.status == alert_status)
    rows = list(db.scalars(stmt).all())
    return PreAlertListResponse(
        total=len(rows),
        items=[PreAlertResponse.model_validate(r) for r in rows],
    )


@router.get(
    "/hospital/incoming",
    response_model=PreAlertListResponse,
    summary="List incoming pre-alerts for the authenticated hospital staff's hospital",
)
def list_incoming_hospital_alerts(
    hospital_id: UUID | None = None,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(
        require_roles(UserRole.HOSPITAL_STAFF, UserRole.DISPATCHER, UserRole.ADMIN)
    ),
) -> PreAlertListResponse:
    target_hospital_id = hospital_id
    if user.role == UserRole.HOSPITAL_STAFF:
        if not user.hospital_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hospital staff token is missing assigned hospital_id.",
            )
        if hospital_id is not None and str(hospital_id) != user.hospital_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hospital staff cannot view alerts for another hospital.",
            )
        try:
            target_hospital_id = UUID(user.hospital_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid hospital_id claim in authentication token.",
            ) from exc

    stmt = select(PreAlert).order_by(PreAlert.created_at.desc())
    if target_hospital_id is not None:
        stmt = stmt.where(PreAlert.hospital_id == target_hospital_id)
    rows = list(db.scalars(stmt).all())
    return PreAlertListResponse(
        total=len(rows),
        items=[PreAlertResponse.model_validate(r) for r in rows],
    )


@router.get(
    "/pre-alerts/{pre_alert_id}",
    response_model=PreAlertResponse,
    summary="Retrieve a pre-alert by ID",
)
def get_pre_alert(
    pre_alert_id: UUID,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(
        require_roles(UserRole.HOSPITAL_STAFF, UserRole.DISPATCHER, UserRole.ADMIN)
    ),
) -> PreAlertResponse:
    alert = alert_service.get_pre_alert_or_404(db, pre_alert_id)
    alert_service.enforce_hospital_staff_scope(user, alert.hospital_id)
    return PreAlertResponse.model_validate(alert)


@router.post(
    "/pre-alerts/{pre_alert_id}/send",
    response_model=PreAlertResponse,
    summary="Send pre-alert notification via Resend or SIMULATED mode",
)
def send_pre_alert(
    pre_alert_id: UUID,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> PreAlertResponse:
    alert = alert_service.send_pre_alert_notification(db, pre_alert_id)
    return PreAlertResponse.model_validate(alert)


@router.post(
    "/pre-alerts/{pre_alert_id}/cancel",
    response_model=PreAlertResponse,
    summary="Cancel an active pre-alert",
)
def cancel_pre_alert(
    pre_alert_id: UUID,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> PreAlertResponse:
    alert = alert_service.cancel_pre_alert(db, pre_alert_id)
    return PreAlertResponse.model_validate(alert)


@router.post(
    "/pre-alerts/{pre_alert_id}/acknowledge",
    response_model=HospitalAcknowledgementResponse,
    summary="Acknowledge an incoming pre-alert (Hospital Staff / Admin)",
)
def acknowledge_pre_alert(
    pre_alert_id: UUID,
    payload: AcknowledgeRequest,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(
        require_roles(UserRole.HOSPITAL_STAFF, UserRole.ADMIN)
    ),
) -> HospitalAcknowledgementResponse:
    ack = alert_service.acknowledge_pre_alert(
        db,
        pre_alert_id,
        user,
        preparation_status=payload.preparation_status,
        notes=payload.notes,
    )
    return HospitalAcknowledgementResponse.model_validate(ack)


@router.post(
    "/pre-alerts/{pre_alert_id}/unable-to-accept",
    response_model=HospitalAcknowledgementResponse,
    summary="Report inability to accept incoming patient (optionally triggers reassessment)",
)
def report_unable_to_accept(
    pre_alert_id: UUID,
    payload: UnableToAcceptRequest,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(
        require_roles(UserRole.HOSPITAL_STAFF, UserRole.ADMIN)
    ),
) -> HospitalAcknowledgementResponse:
    ack = alert_service.report_unable_to_accept(
        db, pre_alert_id, user, reason=payload.reason
    )
    if payload.trigger_reassessment:
        alert = alert_service.get_pre_alert_or_404(db, pre_alert_id)
        try:
            rerouting_service.evaluate_case_rerouting(
                db,
                alert.case_id,
                trigger_reason=f"Hospital unable to accept: {payload.reason}",
                exclude_hospital_ids=[alert.hospital_id],
            )
        except HTTPException as exc:
            if exc.status_code != status.HTTP_409_CONFLICT:
                raise
    return HospitalAcknowledgementResponse.model_validate(ack)


@router.patch(
    "/pre-alerts/{pre_alert_id}/preparation",
    response_model=HospitalAcknowledgementResponse,
    summary="Update hospital team preparation status",
)
def update_preparation(
    pre_alert_id: UUID,
    payload: PreparationUpdateRequest,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(
        require_roles(UserRole.HOSPITAL_STAFF, UserRole.ADMIN)
    ),
) -> HospitalAcknowledgementResponse:
    ack = alert_service.update_preparation_status(
        db,
        pre_alert_id,
        user,
        preparation_status=payload.preparation_status,
        notes=payload.notes,
    )
    return HospitalAcknowledgementResponse.model_validate(ack)


@router.post(
    "/pre-alerts/{pre_alert_id}/escalate",
    response_model=EscalationEventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Trigger PagerDuty or SIMULATED escalation for a pre-alert",
)
def escalate_pre_alert(
    pre_alert_id: UUID,
    payload: EscalateRequest | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> EscalationEventResponse:
    req = payload or EscalateRequest()
    event = alert_service.trigger_escalation_for_alert(
        db, pre_alert_id, reason=req.reason
    )
    return EscalationEventResponse.model_validate(event)


@router.get(
    "/pre-alerts/{pre_alert_id}/escalations",
    response_model=list[EscalationEventResponse],
    summary="List escalation events for a pre-alert",
)
def list_escalations(
    pre_alert_id: UUID,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> list[EscalationEventResponse]:
    alert_service.get_pre_alert_or_404(db, pre_alert_id)
    rows = list(
        db.scalars(
            select(EscalationEvent)
            .where(EscalationEvent.pre_alert_id == pre_alert_id)
            .order_by(EscalationEvent.triggered_at.desc())
        ).all()
    )
    return [EscalationEventResponse.model_validate(r) for r in rows]


@router.post(
    "/process-timeouts",
    response_model=BackgroundPollResultResponse,
    summary="Run idempotent acknowledgement-timeout & escalation polling tick",
)
def run_timeout_poll(
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> BackgroundPollResultResponse:
    return background_worker.process_acknowledgement_timeouts(db)
