"""Idempotent background polling worker for acknowledgement timeouts & reroute triggers."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.stage7 import (
    EscalationEvent,
    EscalationStatus,
    PreAlert,
    PreAlertStatus,
    RerouteApprovalStatus,
    RerouteEvent,
)
from app.schemas.stage7 import BackgroundPollResultResponse
from app.services.alert_service import trigger_escalation_for_alert
from app.services.rerouting_service import evaluate_case_rerouting


def process_acknowledgement_timeouts(
    db: Session, *, now: datetime | None = None
) -> BackgroundPollResultResponse:
    """Idempotently mark expired PENDING pre-alerts TIMED_OUT, escalate, and trigger reassessment."""
    ref_now = now or datetime.now(timezone.utc)
    expired_alerts = list(
        db.scalars(
            select(PreAlert).where(
                PreAlert.status == PreAlertStatus.PENDING,
                PreAlert.expires_at <= ref_now,
            )
        ).all()
    )

    timed_out_count = 0
    escalations_count = 0
    reroutes_count = 0

    for alert in expired_alerts:
        alert.status = PreAlertStatus.TIMED_OUT
        timed_out_count += 1
        db.commit()

        # Idempotent escalation
        existing_esc = db.scalar(
            select(EscalationEvent).where(
                EscalationEvent.pre_alert_id == alert.id,
                EscalationEvent.escalation_status.in_(
                    [EscalationStatus.TRIGGERED, EscalationStatus.SIMULATED]
                ),
            )
        )
        if existing_esc is None:
            trigger_escalation_for_alert(
                db,
                alert.id,
                reason="Hospital acknowledgement deadline exceeded.",
            )
            escalations_count += 1

        # Idempotent reroute evaluation (do not auto-redirect!)
        existing_reroute = db.scalar(
            select(RerouteEvent).where(
                RerouteEvent.case_id == alert.case_id,
                RerouteEvent.approval_status == RerouteApprovalStatus.PENDING_APPROVAL,
            )
        )
        if existing_reroute is None:
            evaluate_case_rerouting(
                db,
                alert.case_id,
                trigger_reason="Hospital acknowledgement timed out",
                exclude_hospital_ids=[alert.hospital_id],
            )
            reroutes_count += 1

    return BackgroundPollResultResponse(
        timed_out_alerts=timed_out_count,
        escalations_triggered=escalations_count,
        reroutes_initiated=reroutes_count,
    )
