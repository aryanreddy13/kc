from collections.abc import Callable, Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import UserRole, create_access_token
from app.main import app
from app.seeds.seed import seed_mumbai_hospitals


@pytest.fixture(autouse=True)
def _isolate_external_credentials(monkeypatch):
    """Ensure local .env API keys never cause live external calls during unit tests."""
    monkeypatch.setattr(settings, "resend_api_key", None)
    monkeypatch.setattr(settings, "pagerduty_routing_key", None)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create a fresh isolated SQLite in-memory database session per unit/API test."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def unauthenticated_client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient with NO Authorization header."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def role_client_factory(
    db_session: Session,
) -> Generator[Callable[..., TestClient], None, None]:
    """Factory creating a TestClient authenticated with a specific UserRole."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    clients: list[TestClient] = []

    def _make(
        role: UserRole,
        hospital_id: str | None = None,
        case_id: str | None = None,
    ) -> TestClient:
        token = create_access_token(
            subject=f"test-{role.value.lower()}",
            role=role,
            hospital_id=hospital_id,
            case_id=case_id,
        )
        c = TestClient(app, headers={"Authorization": f"Bearer {token}"})
        clients.append(c)
        return c

    yield _make

    for c in clients:
        c.close()
    app.dependency_overrides.clear()


@pytest.fixture()
def client(role_client_factory: Callable[[UserRole], TestClient]) -> TestClient:
    """Default authenticated ADMIN TestClient exercising real JWT verification."""
    return role_client_factory(UserRole.ADMIN)


@pytest.fixture()
def seeded_client(client: TestClient, db_session: Session) -> TestClient:
    """Authenticated TestClient pre-populated with the 18 fictional Mumbai hospitals."""
    seed_mumbai_hospitals(db_session)
    return client
