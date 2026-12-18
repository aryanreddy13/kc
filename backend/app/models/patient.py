import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.enums import DataSource
from app.models.patient_enums import (
    AgeCategory,
    BloodGroup,
    BreathingStatus,
    ConsciousnessStatus,
    EmergencyCategory,
    EmergencySeverity,
    PregnancyStatus,
    VerificationStatus,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PatientEmergencyProfile(Base):
    """Structured patient emergency profile capturing clinical requirements.

    Note: Stage 3 stores clinical requirements and uncertainty statuses only.
    No FCAW scoring, hospital matching, or routing is attached here.
    """

    __tablename__ = "patient_emergency_profiles"
    __table_args__ = (
        CheckConstraint(
            "age_years IS NULL OR (age_years >= 0 AND age_years <= 120)",
            name="ck_patient_age_years_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    profile_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)

    emergency_category: Mapped[EmergencyCategory] = mapped_column(
        SAEnum(EmergencyCategory, name="emergency_category_enum", native_enum=False),
        nullable=False,
        index=True,
    )
    age_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    age_category: Mapped[AgeCategory] = mapped_column(
        SAEnum(AgeCategory, name="age_category_enum", native_enum=False),
        nullable=False,
        default=AgeCategory.UNKNOWN,
    )

    chief_complaint: Mapped[str] = mapped_column(String(255), nullable=False)
    symptoms: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    severity: Mapped[EmergencySeverity] = mapped_column(
        SAEnum(EmergencySeverity, name="emergency_severity_enum", native_enum=False),
        nullable=False,
        default=EmergencySeverity.UNKNOWN,
        index=True,
    )
    consciousness_status: Mapped[ConsciousnessStatus] = mapped_column(
        SAEnum(ConsciousnessStatus, name="consciousness_status_enum", native_enum=False),
        nullable=False,
        default=ConsciousnessStatus.UNKNOWN,
    )
    breathing_status: Mapped[BreathingStatus] = mapped_column(
        SAEnum(BreathingStatus, name="breathing_status_enum", native_enum=False),
        nullable=False,
        default=BreathingStatus.UNKNOWN,
    )
    pregnancy_status: Mapped[PregnancyStatus] = mapped_column(
        SAEnum(PregnancyStatus, name="pregnancy_status_enum", native_enum=False),
        nullable=False,
        default=PregnancyStatus.UNKNOWN,
    )

    # Optional clinical context; missing remains UNKNOWN/empty rather than assumed negative
    known_allergies: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    allergies_verification_status: Mapped[VerificationStatus] = mapped_column(
        SAEnum(VerificationStatus, name="allergies_verif_enum", native_enum=False),
        nullable=False,
        default=VerificationStatus.UNKNOWN,
    )
    relevant_medical_history: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    medical_history_verification_status: Mapped[VerificationStatus] = mapped_column(
        SAEnum(VerificationStatus, name="history_verif_enum", native_enum=False),
        nullable=False,
        default=VerificationStatus.UNKNOWN,
    )

    # Clinical requirements (mandatory vs recommended + patient-specific overrides)
    suspected_clinical_requirements: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    mandatory_requirements: Mapped[dict[str, list[str]]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    recommended_requirements: Mapped[dict[str, list[str]]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    required_specialists: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    required_departments: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    required_equipment_infrastructure: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    patient_overrides: Mapped[dict[str, list[str]]] = mapped_column(
        JSON, nullable=False, default=dict
    )

    # Blood requirements
    requires_blood_bank: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    required_blood_group: Mapped[BloodGroup] = mapped_column(
        SAEnum(BloodGroup, name="blood_group_enum", native_enum=False),
        nullable=False,
        default=BloodGroup.UNKNOWN,
    )
    blood_group_verification_status: Mapped[VerificationStatus] = mapped_column(
        SAEnum(VerificationStatus, name="blood_verif_enum", native_enum=False),
        nullable=False,
        default=VerificationStatus.UNKNOWN,
    )

    additional_clinical_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    validation_warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    # Provenance & uncertainty
    data_source: Mapped[DataSource] = mapped_column(
        SAEnum(DataSource, name="patient_data_source_enum", native_enum=False),
        nullable=False,
        default=DataSource.MANUAL,
    )
    verification_status: Mapped[VerificationStatus] = mapped_column(
        SAEnum(VerificationStatus, name="patient_verif_status_enum", native_enum=False),
        nullable=False,
        default=VerificationStatus.UNCONFIRMED,
    )
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    simulation_disclaimer: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
