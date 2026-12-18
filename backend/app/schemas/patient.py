from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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

ALLOWED_OVERRIDE_KEYS = {
    "add_departments",
    "remove_departments",
    "add_specialists",
    "remove_specialists",
    "add_equipment_infrastructure",
    "remove_equipment_infrastructure",
}


def _validate_age_consistency(age_years: int | None, age_category: AgeCategory) -> None:
    if age_years is None or age_category == AgeCategory.UNKNOWN:
        return
    ranges: dict[AgeCategory, tuple[int, int]] = {
        AgeCategory.NEONATE: (0, 0),
        AgeCategory.INFANT: (0, 1),
        AgeCategory.CHILD: (1, 12),
        AgeCategory.ADOLESCENT: (13, 17),
        AgeCategory.ADULT: (18, 64),
        AgeCategory.ELDERLY: (65, 120),
    }
    low, high = ranges[age_category]
    if not (low <= age_years <= high):
        raise ValueError(
            f"Incompatible age_years ({age_years}) for age_category '{age_category.value}' "
            f"(expected {low}..{high})."
        )


def evaluate_clinical_warnings_and_downgrades(
    *,
    emergency_category: EmergencyCategory,
    age_years: int | None,
    age_category: AgeCategory,
    severity: EmergencySeverity,
    consciousness_status: ConsciousnessStatus,
    breathing_status: BreathingStatus,
    pregnancy_status: PregnancyStatus,
    required_blood_group: BloodGroup,
    blood_group_verification_status: VerificationStatus,
    verification_status: VerificationStatus,
) -> tuple[list[str], VerificationStatus, VerificationStatus]:
    """Validate hard age consistency and return (warnings, verification_status, blood_group_verif).

    Incomplete or unusual emergency intake combinations are NOT blocked; instead they
    emit explicit clinical warnings and downgrade confirmation to UNCONFIRMED/UNKNOWN.
    """
    _validate_age_consistency(age_years, age_category)

    warnings: list[str] = []
    effective_verif = verification_status
    effective_blood_verif = blood_group_verification_status

    if emergency_category == EmergencyCategory.PEDIATRIC_EMERGENCY:
        if age_category in (AgeCategory.ADULT, AgeCategory.ELDERLY) or (
            age_years is not None and age_years >= 18
        ):
            warnings.append(
                "PEDIATRIC_EMERGENCY paired with adult age/age_category; "
                "profile marked UNCONFIRMED for clinical review."
            )
            effective_verif = VerificationStatus.UNCONFIRMED

    if (
        emergency_category == EmergencyCategory.OBSTETRIC_EMERGENCY
        and pregnancy_status == PregnancyStatus.NOT_APPLICABLE
    ):
        warnings.append(
            "OBSTETRIC_EMERGENCY has pregnancy_status=NOT_APPLICABLE; "
            "profile marked UNCONFIRMED for clinical review."
        )
        effective_verif = VerificationStatus.UNCONFIRMED

    if pregnancy_status in (PregnancyStatus.PREGNANT, PregnancyStatus.POSTPARTUM):
        if age_category in (AgeCategory.NEONATE, AgeCategory.INFANT) or (
            age_years is not None and age_years < 10
        ):
            warnings.append(
                f"Unusual combination: pregnancy_status={pregnancy_status.value} "
                f"with age_category={age_category.value}; profile marked UNCONFIRMED."
            )
            effective_verif = VerificationStatus.UNCONFIRMED

    if (
        effective_blood_verif == VerificationStatus.CONFIRMED
        and required_blood_group == BloodGroup.UNKNOWN
    ):
        warnings.append(
            "required_blood_group is UNKNOWN; blood_group_verification_status "
            "downgraded from CONFIRMED to UNKNOWN."
        )
        effective_blood_verif = VerificationStatus.UNKNOWN

    if (
        effective_verif == VerificationStatus.CONFIRMED
        and severity == EmergencySeverity.UNKNOWN
        and consciousness_status == ConsciousnessStatus.UNKNOWN
        and breathing_status == BreathingStatus.UNKNOWN
    ):
        warnings.append(
            "Core clinical observations (severity, consciousness, breathing) are all UNKNOWN; "
            "verification_status downgraded to UNCONFIRMED."
        )
        effective_verif = VerificationStatus.UNCONFIRMED

    return warnings, effective_verif, effective_blood_verif


class PatientOverrides(BaseModel):
    add_departments: list[str] = Field(default_factory=list)
    remove_departments: list[str] = Field(default_factory=list)
    add_specialists: list[str] = Field(default_factory=list)
    remove_specialists: list[str] = Field(default_factory=list)
    add_equipment_infrastructure: list[str] = Field(default_factory=list)
    remove_equipment_infrastructure: list[str] = Field(default_factory=list)


class PatientEmergencyProfileCreate(BaseModel):
    profile_code: str = Field(..., min_length=3, max_length=40)
    emergency_category: EmergencyCategory
    age_years: Annotated[int, Field(ge=0, le=120)] | None = None
    age_category: AgeCategory = AgeCategory.UNKNOWN

    chief_complaint: str = Field(..., min_length=3, max_length=255)
    symptoms: list[str] = Field(default_factory=list)

    severity: EmergencySeverity = EmergencySeverity.UNKNOWN
    consciousness_status: ConsciousnessStatus = ConsciousnessStatus.UNKNOWN
    breathing_status: BreathingStatus = BreathingStatus.UNKNOWN
    pregnancy_status: PregnancyStatus = PregnancyStatus.UNKNOWN

    known_allergies: list[str] = Field(default_factory=list)
    allergies_verification_status: VerificationStatus = VerificationStatus.UNKNOWN
    relevant_medical_history: list[str] = Field(default_factory=list)
    medical_history_verification_status: VerificationStatus = VerificationStatus.UNKNOWN

    suspected_clinical_requirements: list[str] = Field(default_factory=list)
    patient_overrides: PatientOverrides = Field(default_factory=PatientOverrides)

    requires_blood_bank: bool | None = None
    required_blood_group: BloodGroup = BloodGroup.UNKNOWN
    blood_group_verification_status: VerificationStatus = VerificationStatus.UNKNOWN

    additional_clinical_notes: str | None = None
    validation_warnings: list[str] = Field(default_factory=list, exclude=True)

    data_source: DataSource = DataSource.MANUAL
    verification_status: VerificationStatus = VerificationStatus.UNCONFIRMED
    is_simulated: bool = False
    simulation_disclaimer: str | None = None

    @field_validator("symptoms", "known_allergies", "relevant_medical_history")
    @classmethod
    def strip_empty_strings(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if item and item.strip()]

    @model_validator(mode="after")
    def validate_profile(self) -> "PatientEmergencyProfileCreate":
        warnings, eff_verif, eff_blood_verif = evaluate_clinical_warnings_and_downgrades(
            emergency_category=self.emergency_category,
            age_years=self.age_years,
            age_category=self.age_category,
            severity=self.severity,
            consciousness_status=self.consciousness_status,
            breathing_status=self.breathing_status,
            pregnancy_status=self.pregnancy_status,
            required_blood_group=self.required_blood_group,
            blood_group_verification_status=self.blood_group_verification_status,
            verification_status=self.verification_status,
        )
        self.validation_warnings = warnings
        self.verification_status = eff_verif
        self.blood_group_verification_status = eff_blood_verif
        return self


class PatientEmergencyProfileUpdate(BaseModel):
    emergency_category: EmergencyCategory | None = None
    age_years: Annotated[int, Field(ge=0, le=120)] | None = None
    age_category: AgeCategory | None = None

    chief_complaint: str | None = Field(default=None, min_length=3, max_length=255)
    symptoms: list[str] | None = None

    severity: EmergencySeverity | None = None
    consciousness_status: ConsciousnessStatus | None = None
    breathing_status: BreathingStatus | None = None
    pregnancy_status: PregnancyStatus | None = None

    known_allergies: list[str] | None = None
    allergies_verification_status: VerificationStatus | None = None
    relevant_medical_history: list[str] | None = None
    medical_history_verification_status: VerificationStatus | None = None

    suspected_clinical_requirements: list[str] | None = None
    patient_overrides: PatientOverrides | None = None

    requires_blood_bank: bool | None = None
    required_blood_group: BloodGroup | None = None
    blood_group_verification_status: VerificationStatus | None = None

    additional_clinical_notes: str | None = None
    data_source: DataSource | None = None
    verification_status: VerificationStatus | None = None


class PatientEmergencyProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    profile_code: str
    emergency_category: EmergencyCategory
    age_years: int | None
    age_category: AgeCategory
    chief_complaint: str
    symptoms: list[str]
    severity: EmergencySeverity
    consciousness_status: ConsciousnessStatus
    breathing_status: BreathingStatus
    pregnancy_status: PregnancyStatus
    known_allergies: list[str]
    allergies_verification_status: VerificationStatus
    relevant_medical_history: list[str]
    medical_history_verification_status: VerificationStatus
    suspected_clinical_requirements: list[str]
    mandatory_requirements: dict[str, list[str]]
    recommended_requirements: dict[str, list[str]]
    required_specialists: list[str]
    required_departments: list[str]
    required_equipment_infrastructure: list[str]
    patient_overrides: dict[str, list[str]]
    requires_blood_bank: bool
    required_blood_group: BloodGroup
    blood_group_verification_status: VerificationStatus
    additional_clinical_notes: str | None
    validation_warnings: list[str]
    data_source: DataSource
    verification_status: VerificationStatus
    is_simulated: bool
    simulation_disclaimer: str | None
    created_at: datetime
    updated_at: datetime


class PatientProfileListResponse(BaseModel):
    total: int
    items: list[PatientEmergencyProfileResponse]


class EmergencyCategoryInfoResponse(BaseModel):
    category: EmergencyCategory
    display_name: str
    description: str
    blood_bank_potentially_required: bool
    disclaimer: str


class CategoryRequirementsResponse(BaseModel):
    category: EmergencyCategory
    display_name: str
    description: str
    mandatory: dict[str, list[str]]
    recommended: dict[str, list[str]]
    blood_bank_potentially_required: bool
    disclaimer: str
