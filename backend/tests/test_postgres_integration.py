"""Live PostgreSQL integration tests (separate from SQLite unit tests).

Run with:
    POSTGRES_TEST_URL=postgresql+psycopg://kc_user:kc_password@localhost:5432/kc_golden_hour pytest -m postgres -v
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.seeds.seed import seed_mumbai_hospitals, seed_patient_profiles
from app.services.fcaw.assessment_service import create_fcaw_assessment
from app.services.fcaw.ranking import create_ranking_from_assessment
from app.schemas.matching import AssessmentRequest

POSTGRES_TEST_URL = os.getenv("POSTGRES_TEST_URL")

pytestmark = pytest.mark.skipif(
    not POSTGRES_TEST_URL,
    reason="POSTGRES_TEST_URL not set; live PostgreSQL integration test skipped.",
)


def test_postgres_migrations_seed_and_end_to_end_crud():
    assert POSTGRES_TEST_URL is not None
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", POSTGRES_TEST_URL)

    # Run full migrations from clean state
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(POSTGRES_TEST_URL)
    with engine.connect() as conn:
        ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert ver == "0006_stage6_routing"

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with SessionLocal() as db:
        h_created, _ = seed_mumbai_hospitals(db)
        p_created, _ = seed_patient_profiles(db)
        assert h_created >= 15
        assert p_created >= 8

        # Verify JSON/UUID/relationship persistence end-to-end
        from app.models.patient import PatientEmergencyProfile

        stroke = (
            db.query(PatientEmergencyProfile)
            .filter(PatientEmergencyProfile.profile_code == "PAT-SIM-002")
            .one()
        )
        assessment = create_fcaw_assessment(db, stroke.id, AssessmentRequest())
        ranking = create_ranking_from_assessment(db, assessment.id)
        assert ranking.assessment_id == assessment.id
