from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.core.config import settings
from app.core.database import Base
from app.core.security import UserRole
from app.models.enums import DataSource
from app.models.hospital import Hospital
from app.models.stage7 import EmergencyCase, PreAlert, PreAlertStatus, RerouteApprovalStatus
from app.seeds.seed import seed_mumbai_hospitals, seed_patient_profiles
from app.services.background_worker import process_acknowledgement_timeouts
from app.services.escalation_service import trigger_pagerduty_escalation
from app.services.notification_service import send_pre_alert_email


def _setup_stroke_case_inputs(client, db_session):
    seed_mumbai_hospitals(db_session)
    seed_patient_profiles(db_session)
    hospitals = client.get("/api/v1/hospitals").json()["items"]
    stroke_hosp = next(h for h in hospitals if h["has_stroke_care"] and h["has_ct_scan"])
    other_stroke = next(
        h
        for h in hospitals
        if h["has_stroke_care"] and h["has_ct_scan"] and h["id"] != stroke_hosp["id"]
    )
    profiles = client.get("/api/v1/patients/profiles").json()["items"]
    stroke_pat = next(p for p in profiles if p["emergency_category"] == "STROKE")
    return stroke_pat, stroke_hosp, other_stroke, hospitals


def test_stage7_models_compile_for_postgresql():
    pg_dialect = postgresql.dialect()
    for tname in (
        "emergency_cases",
        "pre_alerts",
        "hospital_acknowledgements",
        "escalation_events",
        "reroute_events",
    ):
        ddl = str(CreateTable(Base.metadata.tables[tname]).compile(dialect=pg_dialect))
        assert f"CREATE TABLE {tname}" in ddl


def test_pre_alert_creation_simulated_and_duplicate_prevention(client, db_session):
    pat, hosp, _, _ = _setup_stroke_case_inputs(client, db_session)

    res = client.post(
        "/api/v1/alerts/pre-alerts",
        json={
            "case_ref": "CASE-MUM-001",
            "patient_profile_id": pat["id"],
            "hospital_id": hosp["id"],
            "pickup_lat": 19.0178,
            "pickup_lon": 72.8478,
            "priority": "CRITICAL",
            "estimated_arrival_minutes": 14.0,
            "route_distance_meters": 5200.0,
            "eta_provenance": "OSRM_LIVE",
            "suitability_score": 84.5,
            "auto_send": True,
        },
    )
    assert res.status_code == 201
    alert = res.json()
    assert alert["status"] == "PENDING"
    assert alert["notification_mode"] == "SIMULATED"
    assert alert["delivery_status"] == "SIMULATED"
    assert alert["external_message_id"].startswith("sim-resend-")
    assert "patient" in alert["payload_snapshot"]
    assert "aadhaar" not in str(alert["payload_snapshot"]).lower()

    # Duplicate active pre-alert prevented
    dup_res = client.post(
        "/api/v1/alerts/pre-alerts",
        json={
            "case_id": alert["case_id"],
            "patient_profile_id": pat["id"],
            "hospital_id": hosp["id"],
            "pickup_lat": 19.0178,
            "pickup_lon": 72.8478,
        },
    )
    assert dup_res.status_code == 409

    # Duplicate email notification send prevented
    resend_dup = client.post(f"/api/v1/alerts/pre-alerts/{alert['id']}/send")
    assert resend_dup.status_code == 409


def test_resend_live_success_and_failure(monkeypatch):
    monkeypatch.setattr(settings, "resend_api_key", "re_test_dummy_key")
    payload = {"patient": {"case_ref": "C1", "emergency_category": "STROKE", "severity": "HIGH"}}

    ok_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"id": "msg_resend_123"})
        )
    )
    ok_res = send_pre_alert_email(
        to_email="ed@sim.local", payload=payload, client=ok_client
    )
    assert ok_res.notification_mode.value == "RESEND_LIVE"
    assert ok_res.delivery_status.value == "SENT"
    assert ok_res.external_message_id == "msg_resend_123"

    err_client = httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(500, json={"error": "fail"}))
    )
    err_res = send_pre_alert_email(
        to_email="ed@sim.local", payload=payload, client=err_client
    )
    assert err_res.delivery_status.value == "FAILED"
    assert err_res.external_message_id is None


def test_pagerduty_simulated_and_live_failure(monkeypatch):
    # Simulated when unconfigured
    monkeypatch.setattr(settings, "pagerduty_routing_key", None)
    sim = trigger_pagerduty_escalation(
        dedup_key="k1", summary="test", severity="critical", custom_details={}
    )
    assert sim.provider == "SIMULATED"
    assert sim.status.value == "SIMULATED"

    # Live failure
    monkeypatch.setattr(settings, "pagerduty_routing_key", "pd_test_key")
    fail_client = httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(503, json={"status": "err"}))
    )
    fail = trigger_pagerduty_escalation(
        dedup_key="k2",
        summary="test",
        severity="critical",
        custom_details={},
        client=fail_client,
    )
    assert fail.provider == "PAGERDUTY_LIVE"
    assert fail.status.value == "FAILED"


def test_hospital_acknowledgement_isolation_and_state_transitions(
    role_client_factory, client, db_session
):
    pat, hosp_a, hosp_b, _ = _setup_stroke_case_inputs(client, db_session)

    alert = client.post(
        "/api/v1/alerts/pre-alerts",
        json={
            "patient_profile_id": pat["id"],
            "hospital_id": hosp_a["id"],
            "pickup_lat": 19.01,
            "pickup_lon": 72.84,
        },
    ).json()
    alert_id = alert["id"]

    staff_a = role_client_factory(UserRole.HOSPITAL_STAFF, hospital_id=hosp_a["id"])
    staff_b = role_client_factory(UserRole.HOSPITAL_STAFF, hospital_id=hosp_b["id"])

    # Staff B cannot see or acknowledge Staff A's alert
    assert staff_b.get(f"/api/v1/alerts/pre-alerts/{alert_id}").status_code == 403
    assert (
        staff_b.post(
            f"/api/v1/alerts/pre-alerts/{alert_id}/acknowledge",
            json={"preparation_status": "PREPARING"},
        ).status_code
        == 403
    )

    # Staff A sees incoming alert and acknowledges
    inc_res = staff_a.get("/api/v1/alerts/hospital/incoming")
    assert inc_res.status_code == 200
    assert inc_res.json()["total"] == 1

    ack_res = staff_a.post(
        f"/api/v1/alerts/pre-alerts/{alert_id}/acknowledge",
        json={"preparation_status": "PREPARING", "notes": "CT suite cleared"},
    )
    assert ack_res.status_code == 200
    assert ack_res.json()["status"] == "ACKNOWLEDGED"

    # Duplicate acknowledgement rejected
    dup_ack = staff_a.post(
        f"/api/v1/alerts/pre-alerts/{alert_id}/acknowledge",
        json={"preparation_status": "READY"},
    )
    assert dup_ack.status_code == 409

    # Preparation update allowed
    prep_res = staff_a.patch(
        f"/api/v1/alerts/pre-alerts/{alert_id}/preparation",
        json={"preparation_status": "READY"},
    )
    assert prep_res.status_code == 200
    assert prep_res.json()["preparation_status"] == "READY"


def test_timeout_worker_escalates_and_initiates_reroute_idempotently(client, db_session):
    pat, hosp_a, _, _ = _setup_stroke_case_inputs(client, db_session)
    alert = client.post(
        "/api/v1/alerts/pre-alerts",
        json={
            "patient_profile_id": pat["id"],
            "hospital_id": hosp_a["id"],
            "pickup_lat": 19.01,
            "pickup_lon": 72.84,
            "priority": "CRITICAL",
        },
    ).json()

    # Fast-forward past expiration
    future = datetime.now(timezone.utc) + timedelta(seconds=120)
    res1 = process_acknowledgement_timeouts(db_session, now=future)
    assert res1.timed_out_alerts == 1
    assert res1.escalations_triggered == 1
    assert res1.reroutes_initiated == 1

    # Re-running worker is idempotent
    res2 = process_acknowledgement_timeouts(db_session, now=future)
    assert res2.timed_out_alerts == 0
    assert res2.escalations_triggered == 0
    assert res2.reroutes_initiated == 0

    # Destination was NOT auto-changed without dispatcher approval
    case_row = db_session.query(EmergencyCase).filter(EmergencyCase.id == UUID(alert["case_id"])).one()
    assert str(case_row.current_hospital_id) == hosp_a["id"]


def test_rerouting_workflows_approval_rejection_override_and_loop_guard(
    role_client_factory, client, db_session
):
    pat, hosp_a, hosp_b, _ = _setup_stroke_case_inputs(client, db_session)

    alert = client.post(
        "/api/v1/alerts/pre-alerts",
        json={
            "patient_profile_id": pat["id"],
            "hospital_id": hosp_a["id"],
            "pickup_lat": 19.01,
            "pickup_lon": 72.84,
        },
    ).json()
    case_id = alert["case_id"]

    # 1. Hospital A loses ICU beds -> evaluate rerouting
    client.patch(
        f"/api/v1/hospitals/{hosp_a['id']}/readiness",
        json={"available_icu_beds": 0, "data_source": "LIVE"},
    )
    eval_res = client.post(
        f"/api/v1/rerouting/evaluate/{case_id}",
        json={"trigger_reason": "ICU availability dropped to 0"},
    )
    assert eval_res.status_code == 201
    ev = eval_res.json()
    assert ev["approval_status"] == "PENDING_APPROVAL"
    assert ev["proposed_hospital_id"] is not None
    assert "Previous destination:" in ev["explanation"]
    assert "Recommendation pending dispatcher approval." in ev["explanation"]

    # 2. Duplicate pending reroute prevented
    dup_eval = client.post(
        f"/api/v1/rerouting/evaluate/{case_id}",
        json={"trigger_reason": "Duplicate trigger"},
    )
    assert dup_eval.status_code == 409

    # 3. Dispatcher rejects first reroute -> destination stays hosp_a
    dispatcher = role_client_factory(UserRole.DISPATCHER)
    rej_res = dispatcher.post(
        f"/api/v1/rerouting/events/{ev['id']}/reject",
        json={"notes": "Ambulance 2 mins away"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["approval_status"] == "REJECTED"

    # 4. Hospital A reports unable to accept -> auto-triggers reassessment
    staff_a = role_client_factory(UserRole.HOSPITAL_STAFF, hospital_id=hosp_a["id"])
    unab_res = staff_a.post(
        f"/api/v1/alerts/pre-alerts/{alert['id']}/unable-to-accept",
        json={"reason": "CT scanner fault", "trigger_reassessment": True},
    )
    assert unab_res.status_code == 200

    hist = dispatcher.get(f"/api/v1/rerouting/cases/{case_id}/history").json()
    pending_ev = next(x for x in hist if x["approval_status"] == "PENDING_APPROVAL")

    # 5. Dispatcher approves reroute -> diverts hosp_a, pre-alerts proposed hospital
    app_res = dispatcher.post(f"/api/v1/rerouting/events/{pending_ev['id']}/approve")
    assert app_res.status_code == 200
    approved = app_res.json()
    assert approved["approval_status"] == "APPROVED"

    old_alert = client.get(f"/api/v1/alerts/pre-alerts/{alert['id']}").json()
    assert old_alert["status"] == "UNABLE_TO_ACCEPT"  # or DIVERTED if it was PENDING

    # 6. Manual override with reason
    eval2 = dispatcher.post(
        f"/api/v1/rerouting/evaluate/{case_id}",
        json={"trigger_reason": "Specialist unavailable"},
    ).json()
    ovr_res = dispatcher.post(
        f"/api/v1/rerouting/events/{eval2['id']}/manual-override",
        json={"hospital_id": hosp_b["id"], "reason": "Dispatcher radio confirmation"},
    )
    assert ovr_res.status_code == 200
    assert ovr_res.json()["approval_status"] == "MANUAL_OVERRIDE"
    assert ovr_res.json()["approved_hospital_id"] == hosp_b["id"]

    # 7. Infinite reroute loop prevention
    case_obj = db_session.query(EmergencyCase).filter(EmergencyCase.id == UUID(case_id)).one()
    case_obj.reroute_count = settings.max_reroutes_per_case
    db_session.commit()
    loop_res = dispatcher.post(
        f"/api/v1/rerouting/evaluate/{case_id}",
        json={"trigger_reason": "Loop test"},
    )
    assert loop_res.status_code == 409


def test_rerouting_no_eligible_alternative_when_all_unverified(client, db_session):
    pat, hosp_a, _, _ = _setup_stroke_case_inputs(client, db_session)
    alert = client.post(
        "/api/v1/alerts/pre-alerts",
        json={
            "patient_profile_id": pat["id"],
            "hospital_id": hosp_a["id"],
            "pickup_lat": 19.01,
            "pickup_lon": 72.84,
        },
    ).json()

    # Mark all hospitals UNCONFIRMED
    from app.models.enums import ConfirmationStatus
    from app.models.hospital import HospitalReadiness

    for r in db_session.query(HospitalReadiness).all():
        r.confirmation_status = ConfirmationStatus.UNCONFIRMED
    db_session.commit()

    eval_res = client.post(
        f"/api/v1/rerouting/evaluate/{alert['case_id']}",
        json={"trigger_reason": "All hospitals unverified"},
    )
    assert eval_res.status_code == 201
    data = eval_res.json()
    assert data["approval_status"] == "NO_ALTERNATIVE"
    assert data["proposed_hospital_id"] is None
    assert "No verified eligible alternative hospital is available" in data["explanation"]
