from uuid import uuid4

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.core.database import Base
from app.models.assessment import HospitalAssessment
from app.models.patient import PatientEmergencyProfile
from app.models.patient_enums import EmergencyCategory, VerificationStatus
from app.seeds.seed import seed_mumbai_hospitals, seed_patient_profiles
from app.services.fcaw.ranking import create_ranking_from_assessment


def _make_synthetic_assessment(
    db_session,
    *,
    patient_id,
    results: list[dict],
    eta_inputs: dict[str, float] | None = None,
) -> HospitalAssessment:
    assessment = HospitalAssessment(
        patient_profile_id=patient_id,
        emergency_category=EmergencyCategory.STROKE,
        weights_applied={
            "clinical_capability_fit": 30.0,
            "infrastructure_availability": 20.0,
            "travel_eta_suitability": 20.0,
            "staff_and_readiness": 15.0,
            "predicted_capacity_at_arrival": 10.0,
            "data_reliability": 5.0,
        },
        eta_inputs=eta_inputs or {},
        hospital_results=results,
        eligible_count=sum(1 for r in results if r["eligibility_status"] == "ELIGIBLE"),
        ineligible_count=sum(1 for r in results if r["eligibility_status"] == "INELIGIBLE"),
        unverified_count=sum(1 for r in results if r["eligibility_status"] == "UNVERIFIED"),
        complete_scores_count=sum(1 for r in results if r["is_complete"]),
        incomplete_scores_count=sum(1 for r in results if not r["is_complete"]),
    )
    db_session.add(assessment)
    db_session.commit()
    db_session.refresh(assessment)
    return assessment


def _make_patient(db_session, code: str = "PAT-RANK-01") -> PatientEmergencyProfile:
    p = PatientEmergencyProfile(
        profile_code=code,
        emergency_category=EmergencyCategory.STROKE,
        chief_complaint="Sudden weakness",
        recommended_requirements={"departments": ["Neurology"], "diagnostics": ["MRI"]},
        verification_status=VerificationStatus.CONFIRMED,
    )
    db_session.add(p)
    db_session.commit()
    db_session.refresh(p)
    return p


def _hosp_result(
    *,
    code: str,
    elig: str,
    score: float | None,
    is_complete: bool,
    freshness: str = "FRESH",
    confirmation: str = "CONFIRMED",
    source: str = "SIMULATED",
    matched_mand: list[str] | None = None,
    missing_mand: list[str] | None = None,
    rec_matches: list[str] | None = None,
    incomplete_reasons: list[str] | None = None,
) -> dict:
    return {
        "hospital_id": str(uuid4()),
        "hospital_code": code,
        "hospital_name": f"Hospital {code} (Simulated)",
        "is_simulated": True,
        "eligibility_status": elig,
        "overall_score": score,
        "is_complete": is_complete,
        "factor_scores": [
            {
                "factor_name": "clinical_capability_fit",
                "score": 90.0 if is_complete else None,
                "weight_pct": 30.0,
                "weighted_contribution": 27.0 if is_complete else None,
                "is_complete": is_complete,
                "reason": "Matched recommended capabilities.",
            },
            {
                "factor_name": "infrastructure_availability",
                "score": 40.0 if is_complete else None,
                "weight_pct": 20.0,
                "weighted_contribution": 8.0 if is_complete else None,
                "is_complete": is_complete,
                "reason": "Moderate bed availability.",
            },
        ],
        "matched_mandatory_requirements": matched_mand or ["CT Scan"],
        "missing_or_unavailable_requirements": missing_mand or [],
        "recommended_capability_matches": rec_matches or ["Neurology"],
        "data_source": source,
        "data_freshness": freshness,
        "confirmation_status": confirmation,
        "last_updated_at": "2026-12-18T14:00:00+00:00",
        "incomplete_reasons": incomplete_reasons or [],
        "explanation": "",
    }


def test_ranking_model_compiles_for_postgresql():
    pg_dialect = postgresql.dialect()
    table = Base.metadata.tables["hospital_rankings"]
    ddl = str(CreateTable(table).compile(dialect=pg_dialect))
    assert "CREATE TABLE hospital_rankings" in ddl
    assert "ordered_hospital_ids JSON NOT NULL" in ddl
    assert "summary JSON NOT NULL" in ddl


def test_ranking_order_tie_breakers_and_group_separation(db_session):
    patient = _make_patient(db_session, code="PAT-RANK-TIE")

    h_high = _hosp_result(code="H-HIGH", elig="ELIGIBLE", score=88.0, is_complete=True)
    h_tie_slow = _hosp_result(code="H-TIE-SLOW", elig="ELIGIBLE", score=75.0, is_complete=True)
    h_tie_fast_aging = _hosp_result(
        code="H-TIE-AGING", elig="ELIGIBLE", score=75.0, is_complete=True, freshness="AGING"
    )
    h_tie_fast_fresh = _hosp_result(
        code="H-TIE-FRESH", elig="ELIGIBLE", score=75.0, is_complete=True, freshness="FRESH"
    )
    h_incomplete = _hosp_result(
        code="H-INC",
        elig="ELIGIBLE",
        score=None,
        is_complete=False,
        incomplete_reasons=["Missing ETA"],
    )
    h_unverif = _hosp_result(
        code="H-UNV", elig="UNVERIFIED", score=None, is_complete=False, missing_mand=["CT Scan"]
    )
    h_inelig = _hosp_result(
        code="H-INE", elig="INELIGIBLE", score=None, is_complete=False, missing_mand=["CT Scan"]
    )

    eta_map = {
        h_high["hospital_id"]: 18.0,
        h_tie_slow["hospital_id"]: 25.0,
        h_tie_fast_aging["hospital_id"]: 12.0,
        h_tie_fast_fresh["hospital_id"]: 12.0,
    }
    assessment = _make_synthetic_assessment(
        db_session,
        patient_id=patient.id,
        results=[
            h_inelig,
            h_tie_slow,
            h_incomplete,
            h_tie_fast_aging,
            h_high,
            h_unverif,
            h_tie_fast_fresh,
        ],
        eta_inputs=eta_map,
    )

    ranking = create_ranking_from_assessment(db_session, assessment.id)

    # Group 1: ranked numerically by score DESC -> ETA ASC -> freshness -> confirmation
    ranked_codes = [e["hospital_code"] for e in ranking.ranked_eligible_complete]
    assert ranked_codes == ["H-HIGH", "H-TIE-FRESH", "H-TIE-AGING", "H-TIE-SLOW"]
    assert [e["rank"] for e in ranking.ranked_eligible_complete] == [1, 2, 3, 4]
    assert str(ranking.recommended_hospital_id) == h_high["hospital_id"]

    # Null-score eligible hospital is separated with rank=None
    assert len(ranking.eligible_incomplete) == 1
    assert ranking.eligible_incomplete[0]["hospital_code"] == "H-INC"
    assert ranking.eligible_incomplete[0]["rank"] is None

    # Unverified and Ineligible separated and never ranked
    assert [e["hospital_code"] for e in ranking.unverified_hospitals] == ["H-UNV"]
    assert [e["hospital_code"] for e in ranking.ineligible_hospitals] == ["H-INE"]

    # Summary counts
    assert ranking.summary["eligible_complete_count"] == 4
    assert ranking.summary["eligible_incomplete_count"] == 1
    assert ranking.summary["unverified_count"] == 1
    assert ranking.summary["ineligible_count"] == 1
    assert ranking.summary["human_review_required"] is True

    # Data-driven explanation checks
    top_exp = ranking.ranked_eligible_complete[0]["explanation"]
    assert top_exp["strongest_factors"][0]["factor_name"] == "clinical_capability_fit"
    assert top_exp["weakest_factors"][0]["factor_name"] == "infrastructure_availability"
    assert "MRI" in top_exp["recommended_capabilities_missing"]
    assert "18.0 min" in top_exp["explanation_text"]
    assert "not a guarantee of clinical outcome" in top_exp["explanation_text"]


def test_no_complete_eligible_hospital_returns_no_recommendation(db_session):
    patient = _make_patient(db_session, code="PAT-RANK-NONE")
    h_unverif = _hosp_result(code="H-U1", elig="UNVERIFIED", score=None, is_complete=False)
    h_inelig = _hosp_result(code="H-I1", elig="INELIGIBLE", score=None, is_complete=False)
    h_inc = _hosp_result(code="H-INC1", elig="ELIGIBLE", score=None, is_complete=False)

    assessment = _make_synthetic_assessment(
        db_session, patient_id=patient.id, results=[h_unverif, h_inelig, h_inc]
    )
    ranking = create_ranking_from_assessment(db_session, assessment.id)

    assert ranking.recommended_hospital_id is None
    assert ranking.ranked_eligible_complete == []
    assert ranking.summary["best_hospital_id"] is None
    assert "No fully scored eligible recommendation is available" in ranking.summary[
        "recommendation_message"
    ]


def test_ranking_api_endpoints_persistence_history_and_reproducibility(client, db_session):
    seed_mumbai_hospitals(db_session)
    seed_patient_profiles(db_session)

    profiles = client.get("/api/v1/patients/profiles").json()["items"]
    stroke_profile = next(p for p in profiles if p["emergency_category"] == "STROKE")
    hospitals = client.get("/api/v1/hospitals").json()["items"]
    eta_map = {h["id"]: 10.0 + idx for idx, h in enumerate(hospitals)}

    assess_res = client.post(
        f"/api/v1/matching/assess/{stroke_profile['id']}",
        json={"eta_minutes_by_hospital": eta_map},
    )
    assert assess_res.status_code == 201
    assessment_id = assess_res.json()["id"]

    # Create two rankings from the same assessment -> both persist & reproduce identical order
    r1_res = client.post(f"/api/v1/matching/rank/{assessment_id}")
    r2_res = client.post(f"/api/v1/matching/rank/{assessment_id}")
    assert r1_res.status_code == 201
    assert r2_res.status_code == 201

    r1 = r1_res.json()
    r2 = r2_res.json()
    assert r1["id"] != r2["id"]
    assert r1["ordered_hospital_ids"] == r2["ordered_hospital_ids"]

    # Retrieve ranking & explanations
    get_res = client.get(f"/api/v1/matching/rankings/{r1['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["assessment_id"] == assessment_id

    exp_res = client.get(f"/api/v1/matching/rankings/{r1['id']}/explanations")
    assert exp_res.status_code == 200
    exp_data = exp_res.json()
    assert len(exp_data["explanations"]) == 18
    assert exp_data["summary"]["human_review_required"] is True
