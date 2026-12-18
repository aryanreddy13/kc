"""OSRM routing service with bounded retries, circuit breaker, and Haversine fallback.

DISCLOSURE:
- OSRM baseline driving duration is NOT live traffic-aware.
- FALLBACK_HAVERSINE is a straight-line (great-circle) distance with a 1.35x road-factor
  multiplier, NOT an actual road route.
"""

import math
import threading
import time
from dataclasses import dataclass

import httpx

from app.core.config import settings

TRAFFIC_AWARENESS_NOTE = (
    "OSRM baseline driving duration is NOT live traffic-aware."
)
FALLBACK_ROUTE_NOTE = (
    "FALLBACK_HAVERSINE is a straight-line estimate with a 1.35x road-factor "
    "multiplier, NOT an actual road route."
)


class OSRMCircuitBreaker:
    """Thread-safe circuit breaker for OSRM calls."""

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        recovery_timeout_seconds: float = 30.0,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout_seconds = recovery_timeout_seconds
        self._lock = threading.Lock()
        self._consecutive_failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> str:
        with self._lock:
            if self._opened_at is None:
                return "CLOSED"
            if (time.monotonic() - self._opened_at) >= self.recovery_timeout_seconds:
                return "HALF_OPEN"
            return "OPEN"

    def allow_request(self) -> bool:
        return self.state != "OPEN"

    def record_success(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._opened_at = None

    def record_failure(self) -> None:
        with self._lock:
            self._consecutive_failures += 1
            if self._consecutive_failures >= self.failure_threshold:
                self._opened_at = time.monotonic()

    def reset(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._opened_at = None


osrm_circuit_breaker = OSRMCircuitBreaker(
    failure_threshold=settings.osrm_circuit_failure_threshold,
    recovery_timeout_seconds=settings.osrm_circuit_recovery_seconds,
)


@dataclass
class RouteEstimate:
    origin_lat: float
    origin_lon: float
    dest_lat: float
    dest_lon: float
    distance_meters: float
    baseline_duration_seconds: float
    baseline_eta_minutes: float
    route_geojson: dict | None
    routing_source: str  # "OSRM_LIVE" or "FALLBACK_HAVERSINE"
    is_fallback: bool
    warnings: list[str]


def haversine_distance_meters(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def compute_fallback_route(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    reason: str,
) -> RouteEstimate:
    """Compute conservative road-factor fallback estimate when OSRM is unreachable."""
    straight_m = haversine_distance_meters(origin_lat, origin_lon, dest_lat, dest_lon)
    road_distance_m = round(straight_m * 1.35, 1)
    speed_mps = (settings.fallback_average_speed_kmh * 1000.0) / 3600.0
    duration_sec = round(road_distance_m / max(1.0, speed_mps), 1)
    eta_mins = round(duration_sec / 60.0, 2)
    return RouteEstimate(
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
        distance_meters=road_distance_m,
        baseline_duration_seconds=duration_sec,
        baseline_eta_minutes=eta_mins,
        route_geojson={
            "type": "LineString",
            "coordinates": [[origin_lon, origin_lat], [dest_lon, dest_lat]],
        },
        routing_source="FALLBACK_HAVERSINE",
        is_fallback=True,
        warnings=[
            f"OSRM unavailable ({reason}); using {FALLBACK_ROUTE_NOTE}"
        ],
    )


def _is_retryable_status(status_code: int) -> bool:
    return status_code == 429 or 500 <= status_code < 600


def get_osrm_route(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    *,
    client: httpx.Client | None = None,
    breaker: OSRMCircuitBreaker | None = None,
    max_retries: int | None = None,
    backoff_seconds: float | None = None,
) -> RouteEstimate:
    """Fetch driving route from OSRM with bounded retries and circuit-breaker fallback."""
    active_breaker = breaker if breaker is not None else osrm_circuit_breaker
    if not active_breaker.allow_request():
        return compute_fallback_route(
            origin_lat,
            origin_lon,
            dest_lat,
            dest_lon,
            reason="circuit breaker OPEN",
        )

    retries = max_retries if max_retries is not None else settings.osrm_max_retries
    backoff = (
        backoff_seconds
        if backoff_seconds is not None
        else settings.osrm_retry_backoff_seconds
    )

    url = (
        f"{settings.osrm_base_url.rstrip('/')}/route/v1/driving/"
        f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
    )
    params = {"overview": "full", "geometries": "geojson"}
    last_reason = "unknown OSRM error"

    for attempt in range(retries + 1):
        try:
            if client is not None:
                resp = client.get(url, params=params, timeout=settings.osrm_timeout_seconds)
            else:
                with httpx.Client(timeout=settings.osrm_timeout_seconds) as http:
                    resp = http.get(url, params=params)

            if resp.status_code >= 400:
                last_reason = f"HTTP {resp.status_code}"
                if _is_retryable_status(resp.status_code) and attempt < retries:
                    time.sleep(backoff * (2**attempt))
                    continue
                active_breaker.record_failure()
                return compute_fallback_route(
                    origin_lat, origin_lon, dest_lat, dest_lon, reason=last_reason
                )

            payload = resp.json()
            routes = payload.get("routes") or []
            if payload.get("code") != "Ok" or not routes:
                active_breaker.record_failure()
                return compute_fallback_route(
                    origin_lat,
                    origin_lon,
                    dest_lat,
                    dest_lon,
                    reason=f"OSRM returned code={payload.get('code')}",
                )

            best = routes[0]
            dist_m = float(best["distance"])
            dur_s = float(best["duration"])
            active_breaker.record_success()
            return RouteEstimate(
                origin_lat=origin_lat,
                origin_lon=origin_lon,
                dest_lat=dest_lat,
                dest_lon=dest_lon,
                distance_meters=round(dist_m, 1),
                baseline_duration_seconds=round(dur_s, 1),
                baseline_eta_minutes=round(dur_s / 60.0, 2),
                route_geojson=best.get("geometry"),
                routing_source="OSRM_LIVE",
                is_fallback=False,
                warnings=[],
            )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_reason = str(exc) or exc.__class__.__name__
            if attempt < retries:
                time.sleep(backoff * (2**attempt))
                continue
            active_breaker.record_failure()
            return compute_fallback_route(
                origin_lat, origin_lon, dest_lat, dest_lon, reason=last_reason
            )
        except Exception as exc:
            last_reason = str(exc) or exc.__class__.__name__
            active_breaker.record_failure()
            return compute_fallback_route(
                origin_lat, origin_lon, dest_lat, dest_lon, reason=last_reason
            )

    active_breaker.record_failure()
    return compute_fallback_route(
        origin_lat, origin_lon, dest_lat, dest_lon, reason=last_reason
    )
