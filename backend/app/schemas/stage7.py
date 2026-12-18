from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.stage7 import (
    DeliveryStatus,
    EscalationStatus,
    NotificationMode,
    PreAlertPriority,
    PreAlertStatus,
    PreparationStatus,
    RerouteApprovalStatus,
)


class PreAlertCreateRequest(BaseModel):
    case_id: UUID | None = None
    case_ref: str | None = Field(default=None, min_length=3, max_length=48)
    patient_profile_id: UUID
    hospital_id: UUID
    ambulance_ref: str = Field(default="AMB-MUM-01", min_length=2, max_length=48)
    pickup_lat: float = Field(..., ge=-90.0, le=90.0)
    pickup_lon: float = Field(..., ge=-180.0, le=180.0)
    priority: PreAlertPriority = PreAlertPriority.HIGH
    estimated_arrival_minutes: float | None = Field(default=None, ge=0.0)
    route_distance_meters: float | None = Field(default=None, ge=0.0)
    eta_provenance: str = "Not supplied"
    suitability_score: float | None = None
    eligibility_status: str = "ELIGIBLE"
    selection_reasons: list[str] = Field(default_factory=list)
    auto_send: bool = False


class PreAlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    hospital_id: UUID
    status: PreAlertStatus
    priority: PreAlertPriority
    preparation_status: PreparationStatus
    notification_channel: str
    notification_mode: NotificationMode
    delivery_status: DeliveryStatus
    external_message_id: str | None
    payload_snapshot: dict
    sent_at: datetime | None
    acknowledged_at: datetime | None
    expires_at: datetime
    created_at: datetime
    updated_at: datetime


class PreAlertListResponse(BaseModel):
    total: int
    items: list[PreAlertResponse]


class AcknowledgeRequest(BaseModel):
    preparation_status: PreparationStatus = PreparationStatus.PREPARING
    notes: str | None = Field(default=None, max_length=500)


class UnableToAcceptRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)
    trigger_reassessment: bool = True


class PreparationUpdateRequest(BaseModel):
    preparation_status: PreparationStatus
    notes: str | None = Field(default=None, max_length=500)


class HospitalAcknowledgementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    pre_alert_id: UUID
    hospital_id: UUID
    staff_id: str
    status: str
    preparation_status: PreparationStatus
    notes: str | None
    responded_at: datetime


class EscalateRequest(BaseModel):
    reason: str = Field(default="Manual dispatcher escalation", min_length=3, max_length=500)


class EscalationEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    pre_alert_id: UUID
    escalation_provider: str
    escalation_status: EscalationStatus
    external_event_id: str | None
    reason: str
    triggered_at: datetime
    resolved_at: datetime | None


class RerouteEvaluateRequest(BaseModel):
    trigger_reason: str = Field(..., min_length=3, max_length=200)
    exclude_hospital_ids: list[UUID] = Field(default_factory=list)
    eta_minutes_by_hospital: dict[UUID, float] = Field(default_factory=dict)


class RerouteDecisionRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=500)


class ManualOverrideRequest(BaseModel):
    hospital_id: UUID
    reason: str = Field(..., min_length=5, max_length=500)


class RerouteEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    previous_hospital_id: UUID
    proposed_hospital_id: UUID | None
    approved_hospital_id: UUID | None
    assessment_id: UUID | None
    ranking_id: UUID | None
    trigger_reason: str
    explanation: str
    previous_eta: float | None
    proposed_eta: float | None
    approval_status: RerouteApprovalStatus
    approved_by: str | None
    override_reason: str | None
    created_at: datetime
    approved_at: datetime | None


class BackgroundPollResultResponse(BaseModel):
    timed_out_alerts: int
    escalations_triggered: int
    reroutes_initiated: int
