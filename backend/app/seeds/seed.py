"""Seed and validate the fictional Mumbai hospital dataset in PostgreSQL."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import Base, SessionLocal, engine
from app.models.hospital import Hospital
from app.models.patient import PatientEmergencyProfile
from app.seeds.mumbai_hospitals import get_fictional_mumbai_hospitals
from app.seeds.patient_profiles import get_demo_patient_profiles
from app.services.hospital_service import create_hospital
from app.services.patient_service import create_patient_profile


def seed_mumbai_hospitals(db: Session) -> tuple[int, int]:
    """Insert fictional Mumbai hospitals if not already present.

    Returns (created_count, skipped_count).
    """
    dataset = get_fictional_mumbai_hospitals()
    created = 0
    skipped = 0

    for item in dataset:
        existing = db.scalar(
            select(Hospital).where(Hospital.hospital_code == item.hospital_code)
        )
        if existing is not None:
            skipped += 1
            continue
        create_hospital(db, item)
        created += 1

    return created, skipped


def seed_patient_profiles(db: Session) -> tuple[int, int]:
    """Insert synthetic demo patient profiles if not already present."""
    dataset = get_demo_patient_profiles()
    created = 0
    skipped = 0

    for item in dataset:
        existing = db.scalar(
            select(PatientEmergencyProfile).where(
                PatientEmergencyProfile.profile_code == item.profile_code
            )
        )
        if existing is not None:
            skipped += 1
            continue
        create_patient_profile(db, item)
        created += 1

    return created, skipped


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        h_created, h_skipped = seed_mumbai_hospitals(db)
        p_created, p_skipped = seed_patient_profiles(db)
        print(
            f"[SIMULATED DATA] Seed complete: {h_created} hospitals created "
            f"({h_skipped} skipped); {p_created} demo patient profiles created "
            f"({p_skipped} skipped)."
        )


if __name__ == "__main__":
    main()
