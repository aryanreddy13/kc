from datetime import datetime, timedelta, timezone

from app.models.enums import DataFreshness
from app.services.freshness import compute_data_freshness


def test_freshness_thresholds():
    now = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)

    assert (
        compute_data_freshness(
            now - timedelta(minutes=5),
            now=now,
            aging_threshold_minutes=15,
            stale_threshold_minutes=60,
        )
        == DataFreshness.FRESH
    )

    assert (
        compute_data_freshness(
            now - timedelta(minutes=15),
            now=now,
            aging_threshold_minutes=15,
            stale_threshold_minutes=60,
        )
        == DataFreshness.FRESH
    )

    assert (
        compute_data_freshness(
            now - timedelta(minutes=16),
            now=now,
            aging_threshold_minutes=15,
            stale_threshold_minutes=60,
        )
        == DataFreshness.AGING
    )

    assert (
        compute_data_freshness(
            now - timedelta(minutes=60),
            now=now,
            aging_threshold_minutes=15,
            stale_threshold_minutes=60,
        )
        == DataFreshness.AGING
    )

    assert (
        compute_data_freshness(
            now - timedelta(minutes=61),
            now=now,
            aging_threshold_minutes=15,
            stale_threshold_minutes=60,
        )
        == DataFreshness.STALE
    )

    assert compute_data_freshness(None, now=now) == DataFreshness.STALE


def test_stale_readiness_is_never_treated_as_confirmed(db_session):
    from app.models.enums import ConfirmationStatus, MumbaiZone, OwnershipType
    from app.schemas.hospital import HospitalCreate, HospitalReadinessCreate
    from app.services.hospital_service import create_hospital, get_readiness_or_404

    stale_ts = datetime.now(timezone.utc) - timedelta(minutes=120)
    hospital = create_hospital(
        db_session,
        HospitalCreate(
            hospital_code="MUM-SIM-STALE",
            name="Stale Check Hospital (Simulated)",
            address="10 Stale Check Marg, Central Mumbai",
            zone=MumbaiZone.CENTRAL_MUMBAI,
            latitude=19.0178,
            longitude=72.8478,
            ownership_type=OwnershipType.PRIVATE,
            contact_phone="+91-22-5550-0001",
            emergency_contact_phone="+91-22-5550-0002",
            contact_email="stale@sim.local",
            total_icu_beds=10,
            total_emergency_beds=10,
            initial_readiness=HospitalReadinessCreate(
                available_icu_beds=5,
                available_emergency_beds=5,
                last_updated_at=stale_ts,
                confirmation_status=ConfirmationStatus.CONFIRMED,
            ),
        ),
    )

    readiness = get_readiness_or_404(db_session, hospital.id)
    assert readiness.data_freshness == DataFreshness.STALE
    assert readiness.confirmation_status == ConfirmationStatus.UNCONFIRMED

