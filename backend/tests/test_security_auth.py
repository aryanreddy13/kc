from app.core.security import UserRole, create_access_token
from app.seeds.seed import seed_mumbai_hospitals


def test_unauthenticated_requests_rejected_with_401(unauthenticated_client):
    # Health endpoint remains public
    assert unauthenticated_client.get("/api/v1/health").status_code == 200

    # Protected endpoints reject unauthenticated requests
    assert unauthenticated_client.get("/api/v1/hospitals").status_code == 401
    assert unauthenticated_client.get("/api/v1/patients/profiles").status_code == 401
    assert (
        unauthenticated_client.get("/api/v1/matching/weights/STROKE").status_code == 401
    )
    assert (
        unauthenticated_client.get(
            "/api/v1/routing/weather", params={"latitude": 19.0, "longitude": 72.8}
        ).status_code
        == 401
    )
    assert unauthenticated_client.post("/api/v1/simulation/run").status_code == 401


def test_tampered_and_expired_tokens_rejected(unauthenticated_client):
    bad_headers = {"Authorization": "Bearer invalid.token.signature"}
    assert (
        unauthenticated_client.get("/api/v1/hospitals", headers=bad_headers).status_code
        == 401
    )

    expired_token = create_access_token(
        subject="expired-user", role=UserRole.ADMIN, expires_minutes=-5
    )
    exp_headers = {"Authorization": f"Bearer {expired_token}"}
    assert (
        unauthenticated_client.get("/api/v1/hospitals", headers=exp_headers).status_code
        == 401
    )


def test_rbac_enforces_role_boundaries(role_client_factory, db_session):
    seed_mumbai_hospitals(db_session)

    dispatcher = role_client_factory(UserRole.DISPATCHER)
    staff = role_client_factory(UserRole.HOSPITAL_STAFF)
    admin = role_client_factory(UserRole.ADMIN)

    # Dispatcher can read hospitals and access patient/matching endpoints, but NOT run simulation or patch readiness
    h_res = dispatcher.get("/api/v1/hospitals")
    assert h_res.status_code == 200
    hospital_id = h_res.json()["items"][0]["id"]

    assert dispatcher.get("/api/v1/patients/profiles").status_code == 200
    assert dispatcher.get("/api/v1/matching/weights/STROKE").status_code == 200
    assert dispatcher.post("/api/v1/simulation/run").status_code == 403
    assert (
        dispatcher.patch(
            f"/api/v1/hospitals/{hospital_id}/readiness",
            json={"available_icu_beds": 1},
        ).status_code
        == 403
    )

    # Hospital staff can read hospitals and patch their OWN hospital's readiness,
    # but CANNOT patch another hospital's readiness, access patient profiles, or run simulations
    other_hospital_id = h_res.json()["items"][1]["id"]
    staff_a = role_client_factory(UserRole.HOSPITAL_STAFF, hospital_id=hospital_id)
    assert staff_a.get("/api/v1/hospitals").status_code == 200
    assert (
        staff_a.patch(
            f"/api/v1/hospitals/{hospital_id}/readiness",
            json={"available_icu_beds": 1},
        ).status_code
        == 200
    )
    assert (
        staff_a.patch(
            f"/api/v1/hospitals/{other_hospital_id}/readiness",
            json={"available_icu_beds": 1},
        ).status_code
        == 403
    )
    assert staff_a.get("/api/v1/patients/profiles").status_code == 403
    assert staff_a.post("/api/v1/simulation/run").status_code == 403

    # Admin can run simulation
    assert admin.post("/api/v1/simulation/run", json={"seed": 1}).status_code == 200


def test_cors_restrictive_origins(unauthenticated_client):
    allowed = unauthenticated_client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    disallowed = unauthenticated_client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") is None


def test_ambulance_crew_case_isolation_and_restrictions(role_client_factory, db_session):
    from uuid import uuid4
    from app.seeds.seed import seed_patient_profiles

    seed_mumbai_hospitals(db_session)
    seed_patient_profiles(db_session)

    admin = role_client_factory(UserRole.ADMIN)
    hospitals = admin.get("/api/v1/hospitals").json()["items"]
    profiles = admin.get("/api/v1/patients/profiles").json()["items"]

    alert = admin.post(
        "/api/v1/alerts/pre-alerts",
        json={
            "patient_profile_id": profiles[0]["id"],
            "hospital_id": hospitals[0]["id"],
            "pickup_lat": 19.01,
            "pickup_lon": 72.84,
        },
    ).json()
    assigned_case_id = alert["case_id"]
    unrelated_case_id = str(uuid4())

    crew = role_client_factory(UserRole.AMBULANCE_CREW, case_id=assigned_case_id)
    # Allowed: own case pre-alerts, own case reroute history, destination hospital, routing estimate
    own_alerts = crew.get("/api/v1/alerts/pre-alerts")
    assert own_alerts.status_code == 200
    assert own_alerts.json()["total"] == 1
    assert crew.get(f"/api/v1/rerouting/cases/{assigned_case_id}/history").status_code == 200
    assert crew.get(f"/api/v1/hospitals/{hospitals[0]['id']}").status_code == 200

    # Forbidden: unrelated case, all patient profiles, approve reroute, simulation
    assert (
        crew.get("/api/v1/alerts/pre-alerts", params={"case_id": unrelated_case_id}).status_code
        == 403
    )
    assert crew.get(f"/api/v1/rerouting/cases/{unrelated_case_id}/history").status_code == 403
    assert crew.get("/api/v1/patients/profiles").status_code == 403
    assert crew.post("/api/v1/simulation/run").status_code == 403
