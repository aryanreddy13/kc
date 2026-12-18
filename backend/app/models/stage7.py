import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    JSON,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PreAlertStatus(str, Enum):
    PENDING = "PENDING"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    UNABLE_TO_ACCEPT = "UNABLE_TO_ACCEPT"
    DIVERTED = "DIVERTED"
    TIMED_OUT = "TIMED_OUT"
    CANCELLED = "CANCELLED"


class PreAlertPriority(str, Enum):
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class PreparationStatus(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    PREPARING = "PREPARING"
    READY = "READY"
    UNABLE = "UNABLE"


class NotificationMode(str, Enum):
    RESEND_LIVE = "RESEND_LIVE"
    SIMULATED = "SIMULATED"


class DeliveryStatus(str, Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    SIMULATED = "SIMULATED"
    FAILED = "FAILED"


class EscalationStatus(str, Enum):
    TRIGGERED = "TRIGGERED"
    SIMULATED = "SIMULATED"
    FAILED = "FAILED"
    RESOLVED = "RESOLVED"


class RerouteApprovalStatus(str, Enum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MANUAL_OVERRIDE = "MANUAL_OVERRIDE"
    NO_ALTERNATIVE = "NO_ALTERNATIVE"


class EmergencyCase(Base):
    """Active emergency dispatch case linking patient profile, hospital, and reroutes."""

    __tablename__ = "emergency_cases"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_ref: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    patient_profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patient_emergency_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ambulance_ref: Mapped[str] = mapped_column(String(48), nullable=False)
    pickup_lat: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_lon: Mapped[float] = mapped_column(Float, nullable=False)

    current_hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    case_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    reroute_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_reassessed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class PreAlert(Base):
    """Structured hospital pre-alert persisted before and after notification dispatch."""

    __tablename__ = "pre_alerts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("emergency_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[PreAlertStatus] = mapped_column(
        SAEnum(PreAlertStatus, name="pre_alert_status_enum", native_enum=False),
        nullable=False,
        default=PreAlertStatus.PENDING,
        index=True,
    )
    priority: Mapped[PreAlertPriority] = mapped_column(
        SAEnum(PreAlertPriority, name="pre_alert_priority_enum", native_enum=False),
        nullable=False,
        default=PreAlertPriority.NORMAL,
    )
    preparation_status: Mapped[PreparationStatus] = mapped_column(
        SAEnum(PreparationStatus, name="prep_status_enum", native_enum=False),
        nullable=False,
        default=PreparationStatus.NOT_STARTED,
    )

    notification_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="EMAIL")
    notification_mode: Mapped[NotificationMode] = mapped_column(
        SAEnum(NotificationMode, name="notif_mode_enum", native_enum=False),
        nullable=False,
        default=NotificationMode.SIMULATED,
    )
    delivery_status: Mapped[DeliveryStatus] = mapped_column(
        SAEnum(DeliveryStatus, name="delivery_status_enum", native_enum=False),
        nullable=False,
        default=DeliveryStatus.PENDING,
    )
    external_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    acknowledgements: Mapped[list["HospitalAcknowledgement"]] = relationship(
        back_populates="pre_alert", cascade="all, delete-orphan"
    )
    escalations: Mapped[list["EscalationEvent"]] = relationship(
        back_populates="pre_alert", cascade="all, delete-orphan"
    )


class HospitalAcknowledgement(Base):
    """Audit record of hospital staff acknowledgement, prep update, or rejection."""

    __tablename__ = "hospital_acknowledgements"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pre_alert_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pre_alerts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    staff_id: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    preparation_status: Mapped[PreparationStatus] = mapped_column(
        SAEnum(PreparationStatus, name="ack_prep_status_enum", native_enum=False),
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    pre_alert: Mapped["PreAlert"] = relationship(back_populates="acknowledgements")


class EscalationEvent(Base):
    """PagerDuty or simulated escalation event triggered on timeout or critical alert."""

    __tablename__ = "escalation_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pre_alert_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pre_alerts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    escalation_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    escalation_status: Mapped[EscalationStatus] = mapped_column(
        SAEnum(EscalationStatus, name="escalation_status_enum", native_enum=False),
        nullable=False,
    )
    external_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    pre_alert: Mapped["PreAlert"] = relationship(back_populates="escalations")


class RerouteEvent(Base):
    """Auditable dynamic emergency rerouting recommendation and dispatcher decision."""

    __tablename__ = "reroute_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("emergency_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
    )
    proposed_hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="SET NULL"),
        nullable=True,
    )
    assessment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospital_assessments.id", ondelete="SET NULL"),
        nullable=True,
    )
    ranking_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospital_rankings.id", ondelete="SET NULL"),
        nullable=True,
    )

    trigger_reason: Mapped[str] = mapped_column(String(200), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    previous_eta: Mapped[float | None] = mapped_column(Float, nullable=True)
    proposed_eta: Mapped[float | None] = mapped_column(Float, nullable=True)

    approval_status: Mapped[RerouteApprovalStatus] = mapped_column(
        SAEnum(RerouteApprovalStatus, name="reroute_approval_enum", native_enum=False),
        nullable=False,
        default=RerouteApprovalStatus.PENDING_APPROVAL,
        index=True,
    )
    approved_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
