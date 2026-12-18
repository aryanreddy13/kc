"""Dynamic emergency rerouting engine (reusing Stage 4 FCAW & Stage 5 Ranking)."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.hospital import Hospital
from app.models.stage7 import (
    EmergencyCase,
    PreAlert,
    PreAlertPriority,
    PreAlertStatus,
    RerouteApprovalStatus,
    RerouteEvent,
)
from app.schemas.matching import AssessmentRequest
from app.schemas.stage7 import PreAlertCreateRequest
from app.services.alert_service import create_pre_alert, send_pre_alert_notification
from app.services.fcaw.assessment_service import create_fcaw_assessment
from app.services.fcaw.ranking import create_ranking_from_assessment
from app.services.hospital_service import get_hospital_or_404
from app.services.routing_service import get_osrm_route
from app.services.weather_service import detect_flood_corridors, fetch_weather_for_location


def get_case_or_404(db: Session, case_id: UUID) -> EmergencyCase:
    case = db.scalar(select(EmergencyCase).where(EmergencyCase.id == case_id))
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Emergency case '{case_id}' not found.",
        )
    return case


def get_reroute_event_or_404(db: Session, event_id: UUID) -> RerouteEvent:
    event = db.scalar(select(RerouteEvent).where(RerouteEvent.id == event_id))
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Reroute event '{event_id}' not found.",
        )
    return event


def _compute_etas_for_case(
    db: Session,
    case: EmergencyCase,
    provided_etas: dict[UUID, float] | None = None,
) -> dict[UUID, float]:
    if provided_etas:
        return provided_etas
    hospitals = list(db.scalars(select(Hospital).order_by(Hospital.hospital_code)).all())
    weather = fetch_weather_for_location(case.pickup_lat, case.pickup_lon)
    eta_map: dict[UUID, float] = {}
    for h in hospitals:
        route = get_osrm_route(case.pickup_lat, case.pickup_lon, h.latitude, h.longitude)
        corridors = detect_flood_corridors(
            case.pickup_lat, case.pickup_lon, h.latitude, h.longitude
        )
        mult = weather.penalty_multiplier
        if weather.weather_source == "OPEN_METEO_LIVE" and weather.rain_mm is not None:
            rain = weather.rain_mm
            if rain >= 30.0 or (rain >= 15.0 and corridors):
                mult = 0.45
            elif rain >= 15.0 or (rain >= 5.0 and corridors):
                mult = 0.25
            elif rain >= 2.5 or (rain > 0.0 and corridors):
                mult = 0.10
            else:
                mult = 0.0
        eta_map[h.id] = round(route.baseline_eta_minutes * (1.0 + mult), 2)
    return eta_map


def evaluate_case_rerouting(
    db: Session,
    case_id: UUID,
    *,
    trigger_reason: str,
    exclude_hospital_ids: list[UUID] | None = None,
    eta_minutes_by_hospital: dict[UUID, float] | None = None,
) -> RerouteEvent:
    """Re-run FCAW + Ranking + Routing and propose an explainable reroute pending approval."""
    case = get_case_or_404(db, case_id)

    if case.reroute_count >= settings.max_reroutes_per_case:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Maximum reroute limit ({settings.max_reroutes_per_case}) reached for "
                f"case '{case.case_ref}' to prevent infinite rerouting loops."
            ),
        )

    pending = db.scalar(
        select(RerouteEvent).where(
            RerouteEvent.case_id == case.id,
            RerouteEvent.approval_status == RerouteApprovalStatus.PENDING_APPROVAL,
        )
    )
    if pending is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"A pending reroute recommendation ('{pending.id}') already exists for "
                f"case '{case.case_ref}'."
            ),
        )

    if case.current_hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Case '{case.case_ref}' has no current destination hospital.",
        )

    prev_hospital = get_hospital_or_404(db, case.current_hospital_id)
    eta_map = _compute_etas_for_case(db, case, eta_minutes_by_hospital)

    assessment = create_fcaw_assessment(
        db, case.patient_profile_id, AssessmentRequest(eta_minutes_by_hospital=eta_map)
    )
    ranking = create_ranking_from_assessment(db, assessment.id)
    case.last_reassessed_at = datetime.now(timezone.utc)

    excluded = {str(x) for x in (exclude_hospital_ids or [])}
    # Never propose a hospital that just rejected/timed out if excluded, or the same hospital
    excluded.add(str(prev_hospital.id))

    candidates = [
        entry
        for entry in ranking.ranked_eligible_complete
        if entry["hospital_id"] not in excluded
    ]

    prev_eta = eta_map.get(prev_hospital.id)
    if not candidates:
        explanation = (
            f"Previous destination: {prev_hospital.name}. "
            f"Reason for reassessment: {trigger_reason}. "
            "No verified eligible alternative hospital is available. "
            "Immediate dispatcher intervention is required."
        )
        event = RerouteEvent(
            case_id=case.id,
            previous_hospital_id=prev_hospital.id,
            proposed_hospital_id=None,
            assessment_id=assessment.id,
            ranking_id=ranking.id,
            trigger_reason=trigger_reason,
            explanation=explanation,
            previous_eta=prev_eta,
            proposed_eta=None,
            approval_status=RerouteApprovalStatus.NO_ALTERNATIVE,
        )
        db.add(event)
        db.commit()
        db.refresh(event)
        return event

    best = candidates[0]
    proposed_id = UUID(best["hospital_id"])
    proposed_eta = best.get("eta_minutes")
    eta_delta_str = ""
    if prev_eta is not None and proposed_eta is not None:
        diff = round(proposed_eta - prev_eta, 1)
        if diff >= 0:
            eta_delta_str = f" Estimated additional travel time: {diff} minutes."
        else:
            eta_delta_str = f" Estimated travel time reduction: {abs(diff)} minutes."

    explanation = (
        f"Previous destination: {prev_hospital.name}. "
        f"Reason for reassessment: {trigger_reason}. "
        f"New recommendation: {best['hospital_name']} "
        f"(prototype FCAW score {best['overall_score']}/100.0). "
        f"{best['explanation']['explanation_text']}"
        f"{eta_delta_str} "
        "Recommendation pending dispatcher approval."
    )

    event = RerouteEvent(
        case_id=case.id,
        previous_hospital_id=prev_hospital.id,
        proposed_hospital_id=proposed_id,
        assessment_id=assessment.id,
        ranking_id=ranking.id,
        trigger_reason=trigger_reason,
        explanation=explanation,
        previous_eta=prev_eta,
        proposed_eta=proposed_eta,
        approval_status=RerouteApprovalStatus.PENDING_APPROVAL,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def _switch_destination_and_notify(
    db: Session,
    *,
    case: EmergencyCase,
    previous_hospital_id: UUID,
    new_hospital_id: UUID,
    new_eta: float | None,
) -> None:
    """Divert previous active pre-alerts and send a new pre-alert to the approved hospital."""
    active_prev_alerts = list(
        db.scalars(
            select(PreAlert).where(
                PreAlert.case_id == case.id,
                PreAlert.hospital_id == previous_hospital_id,
                PreAlert.status.in_([PreAlertStatus.PENDING, PreAlertStatus.ACKNOWLEDGED]),
            )
        ).all()
    )
    for alert in active_prev_alerts:
        alert.status = PreAlertStatus.DIVERTED

    case.current_hospital_id = new_hospital_id
    case.reroute_count += 1
    db.commit()

    new_alert = create_pre_alert(
        db,
        PreAlertCreateRequest(
            case_id=case.id,
            patient_profile_id=case.patient_profile_id,
            hospital_id=new_hospital_id,
            ambulance_ref=case.ambulance_ref,
            pickup_lat=case.pickup_lat,
            pickup_lon=case.pickup_lon,
            priority=PreAlertPriority.HIGH,
            estimated_arrival_minutes=new_eta,
            eta_provenance="Dynamic reroute approved by dispatcher",
            selection_reasons=["Approved dynamic reroute destination"],
        ),
    )
    send_pre_alert_notification(db, new_alert.id)


def approve_reroute_event(
    db: Session, event_id: UUID, approver_id: str, notes: str | None = None
) -> RerouteEvent:
    event = get_reroute_event_or_404(db, event_id)
    if event.approval_status != RerouteApprovalStatus.PENDING_APPROVAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Reroute event is already '{event.approval_status.value}'.",
        )
    if event.proposed_hospital_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Cannot approve a reroute event with no proposed hospital.",
        )

    case = get_case_or_404(db, event.case_id)
    event.approval_status = RerouteApprovalStatus.APPROVED
    event.approved_hospital_id = event.proposed_hospital_id
    event.approved_by = approver_id
    event.approved_at = datetime.now(timezone.utc)
    if notes:
        event.override_reason = notes

    _switch_destination_and_notify(
        db,
        case=case,
        previous_hospital_id=event.previous_hospital_id,
        new_hospital_id=event.proposed_hospital_id,
        new_eta=event.proposed_eta,
    )
    db.refresh(event)
    return event


def reject_reroute_event(
    db: Session, event_id: UUID, approver_id: str, notes: str | None = None
) -> RerouteEvent:
    event = get_reroute_event_or_404(db, event_id)
    if event.approval_status != RerouteApprovalStatus.PENDING_APPROVAL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Reroute event is already '{event.approval_status.value}'.",
        )
    event.approval_status = RerouteApprovalStatus.REJECTED
    event.approved_by = approver_id
    event.approved_at = datetime.now(timezone.utc)
    event.override_reason = notes
    db.commit()
    db.refresh(event)
    return event


def manual_override_reroute_event(
    db: Session,
    event_id: UUID,
    *,
    hospital_id: UUID,
    approver_id: str,
    reason: str,
) -> RerouteEvent:
    event = get_reroute_event_or_404(db, event_id)
    if event.approval_status not in (
        RerouteApprovalStatus.PENDING_APPROVAL,
        RerouteApprovalStatus.NO_ALTERNATIVE,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot override reroute event in status '{event.approval_status.value}'.",
        )

    get_hospital_or_404(db, hospital_id)
    case = get_case_or_404(db, event.case_id)

    event.approval_status = RerouteApprovalStatus.MANUAL_OVERRIDE
    event.approved_hospital_id = hospital_id
    event.approved_by = approver_id
    event.override_reason = reason
    event.approved_at = datetime.now(timezone.utc)

    _switch_destination_and_notify(
        db,
        case=case,
        previous_hospital_id=event.previous_hospital_id,
        new_hospital_id=hospital_id,
        new_eta=None,
    )
    db.refresh(event)
    return event
