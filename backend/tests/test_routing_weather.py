from uuid import uuid4

import httpx
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.schema import CreateTable

from app.core.database import Base
from app.seeds.seed import seed_mumbai_hospitals, seed_patient_profiles
from app.services.routing_service import OSRMCircuitBreaker, get_osrm_route
from app.services.weather_service import detect_flood_corridors, fetch_weather_for_location


def test_routing_model_compiles_for_postgresql():
    pg_dialect = postgresql.dialect()
    table = Base.metadata.tables["routing_assessments"]
    ddl = str(CreateTable(table).compile(dialect=pg_dialect))
    assert "CREATE TABLE routing_assessments" in ddl
    assert "flood_corridors_crossed JSON NOT NULL" in ddl
    assert "route_geojson JSON" in ddl


def test_osrm_live_and_fallback_behavior():
    def _ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "code": "Ok",
                "routes": [
                    {
                        "distance": 5400.0,
                        "duration": 720.0,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[72.83, 19.01], [72.85, 19.04]],
                        },
                    }
                ],
            },
        )

    ok_client = httpx.Client(transport=httpx.MockTransport(_ok_handler))
    live_res = get_osrm_route(19.01, 72.83, 19.04, 72.85, client=ok_client)
    assert live_res.routing_source == "OSRM_LIVE"
    assert live_res.is_fallback is False
    assert live_res.baseline_eta_minutes == 12.0
    assert live_res.route_geojson["type"] == "LineString"

    def _fail_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("OSRM unreachable")

    fail_client = httpx.Client(transport=httpx.MockTransport(_fail_handler))
    fb_res = get_osrm_route(19.01, 72.83, 19.04, 72.85, client=fail_client)
    assert fb_res.routing_source == "FALLBACK_HAVERSINE"
    assert fb_res.is_fallback is True
    assert fb_res.baseline_eta_minutes > 0
    assert len(fb_res.warnings) == 1


def test_open_meteo_weather_and_flood_corridor_penalties():
    # Route passing near Sion - King's Circle flood corridor
    corridors = detect_flood_corridors(19.0434, 72.8619, 19.0022, 72.8416)
    assert any("Sion" in c for c in corridors)

    def _heavy_rain_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "current": {
                    "precipitation": 18.5,
                    "rain": 18.5,
                    "weather_code": 65,
                    "wind_speed_10m": 28.0,
                }
            },
        )

    rain_client = httpx.Client(transport=httpx.MockTransport(_heavy_rain_handler))
    w = fetch_weather_for_location(
        19.0434, 72.8619, corridors_crossed=corridors, client=rain_client
    )
    assert w.weather_source == "OPEN_METEO_LIVE"
    assert w.risk_level == "SEVERE"
    assert w.penalty_multiplier == 0.45

    def _fail_weather(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Open-Meteo down")

    down_client = httpx.Client(transport=httpx.MockTransport(_fail_weather))
    w_down = fetch_weather_for_location(19.0434, 72.8619, client=down_client)
    assert w_down.weather_source == "FALLBACK_UNAVAILABLE"
    assert w_down.risk_level == "UNKNOWN"
    assert w_down.penalty_multiplier == 0.0
    assert w_down.rain_mm is None


def test_routing_endpoints_and_end_to_end_matching_integration(
    client, db_session, monkeypatch
):
    seed_mumbai_hospitals(db_session)
    seed_patient_profiles(db_session)

    # Mock OSRM and Open-Meteo in API module so tests are deterministic & offline
    from app.api.v1 import routing as routing_api
    from app.services.routing_service import RouteEstimate
    from app.services.weather_service import WeatherAssessment

    def _mock_route(olat, olon, dlat, dlon):
        return RouteEstimate(
            origin_lat=olat,
            origin_lon=olon,
            dest_lat=dlat,
            dest_lon=dlon,
            distance_meters=6000.0,
            baseline_duration_seconds=900.0,
            baseline_eta_minutes=15.0,
            route_geojson={"type": "LineString", "coordinates": [[olon, olat], [dlon, dlat]]},
            routing_source="OSRM_LIVE",
            is_fallback=False,
            warnings=[],
        )

    def _mock_weather(lat, lon, corridors_crossed=None):
        return WeatherAssessment(
            latitude=lat,
            longitude=lon,
            weather_source="OPEN_METEO_LIVE",
            precipitation_mm=6.0,
            rain_mm=6.0,
            wind_speed_kmh=14.0,
            weather_code=63,
            risk_level="MODERATE",
            penalty_multiplier=0.10,
            corridors_crossed=corridors_crossed or [],
            warnings=[],
        )

    monkeypatch.setattr(routing_api, "get_osrm_route", _mock_route)
    monkeypatch.setattr(routing_api, "fetch_weather_for_location", _mock_weather)

    hospitals = client.get("/api/v1/hospitals").json()["items"]
    target_hospital_id = hospitals[0]["id"]

    # 1. Single estimate
    est_res = client.post(
        "/api/v1/routing/estimate",
        json={
            "origin_lat": 19.0178,
            "origin_lon": 72.8478,
            "hospital_id": target_hospital_id,
        },
    )
    assert est_res.status_code == 201
    est = est_res.json()
    assert est["baseline_eta_minutes"] == 15.0
    assert est["adjusted_eta_minutes"] >= 15.0
    assert est["routing_source"] == "OSRM_LIVE"

    # 2. Weather endpoint
    w_res = client.get("/api/v1/routing/weather", params={"latitude": 19.01, "longitude": 72.84})
    assert w_res.status_code == 200
    assert w_res.json()["weather_source"] == "OPEN_METEO_LIVE"

    # 3. Batch hospital routing -> feed into FCAW Assessment -> Rank
    batch_res = client.post(
        "/api/v1/routing/assess-hospitals",
        json={"origin_lat": 19.0178, "origin_lon": 72.8478},
    )
    assert batch_res.status_code == 201
    eta_map = batch_res.json()["eta_minutes_by_hospital"]
    assert len(eta_map) == 18

    profiles = client.get("/api/v1/patients/profiles").json()["items"]
    stroke_profile = next(p for p in profiles if p["emergency_category"] == "STROKE")

    assess_res = client.post(
        f"/api/v1/matching/assess/{stroke_profile['id']}",
        json={"eta_minutes_by_hospital": eta_map},
    )
    assert assess_res.status_code == 201
    assessment = assess_res.json()
    assert assessment["complete_scores_count"] == assessment["eligible_count"]

    rank_res = client.post(f"/api/v1/matching/rank/{assessment['id']}")
    assert rank_res.status_code == 201
    assert rank_res.json()["recommended_hospital_id"] is not None

    # 4. Retrieve persisted routing assessment (200) and unknown ID (404)
    route_id = est["id"]
    get_route_res = client.get(f"/api/v1/routing/assessments/{route_id}")
    assert get_route_res.status_code == 200
    assert get_route_res.json()["id"] == route_id
    assert "NOT live traffic-aware" in get_route_res.json()["traffic_awareness_note"]
    assert "heuristics" in get_route_res.json()["flood_heuristic_note"]

    not_found_res = client.get(f"/api/v1/routing/assessments/{uuid4()}")
    assert not_found_res.status_code == 404


def test_osrm_retries_non_retryable_4xx_and_circuit_breaker_recovery():
    breaker = OSRMCircuitBreaker(failure_threshold=2, recovery_timeout_seconds=0.05)

    # 1. Retryable 503 succeeds on 2nd attempt
    attempts = {"count": 0}

    def _flaky_503(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, json={"code": "Error"})
        return httpx.Response(
            200,
            json={"code": "Ok", "routes": [{"distance": 3000.0, "duration": 360.0}]},
        )

    res = get_osrm_route(
        19.01,
        72.83,
        19.04,
        72.85,
        client=httpx.Client(transport=httpx.MockTransport(_flaky_503)),
        breaker=breaker,
        max_retries=2,
        backoff_seconds=0.0,
    )
    assert res.routing_source == "OSRM_LIVE"
    assert attempts["count"] == 2
    assert breaker.state == "CLOSED"

    # 2. Non-retryable 400 fails immediately without retrying
    bad_attempts = {"count": 0}

    def _bad_400(request: httpx.Request) -> httpx.Response:
        bad_attempts["count"] += 1
        return httpx.Response(400, json={"code": "InvalidQuery"})

    res_400 = get_osrm_route(
        19.01,
        72.83,
        19.04,
        72.85,
        client=httpx.Client(transport=httpx.MockTransport(_bad_400)),
        breaker=breaker,
        max_retries=2,
        backoff_seconds=0.0,
    )
    assert res_400.routing_source == "FALLBACK_HAVERSINE"
    assert bad_attempts["count"] == 1

    # 3. Second failure opens circuit breaker -> short-circuits without calling OSRM
    def _timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    res_timeout = get_osrm_route(
        19.01,
        72.83,
        19.04,
        72.85,
        client=httpx.Client(transport=httpx.MockTransport(_timeout)),
        breaker=breaker,
        max_retries=1,
        backoff_seconds=0.0,
    )
    assert res_timeout.routing_source == "FALLBACK_HAVERSINE"
    assert breaker.state == "OPEN"

    short_circuit = get_osrm_route(
        19.01,
        72.83,
        19.04,
        72.85,
        client=httpx.Client(transport=httpx.MockTransport(_bad_400)),
        breaker=breaker,
    )
    assert short_circuit.routing_source == "FALLBACK_HAVERSINE"
    assert "circuit breaker OPEN" in short_circuit.warnings[0]

    # 4. After recovery timeout, HALF_OPEN allows a successful call and closes breaker
    import time

    time.sleep(0.10)
    assert breaker.state == "HALF_OPEN"
    recovered = get_osrm_route(
        19.01,
        72.83,
        19.04,
        72.85,
        client=httpx.Client(transport=httpx.MockTransport(_flaky_503)),
        breaker=breaker,
    )
    assert recovered.routing_source == "OSRM_LIVE"
    assert breaker.state == "CLOSED"


def test_get_routing_assessment_handles_db_error_safely(client, monkeypatch):
    from app.api.v1 import routing as routing_api
    from sqlalchemy.orm import Session

    def _boom(self, *args, **kwargs):
        raise SQLAlchemyError("simulated low-level db error")

    monkeypatch.setattr(Session, "scalar", _boom)
    res = client.get(f"/api/v1/routing/assessments/{uuid4()}")
    assert res.status_code == 500
    assert "simulated low-level db error" not in res.json()["detail"]
