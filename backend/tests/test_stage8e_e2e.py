"""Stage 8E End-to-End 15-Step Integration & Security Audit Test."""

from uuid import uuid4

from app.core.security import UserRole, create_access_token
from app.seeds.seed import seed_mumbai_hospitals
from app.services.routing_service import RouteEstimate
from app.services.weather_service import WeatherAssessment


def test_complete_15_step_golden_hour_workflow(
    role_client_factory, unauthenticated_client, db_session, monkeypatch
):
    seed_mumbai_hospitals(db_session)

    # Mock external OSRM & Open-Meteo HTTP calls so E2E is deterministic
    from app.api.v1 import routing as routing_api

    monkeypatch.setattr(
        routing_api,
        "get_osrm_route",
        lambda olat, olon, dlat, dlon: RouteEstimate(
            origin_lat=olat,
            origin_lon=olon,
            dest_lat=dlat,
            dest_lon=dlon,
            distance_meters=5500.0,
            baseline_duration_seconds=780.0,
            baseline_eta_minutes=13.0,
            route_geojson={
                "type": "LineString",
                "coordinates": [[olon, olat], [dlon, dlat]],
            },
            routing_source="OSRM_LIVE",
            is_fallback=False,
            warnings=[],
        ),
    )
    monkeypatch.setattr(
        routing_api,
        "fetch_weather_for_location",
        lambda lat, lon, corridors_crossed=None: WeatherAssessment(
            latitude=lat,
            longitude=lon,
            weather_source="OPEN_METEO_LIVE",
            precipitation_mm=4.0,
            rain_mm=4.0,
            wind_speed_kmh=12.0,
            weather_code=61,
            risk_level="MODERATE",
            penalty_multiplier=0.10,
            corridors_crossed=corridors_crossed or [],
            warnings=[],
        ),
    )

    # 1. Dispatcher authenticates
    dispatcher = role_client_factory(UserRole.DISPATCHER)

    # 2. Dispatcher views hospital readiness and provenance
    hosp_res = dispatcher.get("/api/v1/hospitals")
    assert hosp_res.status_code == 200
    assert hosp_res.json()["total"] == 18
    assert all(h["is_simulated"] is True for h in hosp_res.json()["items"])

    # 3. Dispatcher creates an emergency patient profile
    pat_res = dispatcher.post(
        "/api/v1/patients/profiles",
        json={
            "profile_code": "PAT-E2E-001",
            "emergency_category": "STROKE",
            "age_years": 62,
            "age_category": "ADULT",
            "chief_complaint": "Sudden hemiparesis and slurred speech",
            "symptoms": ["hemiparesis", "dysarthria"],
            "severity": "CRITICAL",
            "consciousness_status": "ALERT",
            "breathing_status": "NORMAL",
            "pregnancy_status": "NOT_APPLICABLE",
            "data_source": "MANUAL",
            "verification_status": "CONFIRMED",
        },
    )
    assert pat_res.status_code == 201
    profile_id = pat_res.json()["id"]

    # 4 & 6. Routing estimates + FCAW assessment
    route_res = dispatcher.post(
        "/api/v1/routing/assess-hospitals",
        json={"origin_lat": 19.0178, "origin_lon": 72.8478, "include_weather": True},
    )
    assert route_res.status_code == 201
    eta_map = route_res.json()["eta_minutes_by_hospital"]
    assert "NOT live traffic-aware" in route_res.json()["routes"][0]["traffic_awareness_note"]

    assess_res = dispatcher.post(
        f"/api/v1/matching/assess/{profile_id}",
        json={"eta_minutes_by_hospital": eta_map},
    )
    assert assess_res.status_code == 201
    assessment_id = assess_res.json()["id"]

    # 5. Explainable hospital rankings
    rank_res = dispatcher.post(f"/api/v1/matching/rank/{assessment_id}")
    assert rank_res.status_code == 201
    ranking = rank_res.json()
    top_hospital_id = ranking["summary"]["best_hospital_id"]
    assert top_hospital_id is not None

    # 7. Dispatcher selects and confirms destination -> creates & sends pre-alert
    alert_res = dispatcher.post(
        "/api/v1/alerts/pre-alerts",
        json={
            "case_ref": "CASE-E2E-101",
            "patient_profile_id": profile_id,
            "hospital_id": top_hospital_id,
            "pickup_lat": 19.0178,
            "pickup_lon": 72.8478,
            "priority": "CRITICAL",
            "estimated_arrival_minutes": eta_map[top_hospital_id],
            "suitability_score": ranking["summary"]["best_hospital_score"],
            "auto_send": True,
        },
    )
    assert alert_res.status_code == 201
    alert = alert_res.json()
    case_id = alert["case_id"]
    alert_id = alert["id"]
    assert alert["delivery_status"] == "SIMULATED"

    # 8, 9, 10. Hospital staff receives alert, acknowledges, and updates preparation
    staff = role_client_factory(UserRole.HOSPITAL_STAFF, hospital_id=top_hospital_id)
    incoming = staff.get("/api/v1/alerts/hospital/incoming")
    assert incoming.status_code == 200
    assert incoming.json()["total"] == 1

    ack = staff.post(
        f"/api/v1/alerts/pre-alerts/{alert_id}/acknowledge",
        json={"preparation_status": "PREPARING", "notes": "Stroke team alerted"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"

    prep = staff.patch(
        f"/api/v1/alerts/pre-alerts/{alert_id}/preparation",
        json={"preparation_status": "READY"},
    )
    assert prep.status_code == 200
    assert prep.json()["preparation_status"] == "READY"

    # 11 & 12. Ambulance crew authenticates with case-scoped token & sees only its case
    crew = role_client_factory(UserRole.AMBULANCE_CREW, case_id=case_id)
    crew_alerts = crew.get("/api/v1/alerts/pre-alerts")
    assert crew_alerts.status_code == 200
    assert crew_alerts.json()["total"] == 1
    assert crew_alerts.json()["items"][0]["hospital_id"] == top_hospital_id

    # Malformed case_id claim in token is rejected cleanly with 401 (never 500)
    bad_crew_tok = create_access_token("bad-crew", UserRole.AMBULANCE_CREW, case_id="not-a-uuid")
    assert (
        unauthenticated_client.get(
            "/api/v1/alerts/pre-alerts",
            headers={"Authorization": f"Bearer {bad_crew_tok}"},
        ).status_code
        == 401
    )

    # 13. Reroute evaluated -> remains PENDING_APPROVAL until dispatcher approves
    reroute_res = dispatcher.post(
        f"/api/v1/rerouting/evaluate/{case_id}",
        json={"trigger_reason": "CT maintenance"},
    )
    assert reroute_res.status_code == 201
    reroute_ev = reroute_res.json()
    assert reroute_ev["approval_status"] == "PENDING_APPROVAL"
    proposed_hospital_id = reroute_ev["proposed_hospital_id"]
    assert proposed_hospital_id != top_hospital_id

    # Ambulance still sees original destination until dispatcher approves
    crew_before = crew.get("/api/v1/alerts/pre-alerts").json()["items"]
    assert any(
        a["hospital_id"] == top_hospital_id and a["status"] == "ACKNOWLEDGED"
        for a in crew_before
    )

    # 14. Dispatcher approves reroute -> ambulance sees new approved destination
    app_res = dispatcher.post(f"/api/v1/rerouting/events/{reroute_ev['id']}/approve")
    assert app_res.status_code == 200
    assert app_res.json()["approval_status"] == "APPROVED"

    crew_after = crew.get("/api/v1/alerts/pre-alerts").json()["items"]
    old_alert_after = next(a for a in crew_after if a["id"] == alert_id)
    new_alert_after = next(a for a in crew_after if a["hospital_id"] == proposed_hospital_id)
    assert old_alert_after["status"] == "DIVERTED"
    assert new_alert_after["status"] == "PENDING"

    # 15. Audit logs preserve reroute history
    hist = crew.get(f"/api/v1/rerouting/cases/{case_id}/history")
    assert hist.status_code == 200
    assert len(hist.json()) == 1
    assert hist.json()[0]["approved_hospital_id"] == proposed_hospital_id
