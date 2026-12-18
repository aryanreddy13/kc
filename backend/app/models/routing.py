import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RoutingAssessment(Base):
    """Persisted OSRM + weather-adjusted routing estimate."""

    __tablename__ = "routing_assessments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hospitals.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    origin_lat: Mapped[float] = mapped_column(Float, nullable=False)
    origin_lon: Mapped[float] = mapped_column(Float, nullable=False)
    dest_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dest_lon: Mapped[float] = mapped_column(Float, nullable=False)

    distance_meters: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_eta_minutes: Mapped[float] = mapped_column(Float, nullable=False)
    weather_penalty_minutes: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    adjusted_eta_minutes: Mapped[float] = mapped_column(Float, nullable=False)

    routing_source: Mapped[str] = mapped_column(String(32), nullable=False)
    is_routing_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    weather_source: Mapped[str] = mapped_column(String(32), nullable=False)
    weather_risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    flood_corridors_crossed: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    route_geojson: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
