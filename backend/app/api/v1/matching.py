from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, require_roles
from app.models.patient_enums import EmergencyCategory
from app.schemas.matching import (
    AssessmentRequest,
    AssessmentResponse,
    PatientEligibilityResponse,
)
from app.schemas.ranking import (
    HospitalRankingResponse,
    RankingExplanationsResponse,
)
from app.services.fcaw import assessment_service, ranking as ranking_service
from app.services.fcaw.weights import EmergencyWeightProfile, get_weight_profile

router = APIRouter(
    prefix="/matching",
    tags=["FCAW Suitability Matching"],
    dependencies=[Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN))],
)


@router.post(
    "/assess/{profile_id}",
    response_model=AssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assess hospital suitability for a patient emergency profile using FCAW",
)
def assess_hospitals(
    profile_id: UUID,
    payload: AssessmentRequest | None = None,
    db: Session = Depends(get_db),
) -> AssessmentResponse:
    assessment = assessment_service.create_fcaw_assessment(db, profile_id, payload)
    return AssessmentResponse.model_validate(assessment)


@router.get(
    "/assessments/{assessment_id}",
    response_model=AssessmentResponse,
    summary="Retrieve a persisted FCAW assessment by ID",
)
def get_assessment(
    assessment_id: UUID,
    db: Session = Depends(get_db),
) -> AssessmentResponse:
    assessment = assessment_service.get_assessment_or_404(db, assessment_id)
    return AssessmentResponse.model_validate(assessment)


@router.get(
    "/weights/{emergency_category}",
    response_model=EmergencyWeightProfile,
    summary="Get configured FCAW weight profile for an emergency category",
)
def get_weights_for_category(
    emergency_category: EmergencyCategory,
) -> EmergencyWeightProfile:
    return get_weight_profile(emergency_category)


@router.get(
    "/eligibility/{profile_id}",
    response_model=PatientEligibilityResponse,
    summary="Run Step 1 hard clinical eligibility filter without FCAW scoring",
)
def check_eligibility(
    profile_id: UUID,
    db: Session = Depends(get_db),
) -> PatientEligibilityResponse:
    return assessment_service.run_eligibility_check(db, profile_id)


@router.post(
    "/rank/{assessment_id}",
    response_model=HospitalRankingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and persist an explainable hospital ranking from an FCAW assessment",
)
def rank_assessment(
    assessment_id: UUID,
    db: Session = Depends(get_db),
) -> HospitalRankingResponse:
    ranking = ranking_service.create_ranking_from_assessment(db, assessment_id)
    return HospitalRankingResponse.model_validate(ranking)


@router.get(
    "/rankings/{ranking_id}",
    response_model=HospitalRankingResponse,
    summary="Retrieve a persisted hospital ranking by ID",
)
def get_ranking(
    ranking_id: UUID,
    db: Session = Depends(get_db),
) -> HospitalRankingResponse:
    ranking = ranking_service.get_ranking_or_404(db, ranking_id)
    return HospitalRankingResponse.model_validate(ranking)


@router.get(
    "/rankings/{ranking_id}/explanations",
    response_model=RankingExplanationsResponse,
    summary="Retrieve structured human-readable explanations for a ranking",
)
def get_ranking_explanations(
    ranking_id: UUID,
    db: Session = Depends(get_db),
) -> RankingExplanationsResponse:
    ranking = ranking_service.get_ranking_or_404(db, ranking_id)
    all_entries = (
        list(ranking.ranked_eligible_complete)
        + list(ranking.eligible_incomplete)
        + list(ranking.unverified_hospitals)
        + list(ranking.ineligible_hospitals)
    )
    return RankingExplanationsResponse(
        ranking_id=ranking.id,
        assessment_id=ranking.assessment_id,
        patient_profile_id=ranking.patient_profile_id,
        ranking_version=ranking.ranking_version,
        summary=ranking.summary,
        explanations=[entry["explanation"] for entry in all_entries],
        disclaimer=ranking.disclaimer,
    )
