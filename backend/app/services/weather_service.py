"""Open-Meteo weather integration and prototype Mumbai flood-corridor ETA awareness.

DISCLAIMER:
Flood-prone corridor heuristics are prototype demonstration rules, NOT official
BMC or IMD flood telemetry.
"""

from dataclasses import dataclass, field

import httpx

from app.core.config import settings
from app.services.routing_service import haversine_distance_meters


@dataclass(frozen=True)
class FloodCorridor:
    name: str
    lat: float
    lon: float
    radius_meters: float


# Prototype Mumbai waterlogging-prone corridors (configurable)
MUMBAI_FLOOD_CORRIDORS: list[FloodCorridor] = [
    FloodCorridor("Hindmata / Parel Low-Lying Corridor", 19.0056, 72.8435, 1800.0),
    FloodCorridor("Sion - King's Circle Corridor", 19.0434, 72.8619, 2000.0),
    FloodCorridor("Milan Subway / Santacruz West", 19.0865, 72.8390, 1600.0),
    FloodCorridor("Andheri Subway Corridor", 19.1197, 72.8464, 1600.0),
    FloodCorridor("Kurla - LBS Marg Corridor", 19.0728, 72.8794, 2000.0),
    FloodCorridor("Malad - SV Road Subway", 19.1874, 72.8484, 1600.0),
]


@dataclass
class WeatherAssessment:
    latitude: float
    longitude: float
    weather_source: str  # "OPEN_METEO_LIVE" or "FALLBACK_UNAVAILABLE"
    precipitation_mm: float | None
    rain_mm: float | None
    wind_speed_kmh: float | None
    weather_code: int | None
    risk_level: str  # LOW, MODERATE, HIGH, SEVERE, UNKNOWN
    penalty_multiplier: float
    corridors_crossed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def detect_flood_corridors(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    *,
    corridors: list[FloodCorridor] | None = None,
) -> list[str]:
    """Identify configured flood corridors near the route endpoints or midpoint."""
    active_corridors = corridors if corridors is not None else MUMBAI_FLOOD_CORRIDORS
    mid_lat = (origin_lat + dest_lat) / 2.0
    mid_lon = (origin_lon + dest_lon) / 2.0
    sample_points = [(origin_lat, origin_lon), (mid_lat, mid_lon), (dest_lat, dest_lon)]

    crossed: list[str] = []
    for c in active_corridors:
        for plat, plon in sample_points:
            if haversine_distance_meters(plat, plon, c.lat, c.lon) <= c.radius_meters:
                crossed.append(c.name)
                break
    return crossed


def fetch_weather_for_location(
    latitude: float,
    longitude: float,
    *,
    corridors_crossed: list[str] | None = None,
    client: httpx.Client | None = None,
) -> WeatherAssessment:
    """Query Open-Meteo for current rainfall/wind and compute prototype flood-risk penalty."""
    crossed = corridors_crossed or []
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": "precipitation,rain,weather_code,wind_speed_10m",
        "timezone": "Asia/Kolkata",
    }

    try:
        if client is not None:
            resp = client.get(
                settings.open_meteo_base_url,
                params=params,
                timeout=settings.open_meteo_timeout_seconds,
            )
        else:
            with httpx.Client(timeout=settings.open_meteo_timeout_seconds) as http:
                resp = http.get(settings.open_meteo_base_url, params=params)
        resp.raise_for_status()
        data = resp.json()
        current = data.get("current") or {}
        precip = float(current.get("precipitation", 0.0) or 0.0)
        rain = float(current.get("rain", precip) or 0.0)
        wind = float(current.get("wind_speed_10m", 0.0) or 0.0)
        wcode = current.get("weather_code")

        if rain >= 30.0 or (rain >= 15.0 and crossed):
            risk = "SEVERE"
            mult = 0.45
        elif rain >= 15.0 or (rain >= 5.0 and crossed):
            risk = "HIGH"
            mult = 0.25
        elif rain >= 2.5 or (rain > 0.0 and crossed):
            risk = "MODERATE"
            mult = 0.10
        else:
            risk = "LOW"
            mult = 0.0

        warnings: list[str] = []
        if risk in ("HIGH", "SEVERE"):
            warnings.append(
                f"Weather/flood risk is {risk} (rain={rain:.1f}mm); "
                f"applying +{int(mult * 100)}% ETA penalty."
            )
        if crossed and rain > 0.0:
            warnings.append(
                f"Route passes near flood-prone corridor(s): {', '.join(crossed)}."
            )

        return WeatherAssessment(
            latitude=latitude,
            longitude=longitude,
            weather_source="OPEN_METEO_LIVE",
            precipitation_mm=precip,
            rain_mm=rain,
            wind_speed_kmh=wind,
            weather_code=int(wcode) if wcode is not None else None,
            risk_level=risk,
            penalty_multiplier=mult,
            corridors_crossed=crossed,
            warnings=warnings,
        )
    except Exception as exc:
        return WeatherAssessment(
            latitude=latitude,
            longitude=longitude,
            weather_source="FALLBACK_UNAVAILABLE",
            precipitation_mm=None,
            rain_mm=None,
            wind_speed_kmh=None,
            weather_code=None,
            risk_level="UNKNOWN",
            penalty_multiplier=0.0,
            corridors_crossed=crossed,
            warnings=[f"Open-Meteo unavailable ({exc}); no weather penalty applied."],
        )
