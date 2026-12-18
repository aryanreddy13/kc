import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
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
from app.models.enums import (
    ConfirmationStatus,
    DataFreshness,
    DataSource,
    EDStatus,
    MumbaiZone,
    OwnershipType,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Hospital(Base):
    """Static hospital profile, clinical capabilities, and baseline infrastructure."""

    __tablename__ = "hospitals"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="ck_hospitals_lat_range"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="ck_hospitals_lon_range"),
        CheckConstraint("total_icu_beds >= 0", name="ck_hospitals_total_icu_nonneg"),
        CheckConstraint("total_emergency_beds >= 0", name="ck_hospitals_total_ed_nonneg"),
        CheckConstraint("total_ventilators >= 0", name="ck_hospitals_total_vent_nonneg"),
        CheckConstraint("total_operation_theatres >= 0", name="ck_hospitals_total_ot_nonneg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    zone: Mapped[MumbaiZone] = mapped_column(
        SAEnum(MumbaiZone, name="mumbai_zone_enum", native_enum=False),
        nullable=False,
        index=True,
    )
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    ownership_type: Mapped[OwnershipType] = mapped_column(
        SAEnum(OwnershipType, name="ownership_type_enum", native_enum=False),
        nullable=False,
        index=True,
    )

    # Contact details
    contact_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    emergency_contact_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    contact_email: Mapped[str] = mapped_column(String(200), nullable=False)
    ed_status: Mapped[EDStatus] = mapped_column(
        SAEnum(EDStatus, name="ed_status_enum", native_enum=False),
        nullable=False,
        default=EDStatus.OPEN,
    )

    # Clinical capabilities
    has_cardiology: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_neurology: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_neurosurgery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_trauma_care: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_obstetrics: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_paediatrics: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_general_emergency: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    has_stroke_care: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_cardiac_emergency_care: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Static infrastructure capacities & fixed modalities
    total_icu_beds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_emergency_beds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_ventilators: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_operation_theatres: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    has_oxygen_supply: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    has_ct_scan: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_mri: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_xray: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    has_blood_bank: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Baseline human resources
    specialist_departments: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    total_emergency_teams: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    total_trauma_teams: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    baseline_specialist_response_time_mins: Mapped[int] = mapped_column(
        Integer, nullable=False, default=15
    )

    # Simulation / provenance labeling
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    simulation_disclaimer: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="SIMULATED FICTIONAL HOSPITAL DATA - FOR DEMONSTRATION ONLY",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    readiness: Mapped["HospitalReadiness | None"] = relationship(
        back_populates="hospital",
        uselist=False,
        cascade="all, delete-orphan",
    )
    readiness_logs: Mapped[list["HospitalReadinessLog"]] = relationship(
        back_populates="hospital",
        cascade="all, delete-orphan",
        order_by="desc(HospitalReadinessLog.recorded_at)",
    )


class HospitalReadiness(Base):
    """Dynamic hospital readiness state (1:1 with Hospital)."""

    __tablename__ = "hospital_readiness"
    __table_args__ = (
        CheckConstraint("available_icu_beds >= 0", name="ck_readiness_icu_nonneg"),
        CheckConstraint("available_emergency_beds >= 0", name="ck_readiness_ed_nonneg"),
        CheckConstraint("available_ventilators >= 0", name="ck_readiness_vent_nonneg"),
        CheckConstraint("available_operation_theatres >= 0", name="ck_readiness_ot_nonneg"),
        CheckConstraint("on_duty_doctors >= 0", name="ck_readiness_doctors_nonneg"),
        CheckConstraint("incoming_patients >= 0", name="ck_readiness_incoming_nonneg"),
        CheckConstraint(
            "specialist_response_time_mins >= 0", name="ck_readiness_resp_time_nonneg"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    available_icu_beds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_emergency_beds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_ventilators: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    oxygen_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    available_operation_theatres: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    ct_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mri_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    xray_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    blood_bank_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    blood_groups_available: Mapped[dict[str, bool]] = mapped_column(
        JSON, nullable=False, default=dict
    )

    specialists_on_duty: Mapped[dict[str, int]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    on_duty_doctors: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    emergency_team_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    trauma_team_ready: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    specialist_response_time_mins: Mapped[int] = mapped_column(
        Integer, nullable=False, default=15
    )

    # Occupancy percentages: 0% = empty/all beds free, 100% = full, >100% = over-capacity
    current_capacity_pct: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)
    incoming_patients: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    predicted_capacity_at_arrival_pct: Mapped[float] = mapped_column(
        Float, nullable=False, default=50.0
    )

    last_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
    data_source: Mapped[DataSource] = mapped_column(
        SAEnum(DataSource, name="data_source_enum", native_enum=False),
        nullable=False,
        default=DataSource.SIMULATED,
    )
    data_freshness: Mapped[DataFreshness] = mapped_column(
        SAEnum(DataFreshness, name="data_freshness_enum", native_enum=False),
        nullable=False,
        default=DataFreshness.FRESH,
    )
    confirmation_status: Mapped[ConfirmationStatus] = mapped_column(
        SAEnum(ConfirmationStatus, name="confirmation_status_enum", native_enum=False),
        nullable=False,
        default=ConfirmationStatus.UNCONFIRMED,
    )

    hospital: Mapped["Hospital"] = relationship(back_populates="readiness")


class HospitalReadinessLog(Base):
    """Historical readiness snapshots for auditability and trend analysis."""

    __tablename__ = "hospital_readiness_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    available_icu_beds: Mapped[int] = mapped_column(Integer, nullable=False)
    available_emergency_beds: Mapped[int] = mapped_column(Integer, nullable=False)
    available_ventilators: Mapped[int] = mapped_column(Integer, nullable=False)
    oxygen_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    available_operation_theatres: Mapped[int] = mapped_column(Integer, nullable=False)
    ct_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    mri_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    xray_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    blood_bank_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    blood_groups_available: Mapped[dict[str, bool]] = mapped_column(JSON, nullable=False)

    specialists_on_duty: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)
    on_duty_doctors: Mapped[int] = mapped_column(Integer, nullable=False)
    emergency_team_ready: Mapped[bool] = mapped_column(Boolean, nullable=False)
    trauma_team_ready: Mapped[bool] = mapped_column(Boolean, nullable=False)
    specialist_response_time_mins: Mapped[int] = mapped_column(Integer, nullable=False)

    current_capacity_pct: Mapped[float] = mapped_column(Float, nullable=False)
    incoming_patients: Mapped[int] = mapped_column(Integer, nullable=False)
    predicted_capacity_at_arrival_pct: Mapped[float] = mapped_column(Float, nullable=False)

    data_source: Mapped[DataSource] = mapped_column(
        SAEnum(DataSource, name="data_source_enum", native_enum=False),
        nullable=False,
    )
    data_freshness: Mapped[DataFreshness] = mapped_column(
        SAEnum(DataFreshness, name="data_freshness_enum", native_enum=False),
        nullable=False,
    )
    confirmation_status: Mapped[ConfirmationStatus] = mapped_column(
        SAEnum(ConfirmationStatus, name="confirmation_status_enum", native_enum=False),
        nullable=False,
    )
    change_reason: Mapped[str] = mapped_column(String(64), nullable=False, default="UPDATE")
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )

    hospital: Mapped["Hospital"] = relationship(back_populates="readiness_logs")
