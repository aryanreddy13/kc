"""Configurable FCAW weights and emergency-specific weight profiles.

DISCLAIMER:
All weights are experimental prototype defaults awaiting clinician review.
They are NOT clinically validated and do not represent survival probability.
"""

from pydantic import BaseModel, Field, model_validator

from app.models.patient_enums import EmergencyCategory

WEIGHT_PROFILE_DISCLAIMER = (
    "PROTOTYPE DEFAULT WEIGHTS - AWAITING CLINICIAN REVIEW. "
    "Not clinically validated."
)


class FCAWWeights(BaseModel):
    """Configurable percentage weights (must be non-negative and sum to 100%)."""

    clinical_capability_fit: float = Field(default=30.0, ge=0.0, le=100.0)
    infrastructure_availability: float = Field(default=20.0, ge=0.0, le=100.0)
    travel_eta_suitability: float = Field(default=20.0, ge=0.0, le=100.0)
    staff_and_readiness: float = Field(default=15.0, ge=0.0, le=100.0)
    predicted_capacity_at_arrival: float = Field(default=10.0, ge=0.0, le=100.0)
    data_reliability: float = Field(default=5.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def validate_sum_is_100(self) -> "FCAWWeights":
        total = (
            self.clinical_capability_fit
            + self.infrastructure_availability
            + self.travel_eta_suitability
            + self.staff_and_readiness
            + self.predicted_capacity_at_arrival
            + self.data_reliability
        )
        if abs(total - 100.0) > 1e-6:
            raise ValueError(
                f"FCAW weights must sum to 100.0% (got {total:.4f}%)."
            )
        return self


class EmergencyWeightProfile(BaseModel):
    emergency_category: EmergencyCategory
    weights: FCAWWeights
    is_prototype_default: bool = True
    disclaimer: str = WEIGHT_PROFILE_DISCLAIMER


DEFAULT_FCAW_WEIGHTS = FCAWWeights()

EMERGENCY_WEIGHT_PROFILES: dict[EmergencyCategory, EmergencyWeightProfile] = {
    category: EmergencyWeightProfile(
        emergency_category=category,
        weights=FCAWWeights(),
        is_prototype_default=True,
        disclaimer=WEIGHT_PROFILE_DISCLAIMER,
    )
    for category in EmergencyCategory
}


def get_weight_profile(category: EmergencyCategory) -> EmergencyWeightProfile:
    """Return the configured FCAW weight profile for an emergency category."""
    return EMERGENCY_WEIGHT_PROFILES[category]
