import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.core.database import Base
from app.models.enums import DataSource
from app.models.patient import PatientEmergencyProfile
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
from app.schemas.patient import PatientEmergencyProfileCreate, PatientOverrides
from app.seeds.seed import seed_patient_profiles
from app.services.clinical_mapping import (
    CLINICAL_CATEGORY_MAPPINGS,
    resolve_patient_requirements,
)


def test_patient_model_compiles_for_postgresql():
    pg_dialect = postgresql.dialect()
    table = Base.metadata.tables["patient_emergency_profiles"]
    ddl = str(CreateTable(table).compile(dialect=pg_dialect))
    assert "CREATE TABLE patient_emergency_profiles" in ddl
    assert "id UUID NOT NULL" in ddl
    assert "mandatory_requirements JSON NOT NULL" in ddl


def test_all_10_emergency_categories_have_mappings():
    assert len(EmergencyCategory) == 10
    for cat in EmergencyCategory:
        assert cat in CLINICAL_CATEGORY_MAPPINGS
        mapping = CLINICAL_CATEGORY_MAPPINGS[cat]
        assert len(mapping.mandatory.departments) >= 1
        assert len(mapping.mandatory.specialists) >= 1
        assert "PROTOTYPE MAPPING ONLY" in mapping.notes


def test_mandatory_vs_recommended_and_patient_overrides():
    resolved = resolve_patient_requirements(
        EmergencyCategory.STROKE,
        patient_overrides={
            "add_specialists": ["Interventional Neuroradiologist"],
            "remove_specialists": ["Neurosurgeon"],
            "add_equipment_infrastructure": ["Thrombectomy Suite"],
        },
        requires_blood_bank_override=True,
    )
    assert "CT Scan" in resolved["mandatory_requirements"]["diagnostics"]
    assert "MRI" in resolved["recommended_requirements"]["diagnostics"]
    assert "Interventional Neuroradiologist" in resolved["required_specialists"]
    assert "Neurosurgeon" not in resolved["required_specialists"]
    assert "Thrombectomy Suite" in resolved["required_equipment_infrastructure"]
    assert resolved["requires_blood_bank"] is True


def test_missing_information_remains_unknown_not_confirmed(client):
    res = client.post(
        "/api/v1/patients/profiles",
        json={
            "profile_code": "PAT-TEST-UNK-01",
            "emergency_category": "GENERAL_MEDICAL_EMERGENCY",
            "chief_complaint": "Found unconscious by bystander",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["age_category"] == "UNKNOWN"
    assert data["severity"] == "UNKNOWN"
    assert data["consciousness_status"] == "UNKNOWN"
    assert data["breathing_status"] == "UNKNOWN"
    assert data["pregnancy_status"] == "UNKNOWN"
    assert data["allergies_verification_status"] == "UNKNOWN"
    assert data["medical_history_verification_status"] == "UNKNOWN"
    assert data["required_blood_group"] == "UNKNOWN"
    assert data["blood_group_verification_status"] == "UNKNOWN"
    assert data["verification_status"] == "UNCONFIRMED"


def test_invalid_age_rejected_and_incomplete_intake_warns_not_blocks():
    # Hard error: age_years inconsistent with age_category
    with pytest.raises(ValidationError):
        PatientEmergencyProfileCreate(
            profile_code="PAT-ERR-1",
            emergency_category=EmergencyCategory.GENERAL_MEDICAL_EMERGENCY,
            age_years=45,
            age_category=AgeCategory.CHILD,
            chief_complaint="Fever",
        )

    # Incomplete/unusual intake: allowed with warnings and downgraded to UNCONFIRMED
    ped = PatientEmergencyProfileCreate(
        profile_code="PAT-WARN-2",
        emergency_category=EmergencyCategory.PEDIATRIC_EMERGENCY,
        age_years=32,
        age_category=AgeCategory.ADULT,
        chief_complaint="Seizure",
        verification_status=VerificationStatus.CONFIRMED,
    )
    assert ped.verification_status == VerificationStatus.UNCONFIRMED
    assert len(ped.validation_warnings) == 1

    obs = PatientEmergencyProfileCreate(
        profile_code="PAT-WARN-3",
        emergency_category=EmergencyCategory.OBSTETRIC_EMERGENCY,
        age_years=26,
        age_category=AgeCategory.ADULT,
        chief_complaint="Postpartum bleeding",
        pregnancy_status=PregnancyStatus.NOT_APPLICABLE,
        verification_status=VerificationStatus.CONFIRMED,
    )
    assert obs.verification_status == VerificationStatus.UNCONFIRMED
    assert len(obs.validation_warnings) == 1

    unk = PatientEmergencyProfileCreate(
        profile_code="PAT-WARN-4",
        emergency_category=EmergencyCategory.STROKE,
        chief_complaint="Slurred speech",
        verification_status=VerificationStatus.CONFIRMED,
    )
    assert unk.verification_status == VerificationStatus.UNCONFIRMED
    assert len(unk.validation_warnings) == 1

    bld = PatientEmergencyProfileCreate(
        profile_code="PAT-WARN-5",
        emergency_category=EmergencyCategory.MAJOR_TRAUMA,
        chief_complaint="Severe laceration",
        required_blood_group=BloodGroup.UNKNOWN,
        blood_group_verification_status=VerificationStatus.CONFIRMED,
    )
    assert bld.blood_group_verification_status == VerificationStatus.UNKNOWN
    assert len(bld.validation_warnings) == 1


def test_patient_profile_api_crud_and_category_endpoints(client):
    # List categories
    cat_res = client.get("/api/v1/patients/emergency-categories")
    assert cat_res.status_code == 200
    assert len(cat_res.json()) == 10

    # Category requirements
    req_res = client.get(
        "/api/v1/patients/emergency-categories/CARDIAC_EMERGENCY/requirements"
    )
    assert req_res.status_code == 200
    req_data = req_res.json()
    assert "Cardiac Emergency Care" in req_data["mandatory"]["departments"]
    assert "Cardiology" in req_data["recommended"]["departments"]

    # Create profile
    create_res = client.post(
        "/api/v1/patients/profiles",
        json={
            "profile_code": "PAT-API-001",
            "emergency_category": "CARDIAC_EMERGENCY",
            "age_years": 55,
            "age_category": "ADULT",
            "chief_complaint": "Chest pain and diaphoresis",
            "symptoms": ["chest_pain", "diaphoresis"],
            "severity": "CRITICAL",
            "consciousness_status": "ALERT",
            "breathing_status": "LABORED",
            "pregnancy_status": "NOT_APPLICABLE",
            "patient_overrides": {"add_specialists": ["Interventional Cardiologist"]},
            "data_source": "MANUAL",
            "verification_status": "CONFIRMED",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    profile_id = created["id"]
    assert "Interventional Cardiologist" in created["required_specialists"]

    # Get profile
    get_res = client.get(f"/api/v1/patients/profiles/{profile_id}")
    assert get_res.status_code == 200
    assert get_res.json()["profile_code"] == "PAT-API-001"

    # List profiles
    list_res = client.get(
        "/api/v1/patients/profiles", params={"emergency_category": "CARDIAC_EMERGENCY"}
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    # Update profile (valid)
    patch_res = client.patch(
        f"/api/v1/patients/profiles/{profile_id}",
        json={
            "severity": "HIGH",
            "requires_blood_bank": True,
            "required_blood_group": "O+",
            "blood_group_verification_status": "CONFIRMED",
        },
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["severity"] == "HIGH"
    assert patch_res.json()["requires_blood_bank"] is True
    assert patch_res.json()["required_blood_group"] == "O+"

    # Update profile (unusual combination emits warning & downgrades to UNCONFIRMED)
    warn_patch = client.patch(
        f"/api/v1/patients/profiles/{profile_id}",
        json={"emergency_category": "PEDIATRIC_EMERGENCY"},
    )
    assert warn_patch.status_code == 200
    assert warn_patch.json()["verification_status"] == "UNCONFIRMED"
    assert len(warn_patch.json()["validation_warnings"]) == 1


def test_demo_patient_profiles_seed_and_simulated_labels(db_session):
    created, skipped = seed_patient_profiles(db_session)
    assert created == 10
    assert skipped == 0

    # Idempotent re-run
    created_again, skipped_again = seed_patient_profiles(db_session)
    assert created_again == 0
    assert skipped_again == 10

    profiles = db_session.query(PatientEmergencyProfile).all()
    assert len(profiles) == 10
    assert all(p.is_simulated is True for p in profiles)
    assert all(p.data_source == DataSource.SIMULATED for p in profiles)
    assert all("SIMULATED" in (p.simulation_disclaimer or "") for p in profiles)
