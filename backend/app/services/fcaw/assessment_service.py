from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.assessment import HospitalAssessment
from app.models.hospital import Hospital
from app.schemas.matching import (
    AssessmentRequest,
    EligibilityCheckDetailResponse,
    HospitalEligibilityDiagnosticResponse,
    PatientEligibilityResponse,
)
from app.services.fcaw.eligibility import EligibilityStatus, evaluate_hospital_eligibility
from app.services.fcaw.scoring import assess_hospital_for_patient
from app.services.fcaw.weights import get_weight_profile
from app.services.hospital_service import refresh_readiness_freshness
from app.services.patient_service import get_patient_profile_or_404


def run_eligibility_check(db: Session, profile_id: UUID) -> PatientEligibilityResponse:
    """Run Step 1 hard clinical eligibility filter across all hospitals."""
    patient = get_patient_profile_or_404(db, profile_id)
    hospitals = list(
        db.scalars(
            select(Hospital)
            .options(selectinload(Hospital.readiness))
            .order_by(Hospital.hospital_code)
        ).all()
    )

    diagnostics: list[HospitalEligibilityDiagnosticResponse] = []
    eligible = 0
    ineligible = 0
    unverified = 0

    for h in hospitals:
        r = refresh_readiness_freshness(h.readiness)
        res = evaluate_hospital_eligibility(h, r, patient)
        if res.status == EligibilityStatus.ELIGIBLE:
            eligible += 1
        elif res.status == EligibilityStatus.INELIGIBLE:
            ineligible += 1
        else:
            unverified += 1

        diagnostics.append(
            HospitalEligibilityDiagnosticResponse(
                hospital_id=str(h.id),
                hospital_code=h.hospital_code,
                hospital_name=h.name,
                is_simulated=h.is_simulated,
                eligibility_status=res.status,
                matched_mandatory=res.matched_mandatory,
                unavailable_mandatory=res.unavailable_mandatory,
                unknown_or_stale_mandatory=res.unknown_or_stale_mandatory,
                summary_reason=res.summary_reason,
                checks=[
                    EligibilityCheckDetailResponse(
                        category=c.category,
                        name=c.name,
                        status=c.status,
                        reason=c.reason,
                    )
                    for c in res.checks
                ],
            )
        )

    return PatientEligibilityResponse(
        patient_profile_id=patient.id,
        emergency_category=patient.emergency_category,
        eligible_count=eligible,
        ineligible_count=ineligible,
        unverified_count=unverified,
        hospitals=diagnostics,
    )


def create_fcaw_assessment(
    db: Session, profile_id: UUID, request: AssessmentRequest | None = None
) -> HospitalAssessment:
    """Evaluate all hospitals for a patient profile and persist the audit assessment."""
    req = request or AssessmentRequest()
    patient = get_patient_profile_or_404(db, profile_id)
    weight_profile = get_weight_profile(patient.emergency_category)
    weights = req.weights_override or weight_profile.weights

    hospitals = list(
        db.scalars(
            select(Hospital)
            .options(selectinload(Hospital.readiness))
            .order_by(Hospital.hospital_code)
        ).all()
    )

    results: list[dict] = []
    eligible_count = 0
    ineligible_count = 0
    unverified_count = 0
    complete_scores_count = 0
    incomplete_scores_count = 0

    for h in hospitals:
        r = refresh_readiness_freshness(h.readiness)
        eta_min = req.eta_minutes_by_hospital.get(h.id)
        item = assess_hospital_for_patient(h, r, patient, weights, eta_minutes=eta_min)
        results.append(item)

        if item["eligibility_status"] == EligibilityStatus.ELIGIBLE.value:
            eligible_count += 1
        elif item["eligibility_status"] == EligibilityStatus.INELIGIBLE.value:
            ineligible_count += 1
        else:
            unverified_count += 1

        if item["is_complete"]:
            complete_scores_count += 1
        else:
            incomplete_scores_count += 1

    # Order: ELIGIBLE with complete score desc -> ELIGIBLE incomplete -> UNVERIFIED -> INELIGIBLE
    def _sort_key(entry: dict) -> tuple[int, float]:
        elig = entry["eligibility_status"]
        if elig == EligibilityStatus.ELIGIBLE.value:
            if entry["overall_score"] is not None:
                return (0, -entry["overall_score"])
            return (1, 0.0)
        if elig == EligibilityStatus.UNVERIFIED.value:
            return (2, 0.0)
        return (3, 0.0)

    results.sort(key=_sort_key)

    assessment = HospitalAssessment(
        patient_profile_id=patient.id,
        emergency_category=patient.emergency_category,
        weights_applied=weights.model_dump(),
        eta_inputs={str(k): v for k, v in req.eta_minutes_by_hospital.items()},
        hospital_results=results,
        eligible_count=eligible_count,
        ineligible_count=ineligible_count,
        unverified_count=unverified_count,
        complete_scores_count=complete_scores_count,
        incomplete_scores_count=incomplete_scores_count,
    )
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    return assessment


def get_assessment_or_404(db: Session, assessment_id: UUID) -> HospitalAssessment:
    assessment = db.scalar(
        select(HospitalAssessment).where(HospitalAssessment.id == assessment_id)
    )
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Assessment '{assessment_id}' not found.",
        )
    return assessment
