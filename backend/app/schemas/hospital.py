from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    ConfirmationStatus,
    DataFreshness,
    DataSource,
    EDStatus,
    MumbaiZone,
    OwnershipType,
)


NonNegInt = Annotated[int, Field(ge=0)]


class HospitalBase(BaseModel):
    hospital_code: str = Field(..., min_length=3, max_length=32)
    name: str = Field(..., min_length=2, max_length=200)
    address: str = Field(..., min_length=5)
    zone: MumbaiZone
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    ownership_type: OwnershipType

    contact_phone: str = Field(..., min_length=5, max_length=32)
    emergency_contact_phone: str = Field(..., min_length=5, max_length=32)
    contact_email: str = Field(..., min_length=5, max_length=200)
    ed_status: EDStatus = EDStatus.OPEN

    # Clinical capabilities
    has_cardiology: bool = False
    has_neurology: bool = False
    has_neurosurgery: bool = False
    has_trauma_care: bool = False
    has_obstetrics: bool = False
    has_paediatrics: bool = False
    has_general_emergency: bool = True
    has_stroke_care: bool = False
    has_cardiac_emergency_care: bool = False

    # Static infrastructure
    total_icu_beds: NonNegInt = 0
    total_emergency_beds: NonNegInt = 0
    total_ventilators: NonNegInt = 0
    total_operation_theatres: NonNegInt = 0
    has_oxygen_supply: bool = True
    has_ct_scan: bool = False
    has_mri: bool = False
    has_xray: bool = True
    has_blood_bank: bool = False

    # Baseline HR
    specialist_departments: list[str] = Field(default_factory=list)
    total_emergency_teams: NonNegInt = 1
    total_trauma_teams: NonNegInt = 0
    baseline_specialist_response_time_mins: NonNegInt = 15

    # Simulation labeling
    is_simulated: bool = True
    simulation_disclaimer: str = (
        "SIMULATED FICTIONAL HOSPITAL DATA - FOR DEMONSTRATION ONLY"
    )


class HospitalReadinessCreate(BaseModel):
    available_icu_beds: NonNegInt = 0
    available_emergency_beds: NonNegInt = 0
    available_ventilators: NonNegInt = 0
    oxygen_available: bool = True
    available_operation_theatres: NonNegInt = 0

    ct_available: bool = False
    mri_available: bool = False
    xray_available: bool = True
    blood_bank_available: bool = False
    blood_groups_available: dict[str, bool] = Field(default_factory=dict)

    specialists_on_duty: dict[str, int] = Field(default_factory=dict)
    on_duty_doctors: NonNegInt = 1
    emergency_team_ready: bool = True
    trauma_team_ready: bool = False
    specialist_response_time_mins: NonNegInt = 15

    current_capacity_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    incoming_patients: NonNegInt = 0
    predicted_capacity_at_arrival_pct: float = Field(default=50.0, ge=0.0, le=200.0)

    last_updated_at: datetime | None = None
    data_source: DataSource = DataSource.SIMULATED
    confirmation_status: ConfirmationStatus = ConfirmationStatus.UNCONFIRMED

    @field_validator("specialists_on_duty")
    @classmethod
    def validate_specialists_non_negative(cls, value: dict[str, int]) -> dict[str, int]:
        for dept, count in value.items():
            if count < 0:
                raise ValueError(f"Specialist count for '{dept}' cannot be negative.")
        return value


class HospitalCreate(HospitalBase):
    initial_readiness: HospitalReadinessCreate | None = None

    @model_validator(mode="after")
    def validate_initial_readiness_against_totals(self) -> "HospitalCreate":
        if self.initial_readiness is None:
            return self
        r = self.initial_readiness
        if r.available_icu_beds > self.total_icu_beds:
            raise ValueError(
                f"available_icu_beds ({r.available_icu_beds}) cannot exceed "
                f"total_icu_beds ({self.total_icu_beds})."
            )
        if r.available_emergency_beds > self.total_emergency_beds:
            raise ValueError(
                f"available_emergency_beds ({r.available_emergency_beds}) cannot exceed "
                f"total_emergency_beds ({self.total_emergency_beds})."
            )
        if r.available_ventilators > self.total_ventilators:
            raise ValueError(
                f"available_ventilators ({r.available_ventilators}) cannot exceed "
                f"total_ventilators ({self.total_ventilators})."
            )
        if r.available_operation_theatres > self.total_operation_theatres:
            raise ValueError(
                f"available_operation_theatres ({r.available_operation_theatres}) cannot exceed "
                f"total_operation_theatres ({self.total_operation_theatres})."
            )
        return self


class HospitalReadinessUpdate(BaseModel):
    available_icu_beds: NonNegInt | None = None
    available_emergency_beds: NonNegInt | None = None
    available_ventilators: NonNegInt | None = None
    oxygen_available: bool | None = None
    available_operation_theatres: NonNegInt | None = None

    ct_available: bool | None = None
    mri_available: bool | None = None
    xray_available: bool | None = None
    blood_bank_available: bool | None = None
    blood_groups_available: dict[str, bool] | None = None

    specialists_on_duty: dict[str, int] | None = None
    on_duty_doctors: NonNegInt | None = None
    emergency_team_ready: bool | None = None
    trauma_team_ready: bool | None = None
    specialist_response_time_mins: NonNegInt | None = None

    current_capacity_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    incoming_patients: NonNegInt | None = None
    predicted_capacity_at_arrival_pct: float | None = Field(default=None, ge=0.0, le=200.0)

    ed_status: EDStatus | None = None
    data_source: DataSource = DataSource.MANUAL
    confirmation_status: ConfirmationStatus | None = None
    change_reason: str = Field(default="MANUAL_PATCH", min_length=1, max_length=64)

    @field_validator("specialists_on_duty")
    @classmethod
    def validate_specialists_non_negative(
        cls, value: dict[str, int] | None
    ) -> dict[str, int] | None:
        if value is None:
            return value
        for dept, count in value.items():
            if count < 0:
                raise ValueError(f"Specialist count for '{dept}' cannot be negative.")
        return value


class HospitalReadinessResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hospital_id: UUID
    available_icu_beds: int
    available_emergency_beds: int
    available_ventilators: int
    oxygen_available: bool
    available_operation_theatres: int
    ct_available: bool
    mri_available: bool
    xray_available: bool
    blood_bank_available: bool
    blood_groups_available: dict[str, bool]
    specialists_on_duty: dict[str, int]
    on_duty_doctors: int
    emergency_team_ready: bool
    trauma_team_ready: bool
    specialist_response_time_mins: int
    current_capacity_pct: float
    incoming_patients: int
    predicted_capacity_at_arrival_pct: float
    last_updated_at: datetime
    data_source: DataSource
    data_freshness: DataFreshness
    confirmation_status: ConfirmationStatus


class HospitalSummaryResponse(HospitalBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
    readiness: HospitalReadinessResponse | None = None


class HospitalDetailResponse(HospitalSummaryResponse):
    pass


class HospitalListResponse(BaseModel):
    total: int
    items: list[HospitalSummaryResponse]


class HospitalReadinessLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hospital_id: UUID
    available_icu_beds: int
    available_emergency_beds: int
    available_ventilators: int
    oxygen_available: bool
    available_operation_theatres: int
    ct_available: bool
    mri_available: bool
    xray_available: bool
    blood_bank_available: bool
    blood_groups_available: dict[str, bool]
    specialists_on_duty: dict[str, int]
    on_duty_doctors: int
    emergency_team_ready: bool
    trauma_team_ready: bool
    specialist_response_time_mins: int
    current_capacity_pct: float
    incoming_patients: int
    predicted_capacity_at_arrival_pct: float
    data_source: DataSource
    data_freshness: DataFreshness
    confirmation_status: ConfirmationStatus
    change_reason: str
    recorded_at: datetime


class SimulationRunRequest(BaseModel):
    seed: int | None = None
    hospital_ids: list[UUID] | None = None
    simulate_stale_count: int = Field(default=0, ge=0)


class SimulationResultResponse(BaseModel):
    updated_hospitals: int
    logs_created: int
    stale_simulated: int
    data_source: DataSource = DataSource.SIMULATED
    message: str
