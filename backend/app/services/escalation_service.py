"""PagerDuty Events API v2 integration with clearly labeled SIMULATED fallback."""

import uuid
from dataclasses import dataclass

import httpx

from app.core.config import settings
from app.models.stage7 import EscalationStatus


@dataclass
class EscalationDispatchResult:
    provider: str  # "PAGERDUTY_LIVE" or "SIMULATED"
    status: EscalationStatus
    external_event_id: str | None
    detail: str


def trigger_pagerduty_escalation(
    *,
    dedup_key: str,
    summary: str,
    severity: str,
    custom_details: dict,
    client: httpx.Client | None = None,
) -> EscalationDispatchResult:
    """Trigger PagerDuty Events API v2 alert, or record SIMULATED escalation if unconfigured."""
    if not settings.pagerduty_routing_key:
        return EscalationDispatchResult(
            provider="SIMULATED",
            status=EscalationStatus.SIMULATED,
            external_event_id=f"sim-pd-{dedup_key}-{uuid.uuid4().hex[:8]}",
            detail="PAGERDUTY_ROUTING_KEY not configured; escalation recorded in SIMULATED mode.",
        )

    pd_severity = severity.lower() if severity.lower() in {"critical", "error", "warning", "info"} else "warning"
    payload = {
        "routing_key": settings.pagerduty_routing_key,
        "event_action": "trigger",
        "dedup_key": dedup_key,
        "payload": {
            "summary": summary,
            "source": "golden-hour-mumbai-backend",
            "severity": pd_severity,
            "custom_details": custom_details,
        },
    }

    try:
        if client is not None:
            resp = client.post(
                settings.pagerduty_events_url,
                json=payload,
                timeout=settings.pagerduty_timeout_seconds,
            )
        else:
            with httpx.Client(timeout=settings.pagerduty_timeout_seconds) as http:
                resp = http.post(settings.pagerduty_events_url, json=payload)

        if resp.status_code >= 400:
            return EscalationDispatchResult(
                provider="PAGERDUTY_LIVE",
                status=EscalationStatus.FAILED,
                external_event_id=None,
                detail=f"PagerDuty returned HTTP {resp.status_code}.",
            )
        data = resp.json()
        return EscalationDispatchResult(
            provider="PAGERDUTY_LIVE",
            status=EscalationStatus.TRIGGERED,
            external_event_id=data.get("dedup_key") or dedup_key,
            detail="Escalation triggered via PagerDuty Events API v2.",
        )
    except Exception as exc:
        return EscalationDispatchResult(
            provider="PAGERDUTY_LIVE",
            status=EscalationStatus.FAILED,
            external_event_id=None,
            detail=f"PagerDuty API error: {exc}",
        )
