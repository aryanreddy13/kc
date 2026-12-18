from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.patient_enums import EmergencyCategory
from app.services.fcaw.eligibility import EligibilityStatus, RequirementAvailability
from app.services.fcaw.weights import FCAWWeights


class FactorScoreResponse(BaseModel):
    factor_name: str
    score: float | None
    weight_pct: float
    weighted_contribution: float | None
    is_complete: bool
    reason: str


class HospitalAssessmentItemResponse(BaseModel):
    hospital_id: str
    hospital_code: str
    hospital_name: str
    is_simulated: bool
    eligibility_status: EligibilityStatus
    overall_score: float | None
    is_complete: bool
    factor_scores: list[FactorScoreResponse]
    matched_mandatory_requirements: list[str]
    missing_or_unavailable_requirements: list[str]
    recommended_capability_matches: list[str]
    data_source: str | None
    data_freshness: str | None
    confirmation_status: str | None = None
    last_updated_at: str | None = None
    incomplete_reasons: list[str]
    explanation: str


class AssessmentRequest(BaseModel):
    eta_minutes_by_hospital: dict[UUID, float] = Field(default_factory=dict)
    weights_override: FCAWWeights | None = None


class AssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_profile_id: UUID
    emergency_category: EmergencyCategory
    weights_applied: dict[str, float]
    eta_inputs: dict[str, float]
    hospital_results: list[HospitalAssessmentItemResponse]
    eligible_count: int
    ineligible_count: int
    unverified_count: int
    complete_scores_count: int
    incomplete_scores_count: int
    disclaimer: str
    created_at: datetime


class EligibilityCheckDetailResponse(BaseModel):
    category: str
    name: str
    status: RequirementAvailability
    reason: str


class HospitalEligibilityDiagnosticResponse(BaseModel):
    hospital_id: str
    hospital_code: str
    hospital_name: str
    is_simulated: bool
    eligibility_status: EligibilityStatus
    matched_mandatory: list[str]
    unavailable_mandatory: list[str]
    unknown_or_stale_mandatory: list[str]
    summary_reason: str
    checks: list[EligibilityCheckDetailResponse]


class PatientEligibilityResponse(BaseModel):
    patient_profile_id: UUID
    emergency_category: EmergencyCategory
    eligible_count: int
    ineligible_count: int
    unverified_count: int
    hospitals: list[HospitalEligibilityDiagnosticResponse]
