"""Individual FCAW scoring factor functions and explainable assessment builder.

DISCLAIMER:
Experimental prototype decision-support scoring only. Not clinically validated.
Scores do NOT represent survival probability, treatment success, or medical advice.
"""

from dataclasses import dataclass, field

from app.models.enums import ConfirmationStatus, DataFreshness, DataSource, EDStatus
from app.models.hospital import Hospital, HospitalReadiness
from app.models.patient import PatientEmergencyProfile
from app.services.fcaw.eligibility import (
    EligibilityResult,
    EligibilityStatus,
    RequirementAvailability,
    check_requirement,
    evaluate_hospital_eligibility,
)
from app.services.fcaw.weights import FCAWWeights


@dataclass(frozen=True)
class DataReliabilityAssumptions:
    """Configurable demonstration assumptions for data reliability scoring.

    NOTE: These numeric values are prototype demonstration assumptions only,
    NOT measured or clinically validated reliability metrics.
    """

    source_scores: dict[DataSource, float] = field(
        default_factory=lambda: {
            DataSource.LIVE: 100.0,
            DataSource.MANUAL: 80.0,
            DataSource.SIMULATED: 50.0,
        }
    )
    freshness_scores: dict[DataFreshness, float] = field(
        default_factory=lambda: {
            DataFreshness.FRESH: 100.0,
            DataFreshness.AGING: 60.0,
            DataFreshness.STALE: 0.0,
        }
    )
    confirmation_scores: dict[ConfirmationStatus, float] = field(
        default_factory=lambda: {
            ConfirmationStatus.CONFIRMED: 100.0,
            ConfirmationStatus.UNCONFIRMED: 40.0,
            ConfirmationStatus.DIVERTING: 0.0,
        }
    )
    source_weight: float = 0.4
    freshness_weight: float = 0.4
    confirmation_weight: float = 0.2


DEFAULT_RELIABILITY_ASSUMPTIONS = DataReliabilityAssumptions()


@dataclass
class FactorScore:
    factor_name: str
    score: float | None  # 0..100 or None if incomplete
    weight_pct: float
    weighted_contribution: float | None
    is_complete: bool
    reason: str


def score_clinical_capability_fit(
    hospital: Hospital,
    readiness: HospitalReadiness | None,
    patient: PatientEmergencyProfile,
) -> tuple[float | None, list[str], str]:
    """Score recommended clinical capability matches (0..100).

    Mandatory capabilities are already enforced by the hard eligibility filter.
    """
    if readiness is None or readiness.data_freshness == DataFreshness.STALE:
        return None, [], "Readiness is missing or STALE; capability fit incomplete."

    recommended = patient.recommended_requirements or {}
    rec_items: list[tuple[str, str]] = []
    for tier_key in ("departments", "specialists", "equipment", "infrastructure", "diagnostics"):
        for item in recommended.get(tier_key, []):
            rec_items.append((tier_key, item))

    if not rec_items:
        return 100.0, [], "No additional recommended capabilities beyond mandatory requirements."

    matched: list[str] = []
    for tier_key, item in rec_items:
        chk = check_requirement(hospital, readiness, tier_key, item)
        if chk.status == RequirementAvailability.AVAILABLE:
            matched.append(item)

    score = round((len(matched) / len(rec_items)) * 100.0, 2)
    return (
        score,
        matched,
        f"Matched {len(matched)}/{len(rec_items)} recommended capabilities.",
    )


def _extract_relevant_infrastructure(
    patient: PatientEmergencyProfile,
) -> list[tuple[str, float]]:
    """Extract patient-specific tracked infrastructure items with tier weights.

    Mandatory items receive weight 2.0; recommended/override-only items receive 1.0.
    """
    canonical_map = {
        "ICU Bed": "ICU Bed",
        "PICU / ICU Bed": "ICU Bed",
        "Emergency Bed": "Emergency Bed",
        "Ventilator": "Ventilator",
        "Pediatric Ventilator": "Ventilator",
        "Operation Theatre": "Operation Theatre",
        "Oxygen Supply": "Oxygen Supply",
    }

    mandatory = patient.mandatory_requirements or {}
    recommended = patient.recommended_requirements or {}
    overrides = patient.patient_overrides or {}

    mandatory_items = set(mandatory.get("equipment", [])) | set(
        mandatory.get("infrastructure", [])
    )
    recommended_items = set(recommended.get("equipment", [])) | set(
        recommended.get("infrastructure", [])
    )
    removed_items = set(overrides.get("remove_equipment_infrastructure", []))
    added_items = set(overrides.get("add_equipment_infrastructure", []))

    item_weights: dict[str, float] = {}
    for raw in (mandatory_items - removed_items):
        canon = canonical_map.get(raw)
        if canon:
            item_weights[canon] = max(item_weights.get(canon, 0.0), 2.0)

    for raw in ((recommended_items | added_items) - removed_items):
        canon = canonical_map.get(raw)
        if canon and canon not in item_weights:
            item_weights[canon] = 1.0

    return list(item_weights.items())


def score_infrastructure_availability(
    hospital: Hospital,
    readiness: HospitalReadiness | None,
    patient: PatientEmergencyProfile,
) -> tuple[float | None, str]:
    """Score ONLY infrastructure relevant to the patient's resolved requirements (0..100).

    Irrelevant hospital beds/equipment do not affect this score.
    Missing, STALE, or UNCONFIRMED readiness marks the factor incomplete.
    """
    if readiness is None or readiness.data_freshness == DataFreshness.STALE:
        return None, "Readiness is missing or STALE; infrastructure availability incomplete."
    if readiness.confirmation_status == ConfirmationStatus.UNCONFIRMED:
        return None, "Readiness is UNCONFIRMED; infrastructure availability incomplete."

    relevant = _extract_relevant_infrastructure(patient)
    if not relevant:
        return None, "No tracked infrastructure requirements resolved for this patient."

    weighted_sum = 0.0
    total_weight = 0.0
    details: list[str] = []

    for item_name, tier_weight in relevant:
        if item_name == "ICU Bed":
            if hospital.total_icu_beds <= 0:
                return None, "ICU Bed required/relevant but total_icu_beds is 0/missing."
            ratio = min(1.0, readiness.available_icu_beds / hospital.total_icu_beds)
            details.append(f"ICU {readiness.available_icu_beds}/{hospital.total_icu_beds}")
        elif item_name == "Emergency Bed":
            if hospital.total_emergency_beds <= 0:
                return None, "Emergency Bed required/relevant but total_emergency_beds is 0/missing."
            ratio = min(1.0, readiness.available_emergency_beds / hospital.total_emergency_beds)
            details.append(
                f"ED {readiness.available_emergency_beds}/{hospital.total_emergency_beds}"
            )
        elif item_name == "Ventilator":
            if hospital.total_ventilators <= 0:
                ratio = 0.0
                details.append("Vent 0/0")
            else:
                ratio = min(1.0, readiness.available_ventilators / hospital.total_ventilators)
                details.append(f"Vent {readiness.available_ventilators}/{hospital.total_ventilators}")
        elif item_name == "Operation Theatre":
            if hospital.total_operation_theatres <= 0:
                ratio = 0.0
                details.append("OT 0/0")
            else:
                ratio = min(
                    1.0,
                    readiness.available_operation_theatres / hospital.total_operation_theatres,
                )
                details.append(
                    f"OT {readiness.available_operation_theatres}/{hospital.total_operation_theatres}"
                )
        elif item_name == "Oxygen Supply":
            ratio = 1.0 if readiness.oxygen_available else 0.0
            details.append(f"O2={'yes' if readiness.oxygen_available else 'no'}")
        else:
            continue

        weighted_sum += ratio * tier_weight
        total_weight += tier_weight

    if total_weight <= 0:
        return None, "No scorable patient-relevant infrastructure items found."

    score = round((weighted_sum / total_weight) * 100.0, 2)
    return score, f"Patient-relevant infrastructure: {', '.join(details)}."


def score_travel_eta_suitability(
    eta_minutes: float | None,
    *,
    ideal_eta_minutes: float = 10.0,
    max_eta_minutes: float = 60.0,
) -> tuple[float | None, str]:
    """Score travel ETA suitability (0..100). Returns None if ETA is not supplied."""
    if eta_minutes is None:
        return None, "Travel ETA not supplied (routing is not integrated in Stage 4)."
    if eta_minutes < 0:
        return None, f"Invalid negative ETA ({eta_minutes} min)."
    if eta_minutes <= ideal_eta_minutes:
        return 100.0, f"ETA {eta_minutes:.1f} min is within ideal golden-hour window."
    if eta_minutes >= max_eta_minutes:
        return 0.0, f"ETA {eta_minutes:.1f} min exceeds {max_eta_minutes:.0f} min threshold."

    span = max_eta_minutes - ideal_eta_minutes
    score = round(((max_eta_minutes - eta_minutes) / span) * 100.0, 2)
    return (
        score,
        f"ETA {eta_minutes:.1f} min scored on {ideal_eta_minutes:.0f}-{max_eta_minutes:.0f} min scale.",
    )


def score_staff_and_readiness(
    hospital: Hospital,
    readiness: HospitalReadiness | None,
) -> tuple[float | None, str]:
    """Score ED status, team readiness, response time, and confirmation (0..100)."""
    if readiness is None or readiness.data_freshness == DataFreshness.STALE:
        return None, "Readiness is missing or STALE; staff readiness incomplete."
    if readiness.confirmation_status == ConfirmationStatus.UNCONFIRMED:
        return None, "Hospital readiness is UNCONFIRMED; not treated as ready."
    if (
        hospital.ed_status == EDStatus.CLOSED
        or readiness.confirmation_status == ConfirmationStatus.DIVERTING
    ):
        return 0.0, "Hospital ED is CLOSED or DIVERTING."

    ed_pts = 30.0 if hospital.ed_status == EDStatus.OPEN else 15.0
    team_pts = 30.0 if readiness.emergency_team_ready else 0.0
    resp_mins = readiness.specialist_response_time_mins
    resp_pts = max(0.0, min(25.0, ((30.0 - min(30, resp_mins)) / 30.0) * 25.0))
    doc_pts = min(15.0, readiness.on_duty_doctors * 1.5)
    score = round(min(100.0, ed_pts + team_pts + resp_pts + doc_pts), 2)
    return (
        score,
        f"ED={hospital.ed_status.value}, team_ready={readiness.emergency_team_ready}, "
        f"specialist_resp={resp_mins}m, doctors={readiness.on_duty_doctors}.",
    )


def score_predicted_capacity_at_arrival(
    readiness: HospitalReadiness | None,
) -> tuple[float | None, str]:
    """Score predicted occupancy at arrival (0..100).

    Semantics: `predicted_capacity_at_arrival_pct` represents **predicted occupancy**
    at arrival (`(occupied_beds + incoming_patients) / total_beds * 100`), where
    0% = completely empty (100% free) and 100% = fully occupied (0% free).
    Therefore, score = clamp(100.0 - predicted_occupancy_pct, 0.0, 100.0).
    """
    if readiness is None or readiness.data_freshness == DataFreshness.STALE:
        return None, "Readiness is missing or STALE; predicted capacity incomplete."
    if readiness.predicted_capacity_at_arrival_pct is None:
        return None, "Predicted occupancy at arrival is missing."

    occ = readiness.predicted_capacity_at_arrival_pct
    score = round(max(0.0, min(100.0, 100.0 - occ)), 2)
    return score, f"Predicted occupancy at arrival: {occ:.1f}% (inverse suitability={score})."


def score_data_reliability(
    hospital: Hospital,
    readiness: HospitalReadiness | None,
    *,
    assumptions: DataReliabilityAssumptions = DEFAULT_RELIABILITY_ASSUMPTIONS,
) -> tuple[float | None, str]:
    """Score data reliability using configurable prototype demonstration assumptions."""
    if readiness is None:
        return None, "No readiness record available."

    src_pt = assumptions.source_scores[readiness.data_source]
    fr_pt = assumptions.freshness_scores[readiness.data_freshness]
    cf_pt = assumptions.confirmation_scores[readiness.confirmation_status]
    score = round(
        assumptions.source_weight * src_pt
        + assumptions.freshness_weight * fr_pt
        + assumptions.confirmation_weight * cf_pt,
        2,
    )
    sim_tag = " [SIMULATED]" if hospital.is_simulated else ""
    return (
        score,
        f"Source={readiness.data_source.value}{sim_tag}, "
        f"freshness={readiness.data_freshness.value}, "
        f"confirmation={readiness.confirmation_status.value} "
        "(prototype demonstration assumption).",
    )


def assess_hospital_for_patient(
    hospital: Hospital,
    readiness: HospitalReadiness | None,
    patient: PatientEmergencyProfile,
    weights: FCAWWeights,
    eta_minutes: float | None = None,
) -> dict:
    """Run Step 1 (Eligibility Filter) and Step 2 (FCAW Scoring if ELIGIBLE)."""
    eligibility: EligibilityResult = evaluate_hospital_eligibility(
        hospital, readiness, patient
    )

    data_source = readiness.data_source.value if readiness else None
    data_freshness = readiness.data_freshness.value if readiness else None
    confirmation_status = readiness.confirmation_status.value if readiness else None
    last_updated_at = (
        readiness.last_updated_at.isoformat()
        if readiness and readiness.last_updated_at
        else None
    )

    if eligibility.status != EligibilityStatus.ELIGIBLE:
        return {
            "hospital_id": str(hospital.id),
            "hospital_code": hospital.hospital_code,
            "hospital_name": hospital.name,
            "is_simulated": hospital.is_simulated,
            "eligibility_status": eligibility.status.value,
            "overall_score": None,
            "is_complete": False,
            "factor_scores": [],
            "matched_mandatory_requirements": eligibility.matched_mandatory,
            "missing_or_unavailable_requirements": (
                eligibility.unavailable_mandatory + eligibility.unknown_or_stale_mandatory
            ),
            "recommended_capability_matches": [],
            "data_source": data_source,
            "data_freshness": data_freshness,
            "confirmation_status": confirmation_status,
            "last_updated_at": last_updated_at,
            "incomplete_reasons": [eligibility.summary_reason],
            "explanation": (
                f"{hospital.name} was NOT scored because eligibility is "
                f"{eligibility.status.value}. {eligibility.summary_reason}"
            ),
        }

    # Step 2: Score ELIGIBLE hospital across all 6 FCAW factors
    cap_score, rec_matches, cap_reason = score_clinical_capability_fit(
        hospital, readiness, patient
    )
    infra_score, infra_reason = score_infrastructure_availability(
        hospital, readiness, patient
    )
    eta_score, eta_reason = score_travel_eta_suitability(eta_minutes)
    staff_score, staff_reason = score_staff_and_readiness(hospital, readiness)
    pred_score, pred_reason = score_predicted_capacity_at_arrival(readiness)
    rel_score, rel_reason = score_data_reliability(hospital, readiness)

    raw_factors = [
        ("clinical_capability_fit", cap_score, weights.clinical_capability_fit, cap_reason),
        (
            "infrastructure_availability",
            infra_score,
            weights.infrastructure_availability,
            infra_reason,
        ),
        ("travel_eta_suitability", eta_score, weights.travel_eta_suitability, eta_reason),
        ("staff_and_readiness", staff_score, weights.staff_and_readiness, staff_reason),
        (
            "predicted_capacity_at_arrival",
            pred_score,
            weights.predicted_capacity_at_arrival,
            pred_reason,
        ),
        ("data_reliability", rel_score, weights.data_reliability, rel_reason),
    ]

    factor_dicts: list[dict] = []
    incomplete_reasons: list[str] = []
    total_weighted = 0.0

    for fname, fscore, fweight, freason in raw_factors:
        if fscore is None:
            incomplete_reasons.append(f"{fname}: {freason}")
            contrib = None
            complete = False
        else:
            contrib = round((fscore * fweight) / 100.0, 2)
            total_weighted += contrib
            complete = True

        factor_dicts.append(
            {
                "factor_name": fname,
                "score": fscore,
                "weight_pct": fweight,
                "weighted_contribution": contrib,
                "is_complete": complete,
                "reason": freason,
            }
        )

    is_complete = len(incomplete_reasons) == 0
    overall_score = round(total_weighted, 2) if is_complete else None

    sim_note = " (SIMULATED DATA)" if hospital.is_simulated else ""
    if is_complete:
        explanation = (
            f"{hospital.name}{sim_note} is ELIGIBLE with prototype FCAW score "
            f"{overall_score}/100.0 (not a clinical guarantee). {cap_reason} {eta_reason}"
        )
    else:
        explanation = (
            f"{hospital.name}{sim_note} is ELIGIBLE, but FCAW scoring is INCOMPLETE "
            f"due to: {'; '.join(incomplete_reasons)}"
        )

    return {
        "hospital_id": str(hospital.id),
        "hospital_code": hospital.hospital_code,
        "hospital_name": hospital.name,
        "is_simulated": hospital.is_simulated,
        "eligibility_status": eligibility.status.value,
        "overall_score": overall_score,
        "is_complete": is_complete,
        "factor_scores": factor_dicts,
        "matched_mandatory_requirements": eligibility.matched_mandatory,
        "missing_or_unavailable_requirements": [],
        "recommended_capability_matches": rec_matches,
        "data_source": data_source,
        "data_freshness": data_freshness,
        "confirmation_status": confirmation_status,
        "last_updated_at": last_updated_at,
        "incomplete_reasons": incomplete_reasons,
        "explanation": explanation,
    }
