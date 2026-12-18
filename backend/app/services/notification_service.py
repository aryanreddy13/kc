"""Resend email pre-alert integration with clearly labeled SIMULATED fallback."""

import uuid
from dataclasses import dataclass

import httpx

from app.core.config import settings
from app.models.stage7 import DeliveryStatus, NotificationMode


@dataclass
class EmailDispatchResult:
    notification_mode: NotificationMode
    delivery_status: DeliveryStatus
    external_message_id: str | None
    detail: str


def format_pre_alert_email_html(payload: dict) -> str:
    """Format a structured, readable emergency pre-alert email without patient PII."""
    pat = payload.get("patient", {})
    amb = payload.get("ambulance", {})
    prep = payload.get("hospital_preparation", {})
    rec = payload.get("recommendation", {})

    return (
        f"<h2>[PRE-ALERT] Case {pat.get('case_ref')} — {pat.get('emergency_category')}</h2>"
        f"<p><strong>Severity:</strong> {pat.get('severity')} | "
        f"<strong>Age Category:</strong> {pat.get('age_category')}</p>"
        f"<p><strong>Observations:</strong> Consciousness={pat.get('consciousness_status')}, "
        f"Breathing={pat.get('breathing_status')}, Symptoms={', '.join(pat.get('symptoms', []))}</p>"
        f"<hr/>"
        f"<h3>Ambulance & ETA</h3>"
        f"<p><strong>Ambulance Ref:</strong> {amb.get('ambulance_ref')} | "
        f"<strong>ETA:</strong> {amb.get('estimated_arrival_minutes')} min | "
        f"<strong>Distance:</strong> {amb.get('route_distance_meters')} m</p>"
        f"<p><strong>ETA Note:</strong> {amb.get('eta_provenance')}</p>"
        f"<hr/>"
        f"<h3>Hospital Preparation Requirements</h3>"
        f"<ul>"
        f"<li><strong>Departments:</strong> {', '.join(prep.get('required_departments', []))}</li>"
        f"<li><strong>Specialists:</strong> {', '.join(prep.get('required_specialists', []))}</li>"
        f"<li><strong>Equipment/Infra:</strong> {', '.join(prep.get('required_equipment_infrastructure', []))}</li>"
        f"</ul>"
        f"<hr/>"
        f"<p><strong>Suitability Score (Prototype):</strong> {rec.get('suitability_score')} | "
        f"<strong>Eligibility:</strong> {rec.get('eligibility_status')} | "
        f"<strong>Data Source:</strong> {rec.get('data_source')} ({rec.get('data_freshness')})</p>"
    )


def send_pre_alert_email(
    *,
    to_email: str,
    payload: dict,
    client: httpx.Client | None = None,
) -> EmailDispatchResult:
    """Send pre-alert email via Resend, or record SIMULATED delivery if unconfigured."""
    if not settings.resend_api_key:
        sim_id = f"sim-resend-{uuid.uuid4().hex[:12]}"
        return EmailDispatchResult(
            notification_mode=NotificationMode.SIMULATED,
            delivery_status=DeliveryStatus.SIMULATED,
            external_message_id=sim_id,
            detail="RESEND_API_KEY not configured; pre-alert recorded in SIMULATED mode (no email sent).",
        )

    pat = payload.get("patient", {})
    amb = payload.get("ambulance", {})
    subject = (
        f"[GOLDEN-HOUR PRE-ALERT] {pat.get('case_ref')} | "
        f"{pat.get('emergency_category')} ({pat.get('severity')}) | "
        f"ETA {amb.get('estimated_arrival_minutes')} min"
    )
    body = {
        "from": settings.resend_from_email,
        "to": [to_email],
        "subject": subject,
        "html": format_pre_alert_email_html(payload),
    }
    headers = {
        "Authorization": f"Bearer {settings.resend_api_key}",
        "Content-Type": "application/json",
    }

    try:
        if client is not None:
            resp = client.post(
                settings.resend_base_url,
                json=body,
                headers=headers,
                timeout=settings.resend_timeout_seconds,
            )
        else:
            with httpx.Client(timeout=settings.resend_timeout_seconds) as http:
                resp = http.post(settings.resend_base_url, json=body, headers=headers)

        if resp.status_code >= 400:
            return EmailDispatchResult(
                notification_mode=NotificationMode.RESEND_LIVE,
                delivery_status=DeliveryStatus.FAILED,
                external_message_id=None,
                detail=f"Resend API returned HTTP {resp.status_code}.",
            )
        data = resp.json()
        return EmailDispatchResult(
            notification_mode=NotificationMode.RESEND_LIVE,
            delivery_status=DeliveryStatus.SENT,
            external_message_id=data.get("id"),
            detail="Pre-alert email sent via Resend.",
        )
    except Exception as exc:
        return EmailDispatchResult(
            notification_mode=NotificationMode.RESEND_LIVE,
            delivery_status=DeliveryStatus.FAILED,
            external_message_id=None,
            detail=f"Resend API error: {exc}",
        )
