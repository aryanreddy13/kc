from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.core.database import Base
from app.models.enums import (
    ConfirmationStatus,
    DataFreshness,
    DataSource,
    EDStatus,
    MumbaiZone,
    OwnershipType,
)
from app.models.patient_enums import EmergencyCategory, VerificationStatus
from app.schemas.hospital import HospitalCreate, HospitalReadinessCreate
from app.schemas.patient import PatientEmergencyProfileCreate, PatientOverrides
from app.seeds.seed import seed_mumbai_hospitals, seed_patient_profiles
from app.services.fcaw.eligibility import (
    EligibilityStatus,
    RequirementAvailability,
    evaluate_hospital_eligibility,
)
from app.services.fcaw.scoring import (
    assess_hospital_for_patient,
    score_clinical_capability_fit,
    score_data_reliability,
    score_infrastructure_availability,
    score_predicted_capacity_at_arrival,
    score_staff_and_readiness,
    score_travel_eta_suitability,
)
from app.services.fcaw.weights import (
    DEFAULT_FCAW_WEIGHTS,
    EMERGENCY_WEIGHT_PROFILES,
    FCAWWeights,
)
from app.services.hospital_service import create_hospital
from app.services.patient_service import create_patient_profile


def _make_hospital(
    db_session,
    *,
    code: str,
    has_ct: bool = True,
    ed_status: EDStatus = EDStatus.OPEN,
    icu_avail: int = 5,
    ed_avail: int = 5,
    confirmation: ConfirmationStatus = ConfirmationStatus.CONFIRMED,
    last_updated_at: datetime | None = None,
    specialists: dict[str, int] | None = None,
    is_simulated: bool = True,
    data_source: DataSource = DataSource.SIMULATED,
):
    return create_hospital(
        db_session,
        HospitalCreate(
            hospital_code=code,
            name=f"Hospital {code}",
            address="Test Address, Mumbai",
            zone=MumbaiZone.CENTRAL_MUMBAI,
            latitude=19.01,
            longitude=72.84,
            ownership_type=OwnershipType.PRIVATE,
            contact_phone="+91-22-5550-0000",
            emergency_contact_phone="+91-22-5550-0001",
            contact_email=f"{code.lower()}@sim.local",
            ed_status=ed_status,
            has_stroke_care=True,
            has_neurology=True,
            has_ct_scan=has_ct,
            has_mri=True,
            total_icu_beds=10,
            total_emergency_beds=10,
            total_ventilators=6,
            total_operation_theatres=2,
            is_simulated=is_simulated,
            initial_readiness=HospitalReadinessCreate(
                available_icu_beds=icu_avail,
                available_emergency_beds=ed_avail,
                available_ventilators=3,
                available_operation_theatres=1,
                ct_available=has_ct,
                mri_available=True,
                specialists_on_duty=specialists if specialists is not None else {"Neurology": 1},
                on_duty_doctors=5,
                emergency_team_ready=True,
                confirmation_status=confirmation,
                last_updated_at=last_updated_at,
                data_source=data_source,
            ),
        ),
    )


def _make_stroke_patient(db_session, code: str = "PAT-FCAW-01", overrides: dict | None = None):
    return create_patient_profile(
        db_session,
        PatientEmergencyProfileCreate(
            profile_code=code,
            emergency_category=EmergencyCategory.STROKE,
            chief_complaint="Acute stroke symptoms",
            patient_overrides=PatientOverrides(**(overrides or {})),
            verification_status=VerificationStatus.UNCONFIRMED,
        ),
    )


def test_assessment_model_compiles_for_postgresql():
    pg_dialect = postgresql.dialect()
    table = Base.metadata.tables["hospital_assessments"]
    ddl = str(CreateTable(table).compile(dialect=pg_dialect))
    assert "CREATE TABLE hospital_assessments" in ddl
    assert "weights_applied JSON NOT NULL" in ddl
    assert "hospital_results JSON NOT NULL" in ddl


def test_weight_validation_and_emergency_profiles():
    with pytest.raises(ValidationError):
        FCAWWeights(clinical_capability_fit=-5.0, infrastructure_availability=55.0)

    with pytest.raises(ValidationError):
        FCAWWeights(clinical_capability_fit=50.0)  # sums to 120%

    assert len(EMERGENCY_WEIGHT_PROFILES) == len(EmergencyCategory)
    for cat in EmergencyCategory:
        wp = EMERGENCY_WEIGHT_PROFILES[cat]
        assert wp.is_prototype_default is True
        assert "AWAITING CLINICIAN REVIEW" in wp.disclaimer


def test_eligibility_outcomes_available_unavailable_unknown_and_stale(db_session):
    patient = _make_stroke_patient(db_session)

    # 1. ELIGIBLE: CT available, ED open, fresh & confirmed
    h_ok = _make_hospital(db_session, code="MUM-ELIG-1", has_ct=True)
    res_ok = evaluate_hospital_eligibility(h_ok, h_ok.readiness, patient)
    assert res_ok.status == EligibilityStatus.ELIGIBLE
    assert "CT Scan" in res_ok.matched_mandatory

    # 2. INELIGIBLE: CT unavailable
    h_no_ct = _make_hospital(db_session, code="MUM-INELIG-1", has_ct=False)
    res_no_ct = evaluate_hospital_eligibility(h_no_ct, h_no_ct.readiness, patient)
    assert res_no_ct.status == EligibilityStatus.INELIGIBLE
    assert "CT Scan" in res_no_ct.unavailable_mandatory

    # 3. STALE -> UNVERIFIED
    stale_ts = datetime.now(timezone.utc) - timedelta(minutes=120)
    h_stale = _make_hospital(db_session, code="MUM-STALE-1", last_updated_at=stale_ts)
    h_stale.readiness.data_freshness = DataFreshness.STALE
    res_stale = evaluate_hospital_eligibility(h_stale, h_stale.readiness, patient)
    assert res_stale.status == EligibilityStatus.UNVERIFIED
    assert any(c.status == RequirementAvailability.STALE for c in res_stale.checks)

    # 4. UNKNOWN specialist/capability -> UNVERIFIED
    patient_with_unknown_equip = _make_stroke_patient(
        db_session,
        code="PAT-FCAW-UNK",
        overrides={"add_specialists": ["Interventional Neuroradiologist"]},
    )
    # Force an untracked mandatory check by testing check_requirement directly
    h_missing_readiness = _make_hospital(db_session, code="MUM-NOREAD-1")
    res_missing = evaluate_hospital_eligibility(h_missing_readiness, None, patient_with_unknown_equip)
    assert res_missing.status == EligibilityStatus.UNVERIFIED


def test_individual_scoring_factors_and_missing_inputs(db_session):
    patient = _make_stroke_patient(db_session)
    h = _make_hospital(db_session, code="MUM-SCORE-1", has_ct=True)

    cap_score, rec_matches, _ = score_clinical_capability_fit(h, h.readiness, patient)
    assert cap_score is not None and 0.0 <= cap_score <= 100.0
    assert "Neurology" in rec_matches

    infra_score, _ = score_infrastructure_availability(h, h.readiness, patient)
    assert infra_score is not None and infra_score > 0.0

    eta_ok, _ = score_travel_eta_suitability(15.0)
    assert eta_ok is not None and 0.0 < eta_ok < 100.0
    eta_missing, _ = score_travel_eta_suitability(None)
    assert eta_missing is None

    staff_score, _ = score_staff_and_readiness(h, h.readiness)
    assert staff_score is not None and staff_score > 0.0

    pred_score, _ = score_predicted_capacity_at_arrival(h.readiness)
    assert pred_score is not None

    rel_sim, rel_reason = score_data_reliability(h, h.readiness)
    assert rel_sim is not None
    assert "SIMULATED" in rel_reason

    # Missing ETA -> incomplete assessment (overall_score must be None)
    incomplete = assess_hospital_for_patient(
        h, h.readiness, patient, DEFAULT_FCAW_WEIGHTS, eta_minutes=None
    )
    assert incomplete["eligibility_status"] == "ELIGIBLE"
    assert incomplete["is_complete"] is False
    assert incomplete["overall_score"] is None
    assert len(incomplete["incomplete_reasons"]) == 1

    # With ETA -> complete assessment
    complete = assess_hospital_for_patient(
        h, h.readiness, patient, DEFAULT_FCAW_WEIGHTS, eta_minutes=12.0
    )
    assert complete["is_complete"] is True
    assert complete["overall_score"] is not None
    assert "not a clinical guarantee" in complete["explanation"]

    # Unknown/missing predicted capacity -> incomplete
    h.readiness.predicted_capacity_at_arrival_pct = None  # type: ignore[assignment]
    pred_missing, _ = score_predicted_capacity_at_arrival(h.readiness)
    assert pred_missing is None

    # Unknown values never receive positive scores when readiness is STALE
    h.readiness.data_freshness = DataFreshness.STALE
    assert score_infrastructure_availability(h, h.readiness, patient)[0] is None
    assert score_staff_and_readiness(h, h.readiness)[0] is None


def test_predicted_capacity_boundary_values(db_session):
    h = _make_hospital(db_session, code="MUM-CAP-BND")
    for occ, expected_score in [(0.0, 100.0), (50.0, 50.0), (100.0, 0.0), (125.0, 0.0)]:
        h.readiness.predicted_capacity_at_arrival_pct = occ
        score, reason = score_predicted_capacity_at_arrival(h.readiness)
        assert score == expected_score
        assert "occupancy" in reason.lower()


def test_patient_specific_infrastructure_ignores_irrelevant_items(db_session):
    # General medical patient with ICU Bed & Ventilator removed via overrides
    # -> only Emergency Bed (mandatory) and Oxygen Supply (mandatory) are relevant
    patient = create_patient_profile(
        db_session,
        PatientEmergencyProfileCreate(
            profile_code="PAT-INFRA-SPEC",
            emergency_category=EmergencyCategory.GENERAL_MEDICAL_EMERGENCY,
            chief_complaint="Mild dehydration",
            patient_overrides=PatientOverrides(
                remove_equipment_infrastructure=["ICU Bed", "Ventilator"]
            ),
            verification_status=VerificationStatus.UNCONFIRMED,
        ),
    )
    h = _make_hospital(db_session, code="MUM-INFRA-1", icu_avail=1, ed_avail=8)
    score_before, _ = score_infrastructure_availability(h, h.readiness, patient)

    # Mutate irrelevant infrastructure (ICU beds, ventilators, OTs)
    h.readiness.available_icu_beds = 10
    h.readiness.available_ventilators = 6
    h.readiness.available_operation_theatres = 2
    score_after, _ = score_infrastructure_availability(h, h.readiness, patient)
    assert score_before == score_after

    # Mutating relevant Emergency Bed DOES change the score
    h.readiness.available_emergency_beds = 2
    score_ed_changed, _ = score_infrastructure_availability(h, h.readiness, patient)
    assert score_ed_changed != score_before


def test_missing_relevant_infrastructure_marks_incomplete(db_session):
    patient = _make_stroke_patient(db_session, code="PAT-INFRA-MISS")
    h = _make_hospital(db_session, code="MUM-INFRA-MISS")
    # Stroke recommends ICU Bed; if total_icu_beds is 0, denominator is missing -> None
    h.total_icu_beds = 0
    score, reason = score_infrastructure_availability(h, h.readiness, patient)
    assert score is None
    assert "total_icu_beds" in reason


def test_eligibility_and_completeness_separation(db_session):
    patient = _make_stroke_patient(db_session, code="PAT-SEP-01")
    h_inelig = _make_hospital(db_session, code="MUM-SEP-INELIG", has_ct=False)
    h_unverif = _make_hospital(
        db_session, code="MUM-SEP-UNVERIF", confirmation=ConfirmationStatus.UNCONFIRMED
    )
    h_elig = _make_hospital(db_session, code="MUM-SEP-ELIG", has_ct=True)

    r_inelig = assess_hospital_for_patient(
        h_inelig, h_inelig.readiness, patient, DEFAULT_FCAW_WEIGHTS, eta_minutes=10.0
    )
    assert r_inelig["eligibility_status"] == "INELIGIBLE"
    assert r_inelig["is_complete"] is False
    assert r_inelig["overall_score"] is None

    r_unverif = assess_hospital_for_patient(
        h_unverif, h_unverif.readiness, patient, DEFAULT_FCAW_WEIGHTS, eta_minutes=10.0
    )
    assert r_unverif["eligibility_status"] == "UNVERIFIED"
    assert r_unverif["is_complete"] is False
    assert r_unverif["overall_score"] is None

    r_elig_incomplete = assess_hospital_for_patient(
        h_elig, h_elig.readiness, patient, DEFAULT_FCAW_WEIGHTS, eta_minutes=None
    )
    assert r_elig_incomplete["eligibility_status"] == "ELIGIBLE"
    assert r_elig_incomplete["is_complete"] is False
    assert r_elig_incomplete["overall_score"] is None
    assert r_elig_incomplete["is_simulated"] is True
    assert r_elig_incomplete["confirmation_status"] == "CONFIRMED"


def test_matching_api_endpoints_and_persistence(client, db_session):
    seed_mumbai_hospitals(db_session)
    seed_patient_profiles(db_session)

    profiles = client.get("/api/v1/patients/profiles").json()["items"]
    stroke_profile = next(p for p in profiles if p["emergency_category"] == "STROKE")
    profile_id = stroke_profile["id"]

    # 1. Weights endpoint
    w_res = client.get("/api/v1/matching/weights/STROKE")
    assert w_res.status_code == 200
    assert w_res.json()["weights"]["clinical_capability_fit"] == 30.0

    # 2. Eligibility-only endpoint
    elig_res = client.get(f"/api/v1/matching/eligibility/{profile_id}")
    assert elig_res.status_code == 200
    elig_data = elig_res.json()
    assert elig_data["eligible_count"] >= 1
    assert len(elig_data["hospitals"]) == 18

    # 3. Assess without ETAs -> incomplete scores
    assess_incomplete = client.post(f"/api/v1/matching/assess/{profile_id}")
    assert assess_incomplete.status_code == 201
    a1 = assess_incomplete.json()
    assert a1["complete_scores_count"] == 0
    assert a1["incomplete_scores_count"] == 18

    # 4. Assess with ETAs for eligible hospitals -> complete scores & persistence
    hospitals = client.get("/api/v1/hospitals").json()["items"]
    eta_map = {h["id"]: 14.0 + idx for idx, h in enumerate(hospitals)}
    assess_complete = client.post(
        f"/api/v1/matching/assess/{profile_id}",
        json={"eta_minutes_by_hospital": eta_map},
    )
    assert assess_complete.status_code == 201
    a2 = assess_complete.json()
    assessment_id = a2["id"]
    assert a2["complete_scores_count"] == a2["eligible_count"]
    assert all(
        item["is_simulated"] is True and item["data_source"] == "SIMULATED"
        for item in a2["hospital_results"]
    )

    # 5. Retrieve persisted assessment
    get_res = client.get(f"/api/v1/matching/assessments/{assessment_id}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == assessment_id
