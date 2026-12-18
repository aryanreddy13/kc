from app.models.enums import DataFreshness, DataSource, MumbaiZone
from app.models.hospital import Hospital, HospitalReadiness, HospitalReadinessLog
from app.seeds.mumbai_hospitals import get_fictional_mumbai_hospitals
from app.seeds.seed import seed_mumbai_hospitals


def test_seed_creates_18_hospitals_across_all_6_zones(db_session):
    created, skipped = seed_mumbai_hospitals(db_session)
    assert created == 18
    assert skipped == 0

    # Idempotent re-run
    created_again, skipped_again = seed_mumbai_hospitals(db_session)
    assert created_again == 0
    assert skipped_again == 18

    hospitals = db_session.query(Hospital).all()
    assert len(hospitals) == 18
    zones_present = {h.zone for h in hospitals}
    assert zones_present == set(MumbaiZone)

    for h in hospitals:
        assert h.is_simulated is True
        assert "SIMULATED" in h.simulation_disclaimer
        assert "(Simulated)" in h.name
        assert h.readiness is not None
        assert h.readiness.data_source == DataSource.SIMULATED
        assert h.readiness.data_freshness == DataFreshness.FRESH


def test_seed_creates_initial_readiness_logs(db_session):
    seed_mumbai_hospitals(db_session)
    readiness_rows = db_session.query(HospitalReadiness).all()
    logs = db_session.query(HospitalReadinessLog).all()
    assert len(readiness_rows) == 18
    assert len(logs) == 18
    assert all(log.change_reason == "INITIAL_CREATE" for log in logs)


def test_fictional_dataset_meets_minimum_count():
    dataset = get_fictional_mumbai_hospitals()
    assert len(dataset) >= 15


def test_postgresql_ddl_compilation():
    """Verify all models, UUIDs, JSON columns, enums, constraints, and indexes compile for PostgreSQL."""
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateIndex, CreateTable

    from app.core.database import Base

    pg_dialect = postgresql.dialect()
    table_names = set(Base.metadata.tables.keys())
    assert {"hospitals", "hospital_readiness", "hospital_readiness_logs"}.issubset(
        table_names
    )

    for table in Base.metadata.tables.values():
        ddl = str(CreateTable(table).compile(dialect=pg_dialect))
        assert "CREATE TABLE" in ddl
        for idx in table.indexes:
            idx_ddl = str(CreateIndex(idx).compile(dialect=pg_dialect))
            assert "CREATE" in idx_ddl

    hospitals_ddl = str(
        CreateTable(Base.metadata.tables["hospitals"]).compile(dialect=pg_dialect)
    )
    assert "id UUID NOT NULL" in hospitals_ddl
    assert "specialist_departments JSON NOT NULL" in hospitals_ddl

    readiness_ddl = str(
        CreateTable(Base.metadata.tables["hospital_readiness"]).compile(dialect=pg_dialect)
    )
    assert "blood_groups_available JSON NOT NULL" in readiness_ddl
    assert "specialists_on_duty JSON NOT NULL" in readiness_ddl

