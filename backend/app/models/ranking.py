import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class HospitalRanking(Base):
    """Persisted, immutable audit record of an explainable hospital ranking."""

    __tablename__ = "hospital_rankings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospital_assessments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patient_emergency_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ranking_version: Mapped[str] = mapped_column(
        String(64), nullable=False, default="stage5-fcaw-rank-v1.0.0"
    )
    ranking_rules: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    ordered_hospital_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    recommended_hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )

    summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ranked_eligible_complete: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )
    eligible_incomplete: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    unverified_hospitals: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    ineligible_hospitals: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    disclaimer: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default=(
            "PROTOTYPE DECISION-SUPPORT RANKING ONLY - NOT A CLINICAL RECOMMENDATION "
            "OR GUARANTEE OF TREATMENT OUTCOME. Human dispatcher review required."
        ),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
