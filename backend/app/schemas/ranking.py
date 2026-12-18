from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FactorHighlight(BaseModel):
    factor_name: str
    score: float
    weight_pct: float
    reason: str


class HospitalExplanationDetail(BaseModel):
    hospital_id: str
    hospital_code: str
    hospital_name: str
    is_simulated: bool
    rank: int | None = None
    group: str
    eligibility_status: str
    overall_score: float | None = None
    eta_minutes: float | None = None
    strongest_factors: list[FactorHighlight] = Field(default_factory=list)
    weakest_factors: list[FactorHighlight] = Field(default_factory=list)
    matched_mandatory_requirements: list[str] = Field(default_factory=list)
    unavailable_or_unverified_mandatory: list[str] = Field(default_factory=list)
    recommended_capabilities_available: list[str] = Field(default_factory=list)
    recommended_capabilities_missing: list[str] = Field(default_factory=list)
    data_source: str | None = None
    data_freshness: str | None = None
    confirmation_status: str | None = None
    readiness_timestamp: str | None = None
    incomplete_reasons: list[str] = Field(default_factory=list)
    explanation_text: str


class RankedHospitalEntry(BaseModel):
    rank: int | None = None
    hospital_id: str
    hospital_code: str
    hospital_name: str
    is_simulated: bool
    eligibility_status: str
    overall_score: float | None = None
    is_complete: bool
    eta_minutes: float | None = None
    data_source: str | None = None
    data_freshness: str | None = None
    confirmation_status: str | None = None
    readiness_timestamp: str | None = None
    factor_scores: list[dict] = Field(default_factory=list)
    incomplete_reasons: list[str] = Field(default_factory=list)
    explanation: HospitalExplanationDetail


class RecommendationSummary(BaseModel):
    best_hospital_id: str | None = None
    best_hospital_code: str | None = None
    best_hospital_name: str | None = None
    best_hospital_score: float | None = None
    best_hospital_eta_minutes: float | None = None
    eligible_complete_count: int
    eligible_incomplete_count: int
    unverified_count: int
    ineligible_count: int
    warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True
    human_review_reasons: list[str] = Field(default_factory=list)
    recommendation_message: str


class HospitalRankingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    patient_profile_id: UUID
    ranking_version: str
    ranking_rules: dict
    ordered_hospital_ids: list[str]
    recommended_hospital_id: UUID | None = None
    summary: RecommendationSummary
    ranked_eligible_complete: list[RankedHospitalEntry]
    eligible_incomplete: list[RankedHospitalEntry]
    unverified_hospitals: list[RankedHospitalEntry]
    ineligible_hospitals: list[RankedHospitalEntry]
    warnings: list[str]
    disclaimer: str
    created_at: datetime


class RankingExplanationsResponse(BaseModel):
    ranking_id: UUID
    assessment_id: UUID
    patient_profile_id: UUID
    ranking_version: str
    summary: RecommendationSummary
    explanations: list[HospitalExplanationDetail]
    disclaimer: str
