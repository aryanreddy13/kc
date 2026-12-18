"""Explainable hospital ranking and recommendation engine (Stage 5).

DISCLAIMER:
Prototype decision-support ranking only. Not a clinical recommendation or
guarantee of treatment outcome. Human dispatcher review is required.
"""

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.assessment import HospitalAssessment
from app.models.patient import PatientEmergencyProfile
from app.models.patient_enums import VerificationStatus
from app.models.ranking import HospitalRanking
from app.services.fcaw.assessment_service import get_assessment_or_404
from app.services.patient_service import get_patient_profile_or_404

RANKING_VERSION = "stage5-fcaw-rank-v1.0.0"

RANKING_RULES = {
    "version": RANKING_VERSION,
    "group_order": [
        "1_ELIGIBLE_COMPLETE (ranked numerically)",
        "2_ELIGIBLE_INCOMPLETE (unranked, displayed separately)",
        "3_UNVERIFIED (unranked, never recommended)",
        "4_INELIGIBLE (unranked, never recommended)",
    ],
    "tie_breakers_within_eligible_complete": [
        "1. overall_score DESC",
        "2. eta_minutes ASC (only when supplied in assessment.eta_inputs)",
        "3. data_freshness (FRESH > AGING > STALE)",
        "4. confirmation_status (CONFIRMED > UNCONFIRMED > DIVERTING)",
        "5. hospital_code ASC",
    ],
    "null_score_policy": "Null scores are never treated as zero and never ranked.",
}

_FRESHNESS_ORDER = {"FRESH": 0, "AGING": 1, "STALE": 2}
_CONFIRMATION_ORDER = {"CONFIRMED": 0, "UNCONFIRMED": 1, "DIVERTING": 2}


def _all_recommended_names(patient: PatientEmergencyProfile) -> list[str]:
    rec = patient.recommended_requirements or {}
    names: list[str] = []
    for tier in ("departments", "specialists", "equipment", "infrastructure", "diagnostics"):
        for item in rec.get(tier, []):
            if item not in names:
                names.append(item)
    return names


def _build_explanation(
    item: dict,
    *,
    group_name: str,
    rank: int | None,
    eta_minutes: float | None,
    all_recommended: list[str],
) -> dict:
    elig = item["eligibility_status"]
    score = item.get("overall_score")
    sim_tag = " [SIMULATED]" if item.get("is_simulated") else ""
    src = item.get("data_source") or "UNKNOWN"
    fresh = item.get("data_freshness") or "UNKNOWN"
    conf = item.get("confirmation_status") or "UNKNOWN"
    ts = item.get("last_updated_at") or "unknown timestamp"

    scored_factors = [
        f
        for f in item.get("factor_scores", [])
        if f.get("is_complete") and f.get("score") is not None
    ]
    sorted_desc = sorted(scored_factors, key=lambda f: (-f["score"], f["factor_name"]))
    sorted_asc = sorted(scored_factors, key=lambda f: (f["score"], f["factor_name"]))

    strongest = [
        {
            "factor_name": f["factor_name"],
            "score": f["score"],
            "weight_pct": f["weight_pct"],
            "reason": f["reason"],
        }
        for f in sorted_desc[:2]
    ]
    weakest = [
        {
            "factor_name": f["factor_name"],
            "score": f["score"],
            "weight_pct": f["weight_pct"],
            "reason": f["reason"],
        }
        for f in sorted_asc[:2]
    ]

    rec_avail = list(item.get("recommended_capability_matches", []))
    rec_missing = [r for r in all_recommended if r not in rec_avail]
    matched_mand = list(item.get("matched_mandatory_requirements", []))
    failed_mand = list(item.get("missing_or_unavailable_requirements", []))
    incomplete_reasons = list(item.get("incomplete_reasons", []))

    parts: list[str] = []
    if rank is not None:
        parts.append(
            f"Rank #{rank}: {item['hospital_name']}{sim_tag} is ELIGIBLE with "
            f"prototype FCAW suitability score {score}/100.0."
        )
    elif elig == "ELIGIBLE":
        parts.append(
            f"{item['hospital_name']}{sim_tag} is ELIGIBLE, but has an INCOMPLETE "
            f"assessment (no numeric rank assigned)."
        )
    elif elig == "UNVERIFIED":
        parts.append(
            f"{item['hospital_name']}{sim_tag} is UNVERIFIED and NOT eligible for "
            f"recommendation."
        )
    else:
        parts.append(
            f"{item['hospital_name']}{sim_tag} is INELIGIBLE and NOT eligible for "
            f"recommendation."
        )

    if matched_mand:
        parts.append(f"Confirmed mandatory capabilities: {', '.join(matched_mand)}.")
    if failed_mand:
        parts.append(f"Unavailable/unverified mandatory items: {', '.join(failed_mand)}.")
    if strongest:
        top_str = ", ".join(f"{f['factor_name']} ({f['score']}/100)" for f in strongest)
        parts.append(f"Strongest factors: {top_str}.")
    if weakest:
        low_str = ", ".join(f"{f['factor_name']} ({f['score']}/100)" for f in weakest)
        parts.append(f"Weakest factors: {low_str}.")
    if rec_avail:
        parts.append(f"Recommended capabilities available: {', '.join(rec_avail)}.")
    if rec_missing and elig == "ELIGIBLE":
        parts.append(f"Recommended capabilities not confirmed: {', '.join(rec_missing)}.")
    if eta_minutes is not None:
        parts.append(f"Supplied ETA: {eta_minutes:.1f} min.")
    if incomplete_reasons:
        parts.append(f"Incomplete/diagnostic reasons: {'; '.join(incomplete_reasons)}.")

    parts.append(
        f"Data provenance: source={src}, freshness={fresh}, confirmation={conf}, "
        f"updated_at={ts}. Prototype decision-support only; not a guarantee of clinical outcome."
    )

    return {
        "hospital_id": item["hospital_id"],
        "hospital_code": item["hospital_code"],
        "hospital_name": item["hospital_name"],
        "is_simulated": item["is_simulated"],
        "rank": rank,
        "group": group_name,
        "eligibility_status": elig,
        "overall_score": score,
        "eta_minutes": eta_minutes,
        "strongest_factors": strongest,
        "weakest_factors": weakest,
        "matched_mandatory_requirements": matched_mand,
        "unavailable_or_unverified_mandatory": failed_mand,
        "recommended_capabilities_available": rec_avail,
        "recommended_capabilities_missing": rec_missing,
        "data_source": src,
        "data_freshness": fresh,
        "confirmation_status": conf,
        "readiness_timestamp": ts,
        "incomplete_reasons": incomplete_reasons,
        "explanation_text": " ".join(parts),
    }


def _to_ranked_entry(
    item: dict,
    *,
    group_name: str,
    rank: int | None,
    eta_minutes: float | None,
    all_recommended: list[str],
) -> dict:
    explanation = _build_explanation(
        item,
        group_name=group_name,
        rank=rank,
        eta_minutes=eta_minutes,
        all_recommended=all_recommended,
    )
    return {
        "rank": rank,
        "hospital_id": item["hospital_id"],
        "hospital_code": item["hospital_code"],
        "hospital_name": item["hospital_name"],
        "is_simulated": item["is_simulated"],
        "eligibility_status": item["eligibility_status"],
        "overall_score": item.get("overall_score"),
        "is_complete": item["is_complete"],
        "eta_minutes": eta_minutes,
        "data_source": item.get("data_source"),
        "data_freshness": item.get("data_freshness"),
        "confirmation_status": item.get("confirmation_status"),
        "readiness_timestamp": item.get("last_updated_at"),
        "factor_scores": item.get("factor_scores", []),
        "incomplete_reasons": item.get("incomplete_reasons", []),
        "explanation": explanation,
    }


def create_ranking_from_assessment(db: Session, assessment_id: UUID) -> HospitalRanking:
    """Rank hospitals from a persisted FCAW assessment and store an immutable audit record."""
    assessment: HospitalAssessment = get_assessment_or_404(db, assessment_id)
    patient: PatientEmergencyProfile = get_patient_profile_or_404(
        db, assessment.patient_profile_id
    )
    all_recommended = _all_recommended_names(patient)
    eta_inputs: dict[str, float] = assessment.eta_inputs or {}

    elig_complete_raw: list[dict] = []
    elig_incomplete_raw: list[dict] = []
    unverified_raw: list[dict] = []
    ineligible_raw: list[dict] = []

    for item in assessment.hospital_results:
        status_val = item["eligibility_status"]
        if status_val == "ELIGIBLE":
            if item.get("is_complete") and item.get("overall_score") is not None:
                elig_complete_raw.append(item)
            else:
                elig_incomplete_raw.append(item)
        elif status_val == "UNVERIFIED":
            unverified_raw.append(item)
        else:
            ineligible_raw.append(item)

    def _complete_sort_key(entry: dict) -> tuple:
        score = entry["overall_score"]
        eta_val = eta_inputs.get(entry["hospital_id"])
        eta_sort = eta_val if eta_val is not None else float("inf")
        fresh_rank = _FRESHNESS_ORDER.get(entry.get("data_freshness") or "", 3)
        conf_rank = _CONFIRMATION_ORDER.get(entry.get("confirmation_status") or "", 3)
        return (-score, eta_sort, fresh_rank, conf_rank, entry["hospital_code"])

    elig_complete_raw.sort(key=_complete_sort_key)

    ranked_eligible_complete = [
        _to_ranked_entry(
            item,
            group_name="ELIGIBLE_COMPLETE",
            rank=idx + 1,
            eta_minutes=eta_inputs.get(item["hospital_id"]),
            all_recommended=all_recommended,
        )
        for idx, item in enumerate(elig_complete_raw)
    ]
    eligible_incomplete = [
        _to_ranked_entry(
            item,
            group_name="ELIGIBLE_INCOMPLETE",
            rank=None,
            eta_minutes=eta_inputs.get(item["hospital_id"]),
            all_recommended=all_recommended,
        )
        for item in elig_incomplete_raw
    ]
    unverified_hospitals = [
        _to_ranked_entry(
            item,
            group_name="UNVERIFIED",
            rank=None,
            eta_minutes=eta_inputs.get(item["hospital_id"]),
            all_recommended=all_recommended,
        )
        for item in unverified_raw
    ]
    ineligible_hospitals = [
        _to_ranked_entry(
            item,
            group_name="INELIGIBLE",
            rank=None,
            eta_minutes=eta_inputs.get(item["hospital_id"]),
            all_recommended=all_recommended,
        )
        for item in ineligible_raw
    ]

    warnings: list[str] = []
    human_review_reasons: list[str] = [
        "Prototype decision-support ranking requires dispatcher confirmation."
    ]

    if patient.verification_status != VerificationStatus.CONFIRMED:
        warnings.append(
            f"Patient profile verification_status is {patient.verification_status.value}."
        )
        human_review_reasons.append("Patient emergency profile is not CONFIRMED.")

    if patient.validation_warnings:
        warnings.extend(patient.validation_warnings)
        human_review_reasons.append("Patient profile has intake validation warnings.")

    best = ranked_eligible_complete[0] if ranked_eligible_complete else None
    if best is None:
        warnings.append("No fully scored eligible hospital is available.")
        human_review_reasons.append("No fully scored eligible hospital exists.")
        recommended_id = None
        rec_msg = (
            "No fully scored eligible recommendation is available. "
            "Human dispatcher review is required."
        )
    else:
        recommended_id = UUID(best["hospital_id"])
        if best.get("is_simulated"):
            warnings.append(
                f"Top-ranked hospital {best['hospital_name']} uses SIMULATED data."
            )
        if best.get("data_freshness") == "AGING":
            warnings.append(
                f"Top-ranked hospital {best['hospital_name']} has AGING readiness data."
            )
        rec_msg = (
            f"Top prototype-ranked eligible hospital: {best['hospital_name']} "
            f"(FCAW score {best['overall_score']}/100.0). "
            "Not a clinical guarantee; dispatcher review required."
        )

    summary = {
        "best_hospital_id": best["hospital_id"] if best else None,
        "best_hospital_code": best["hospital_code"] if best else None,
        "best_hospital_name": best["hospital_name"] if best else None,
        "best_hospital_score": best["overall_score"] if best else None,
        "best_hospital_eta_minutes": best["eta_minutes"] if best else None,
        "eligible_complete_count": len(ranked_eligible_complete),
        "eligible_incomplete_count": len(eligible_incomplete),
        "unverified_count": len(unverified_hospitals),
        "ineligible_count": len(ineligible_hospitals),
        "warnings": warnings,
        "human_review_required": True,
        "human_review_reasons": human_review_reasons,
        "recommendation_message": rec_msg,
    }

    ordered_ids = [entry["hospital_id"] for entry in ranked_eligible_complete]

    ranking = HospitalRanking(
        assessment_id=assessment.id,
        patient_profile_id=patient.id,
        ranking_version=RANKING_VERSION,
        ranking_rules=RANKING_RULES,
        ordered_hospital_ids=ordered_ids,
        recommended_hospital_id=recommended_id,
        summary=summary,
        ranked_eligible_complete=ranked_eligible_complete,
        eligible_incomplete=eligible_incomplete,
        unverified_hospitals=unverified_hospitals,
        ineligible_hospitals=ineligible_hospitals,
        warnings=warnings,
    )
    db.add(ranking)
    db.commit()
    db.refresh(ranking)
    return ranking


def get_ranking_or_404(db: Session, ranking_id: UUID) -> HospitalRanking:
    ranking = db.scalar(select(HospitalRanking).where(HospitalRanking.id == ranking_id))
    if ranking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Hospital ranking '{ranking_id}' not found.",
        )
    return ranking
