from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RouteEstimateRequest(BaseModel):
    origin_lat: float = Field(..., ge=-90.0, le=90.0)
    origin_lon: float = Field(..., ge=-180.0, le=180.0)
    hospital_id: UUID | None = None
    dest_lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    dest_lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    include_weather: bool = True


class RouteEstimateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hospital_id: UUID | None
    origin_lat: float
    origin_lon: float
    dest_lat: float
    dest_lon: float
    distance_meters: float
    baseline_eta_minutes: float
    weather_penalty_minutes: float
    adjusted_eta_minutes: float
    routing_source: str
    is_routing_fallback: bool
    weather_source: str
    weather_risk_level: str
    flood_corridors_crossed: list[str]
    route_geojson: dict | None
    warnings: list[str]
    traffic_awareness_note: str = "OSRM baseline driving duration is NOT live traffic-aware."
    flood_heuristic_note: str = (
        "Open-Meteo rainfall corridor penalties are heuristics, NOT verified flooding or road closures."
    )
    created_at: datetime


class BatchHospitalRoutingRequest(BaseModel):
    origin_lat: float = Field(..., ge=-90.0, le=90.0)
    origin_lon: float = Field(..., ge=-180.0, le=180.0)
    hospital_ids: list[UUID] | None = None
    include_weather: bool = True


class BatchHospitalRoutingResponse(BaseModel):
    origin_lat: float
    origin_lon: float
    weather_source: str
    weather_risk_level: str
    eta_minutes_by_hospital: dict[str, float]
    routes: list[RouteEstimateResponse]


class WeatherStatusResponse(BaseModel):
    latitude: float
    longitude: float
    weather_source: str
    precipitation_mm: float | None
    rain_mm: float | None
    wind_speed_kmh: float | None
    weather_code: int | None
    risk_level: str
    penalty_multiplier: float
    warnings: list[str]
    flood_heuristic_note: str = (
        "Open-Meteo rainfall corridor penalties are heuristics, NOT verified flooding or road closures."
    )
