import pytest
from pydantic import ValidationError

from app.models.enums import MumbaiZone, OwnershipType
from app.schemas.hospital import HospitalCreate, HospitalReadinessCreate, HospitalReadinessUpdate


def _valid_hospital_payload(**overrides) -> dict:
    base = {
        "hospital_code": "MUM-TEST-001",
        "name": "Test Simulated Hospital",
        "address": "1 Test Road, Dadar, Mumbai",
        "zone": MumbaiZone.CENTRAL_MUMBAI,
        "latitude": 19.0178,
        "longitude": 72.8478,
        "ownership_type": OwnershipType.PRIVATE,
        "contact_phone": "+91-22-5550-9999",
        "emergency_contact_phone": "+91-22-5550-9998",
        "contact_email": "test@sim.local",
        "total_icu_beds": 10,
        "total_emergency_beds": 20,
        "total_ventilators": 5,
        "total_operation_theatres": 2,
    }
    base.update(overrides)
    return base


def test_rejects_negative_bed_and_equipment_counts():
    with pytest.raises(ValidationError):
        HospitalCreate(**_valid_hospital_payload(total_icu_beds=-1))

    with pytest.raises(ValidationError):
        HospitalCreate(**_valid_hospital_payload(total_ventilators=-2))

    with pytest.raises(ValidationError):
        HospitalReadinessUpdate(available_emergency_beds=-3)


def test_rejects_available_beds_exceeding_total():
    with pytest.raises(ValidationError):
        HospitalCreate(
            **_valid_hospital_payload(
                initial_readiness=HospitalReadinessCreate(available_icu_beds=15)
            )
        )


def test_rejects_invalid_coordinates():
    with pytest.raises(ValidationError):
        HospitalCreate(**_valid_hospital_payload(latitude=95.0))

    with pytest.raises(ValidationError):
        HospitalCreate(**_valid_hospital_payload(longitude=-181.0))


def test_rejects_invalid_status_and_data_source():
    with pytest.raises(ValidationError):
        HospitalCreate(**_valid_hospital_payload(ed_status="UNKNOWN_STATUS"))

    with pytest.raises(ValidationError):
        HospitalReadinessUpdate(data_source="EXTERNAL_SCRAPE")
