import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Enum as SAEnum, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.patient_enums import EmergencyCategory


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class HospitalAssessment(Base):
    """Persisted audit record of an FCAW hospital suitability assessment."""

    __tablename__ = "hospital_assessments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patient_emergency_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    emergency_category: Mapped[EmergencyCategory] = mapped_column(
        SAEnum(EmergencyCategory, name="assessment_category_enum", native_enum=False),
        nullable=False,
        index=True,
    )
    weights_applied: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False)
    eta_inputs: Mapped[dict[str, float]] = mapped_column(JSON, nullable=False, default=dict)
    hospital_results: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)

    eligible_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ineligible_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unverified_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    complete_scores_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    incomplete_scores_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    disclaimer: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default=(
            "PROTOTYPE DECISION-SUPPORT ONLY - NOT CLINICALLY VALIDATED. "
            "Scores do not represent survival probability or medical recommendation."
        ),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
