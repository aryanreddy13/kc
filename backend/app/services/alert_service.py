"""Hospital Pre-Alert, Acknowledgement, and Escalation workflow service."""

import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import AuthenticatedUser, UserRole
from app.models.hospital import Hospital
from app.models.patient import PatientEmergencyProfile
from app.models.patient_enums import VerificationStatus
from app.models.stage7 import (
    DeliveryStatus,
    EmergencyCase,
    EscalationEvent,
    EscalationStatus,
    HospitalAcknowledgement,
    NotificationMode,
    PreAlert,
    PreAlertPriority,
    PreAlertStatus,
    PreparationStatus,
)
from app.schemas.stage7 import PreAlertCreateRequest
from app.services.escalation_service import trigger_pagerduty_escalation
from app.services.hospital_service import get_hospital_or_404, refresh_readiness_freshness
from app.services.notification_service import send_pre_alert_email
from app.services.patient_service import get_patient_profile_or_404


def _deadline_seconds(priority: PreAlertPriority) -> int:
    if priority == PreAlertPriority.CRITICAL:
        return settings.ack_deadline_critical_seconds
    if priority == PreAlertPriority.HIGH:
        return settings.ack_deadline_high_seconds
    return settings.ack_deadline_normal_seconds


def build_pre_alert_payload(
    *,
    case: EmergencyCase,
    patient: PatientEmergencyProfile,
    hospital: Hospital,
    req: PreAlertCreateRequest,
) -> dict:
    """Build structured PII-free pre-alert payload."""
    readiness = refresh_readiness_freshness(hospital.readiness)
    return {
        "patient": {
            "case_ref": case.case_ref,
            "emergency_category": patient.emergency_category.value,
            "severity": patient.severity.value,
            "age_category": patient.age_category.value,
            "consciousness_status": patient.consciousness_status.value,
            "breathing_status": patient.breathing_status.value,
            "symptoms": list(patient.symptoms),
            "required_clinical_capabilities": list(patient.suspected_clinical_requirements),
            "special_requirements": {
                "requires_blood_bank": patient.requires_blood_bank,
                "required_blood_group": (
                    patient.required_blood_group.value
                    if patient.blood_group_verification_status == VerificationStatus.CONFIRMED
                    else "UNKNOWN"
                ),
                "known_allergies": (
                    list(patient.known_allergies)
                    if patient.allergies_verification_status == VerificationStatus.CONFIRMED
                    else []
                ),
            },
        },
        "ambulance": {
            "ambulance_ref": case.ambulance_ref,
            "pickup_location": {"lat": case.pickup_lat, "lon": case.pickup_lon},
            "estimated_arrival_minutes": req.estimated_arrival_minutes,
            "route_distance_meters": req.route_distance_meters,
            "current_destination": {
                "hospital_id": str(hospital.id),
                "hospital_code": hospital.hospital_code,
                "hospital_name": hospital.name,
            },
            "eta_provenance": req.eta_provenance,
        },
        "hospital_preparation": {
            "required_emergency_team": True,
            "required_departments": list(patient.required_departments),
            "required_specialists": list(patient.required_specialists),
            "required_equipment_infrastructure": list(
                patient.required_equipment_infrastructure
            ),
            "icu_ed_preparation": {
                "icu_bed_recommended": "ICU Bed" in patient.required_equipment_infrastructure,
                "blood_bank_standby": patient.requires_blood_bank,
            },
        },
        "recommendation": {
            "suitability_score": req.suitability_score,
            "eligibility_status": req.eligibility_status,
            "selection_reasons": list(req.selection_reasons),
            "data_source": readiness.data_source.value if readiness else "UNKNOWN",
            "data_freshness": readiness.data_freshness.value if readiness else "UNKNOWN",
            "is_simulated": hospital.is_simulated,
        },
    }


def create_pre_alert(db: Session, req: PreAlertCreateRequest) -> PreAlert:
    """Create and persist a structured PreAlert (preventing active duplicates)."""
    patient = get_patient_profile_or_404(db, req.patient_profile_id)
    hospital = get_hospital_or_404(db, req.hospital_id)

    if req.case_id is not None:
        case = db.scalar(select(EmergencyCase).where(EmergencyCase.id == req.case_id))
        if case is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Emergency case '{req.case_id}' not found.",
            )
    else:
        case_ref = req.case_ref or f"CASE-{uuid.uuid4().hex[:8].upper()}"
        existing_case = db.scalar(
            select(EmergencyCase).where(EmergencyCase.case_ref == case_ref)
        )
        if existing_case is not None:
            case = existing_case
        else:
            case = EmergencyCase(
                case_ref=case_ref,
                patient_profile_id=patient.id,
                ambulance_ref=req.ambulance_ref,
                pickup_lat=req.pickup_lat,
                pickup_lon=req.pickup_lon,
                current_hospital_id=hospital.id,
            )
            db.add(case)
            db.flush()

    # Duplicate active pre-alert prevention
    duplicate = db.scalar(
        select(PreAlert).where(
            PreAlert.case_id == case.id,
            PreAlert.hospital_id == hospital.id,
            PreAlert.status.in_([PreAlertStatus.PENDING, PreAlertStatus.ACKNOWLEDGED]),
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"An active pre-alert ({duplicate.status.value}) already exists for "
                f"case '{case.case_ref}' and hospital '{hospital.hospital_code}'."
            ),
        )

    case.current_hospital_id = hospital.id
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=_deadline_seconds(req.priority))
    payload = build_pre_alert_payload(
        case=case, patient=patient, hospital=hospital, req=req
    )

    alert = PreAlert(
        case_id=case.id,
        hospital_id=hospital.id,
        status=PreAlertStatus.PENDING,
        priority=req.priority,
        preparation_status=PreparationStatus.NOT_STARTED,
        notification_channel="EMAIL",
        notification_mode=NotificationMode.SIMULATED,
        delivery_status=DeliveryStatus.PENDING,
        payload_snapshot=payload,
        expires_at=expires_at,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)

    if req.auto_send:
        alert = send_pre_alert_notification(db, alert.id)
    return alert


def get_pre_alert_or_404(db: Session, pre_alert_id: UUID) -> PreAlert:
    alert = db.scalar(select(PreAlert).where(PreAlert.id == pre_alert_id))
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pre-alert '{pre_alert_id}' not found.",
        )
    return alert


def enforce_hospital_staff_scope(user: AuthenticatedUser, hospital_id: UUID) -> None:
    """Ensure HOSPITAL_STAFF can only access alerts belonging to their assigned hospital."""
    if user.role == UserRole.HOSPITAL_STAFF:
        if not user.hospital_id or user.hospital_id != str(hospital_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hospital staff are not authorized to access alerts for another hospital.",
            )


def send_pre_alert_notification(db: Session, pre_alert_id: UUID) -> PreAlert:
    """Dispatch Resend or SIMULATED email notification, preventing duplicates."""
    alert = get_pre_alert_or_404(db, pre_alert_id)
    if alert.status in (PreAlertStatus.CANCELLED, PreAlertStatus.DIVERTED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot send notification for pre-alert in status '{alert.status.value}'.",
        )
    if alert.delivery_status in (DeliveryStatus.SENT, DeliveryStatus.SIMULATED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Notification already dispatched for pre-alert '{pre_alert_id}' "
                f"(status={alert.delivery_status.value})."
            ),
        )

    hospital = get_hospital_or_404(db, alert.hospital_id)
    result = send_pre_alert_email(
        to_email=hospital.contact_email, payload=alert.payload_snapshot
    )
    alert.notification_mode = result.notification_mode
    alert.delivery_status = result.delivery_status
    alert.external_message_id = result.external_message_id
    alert.sent_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert


def cancel_pre_alert(db: Session, pre_alert_id: UUID) -> PreAlert:
    alert = get_pre_alert_or_404(db, pre_alert_id)
    if alert.status in (PreAlertStatus.CANCELLED, PreAlertStatus.DIVERTED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Pre-alert is already '{alert.status.value}'.",
        )
    alert.status = PreAlertStatus.CANCELLED
    db.commit()
    db.refresh(alert)
    return alert


def acknowledge_pre_alert(
    db: Session,
    pre_alert_id: UUID,
    user: AuthenticatedUser,
    *,
    preparation_status: PreparationStatus,
    notes: str | None = None,
) -> HospitalAcknowledgement:
    alert = get_pre_alert_or_404(db, pre_alert_id)
    enforce_hospital_staff_scope(user, alert.hospital_id)

    if alert.status == PreAlertStatus.ACKNOWLEDGED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pre-alert has already been acknowledged.",
        )
    if alert.status != PreAlertStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot acknowledge pre-alert in status '{alert.status.value}'.",
        )

    now = datetime.now(timezone.utc)
    alert.status = PreAlertStatus.ACKNOWLEDGED
    alert.preparation_status = preparation_status
    alert.acknowledged_at = now

    ack = HospitalAcknowledgement(
        pre_alert_id=alert.id,
        hospital_id=alert.hospital_id,
        staff_id=user.subject,
        status=PreAlertStatus.ACKNOWLEDGED.value,
        preparation_status=preparation_status,
        notes=notes,
        responded_at=now,
    )
    db.add(ack)
    db.commit()
    db.refresh(ack)
    return ack


def report_unable_to_accept(
    db: Session,
    pre_alert_id: UUID,
    user: AuthenticatedUser,
    *,
    reason: str,
) -> HospitalAcknowledgement:
    alert = get_pre_alert_or_404(db, pre_alert_id)
    enforce_hospital_staff_scope(user, alert.hospital_id)

    if alert.status in (
        PreAlertStatus.CANCELLED,
        PreAlertStatus.DIVERTED,
        PreAlertStatus.UNABLE_TO_ACCEPT,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot report unable-to-accept from status '{alert.status.value}'.",
        )

    now = datetime.now(timezone.utc)
    alert.status = PreAlertStatus.UNABLE_TO_ACCEPT
    alert.preparation_status = PreparationStatus.UNABLE

    ack = HospitalAcknowledgement(
        pre_alert_id=alert.id,
        hospital_id=alert.hospital_id,
        staff_id=user.subject,
        status=PreAlertStatus.UNABLE_TO_ACCEPT.value,
        preparation_status=PreparationStatus.UNABLE,
        notes=reason,
        responded_at=now,
    )
    db.add(ack)
    db.commit()
    db.refresh(ack)
    return ack


def update_preparation_status(
    db: Session,
    pre_alert_id: UUID,
    user: AuthenticatedUser,
    *,
    preparation_status: PreparationStatus,
    notes: str | None = None,
) -> HospitalAcknowledgement:
    alert = get_pre_alert_or_404(db, pre_alert_id)
    enforce_hospital_staff_scope(user, alert.hospital_id)

    if alert.status not in (PreAlertStatus.PENDING, PreAlertStatus.ACKNOWLEDGED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot update preparation in status '{alert.status.value}'.",
        )

    alert.preparation_status = preparation_status
    ack = HospitalAcknowledgement(
        pre_alert_id=alert.id,
        hospital_id=alert.hospital_id,
        staff_id=user.subject,
        status="PREPARATION_UPDATED",
        preparation_status=preparation_status,
        notes=notes,
        responded_at=datetime.now(timezone.utc),
    )
    db.add(ack)
    db.commit()
    db.refresh(ack)
    return ack


def trigger_escalation_for_alert(
    db: Session,
    pre_alert_id: UUID,
    *,
    reason: str,
    allow_duplicate: bool = False,
) -> EscalationEvent:
    alert = get_pre_alert_or_404(db, pre_alert_id)
    existing = db.scalar(
        select(EscalationEvent).where(
            EscalationEvent.pre_alert_id == alert.id,
            EscalationEvent.escalation_status.in_(
                [EscalationStatus.TRIGGERED, EscalationStatus.SIMULATED]
            ),
        )
    )
    if existing is not None and not allow_duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An active escalation already exists for pre-alert '{pre_alert_id}'.",
        )

    pat_info = alert.payload_snapshot.get("patient", {})
    res = trigger_pagerduty_escalation(
        dedup_key=f"pre-alert-{alert.id}",
        summary=(
            f"Unacknowledged pre-alert for case {pat_info.get('case_ref')} "
            f"({pat_info.get('emergency_category')})"
        ),
        severity="critical" if alert.priority == PreAlertPriority.CRITICAL else "warning",
        custom_details={
            "pre_alert_id": str(alert.id),
            "hospital_id": str(alert.hospital_id),
            "reason": reason,
        },
    )
    event = EscalationEvent(
        pre_alert_id=alert.id,
        escalation_provider=res.provider,
        escalation_status=res.status,
        external_event_id=res.external_event_id,
        reason=reason,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event
