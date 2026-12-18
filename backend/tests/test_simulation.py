def test_simulation_run_updates_readiness_logs_and_stale(seeded_client):
    res = seeded_client.post(
        "/api/v1/simulation/run",
        json={"seed": 42, "simulate_stale_count": 3},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["updated_hospitals"] == 18
    assert payload["logs_created"] == 18
    assert payload["stale_simulated"] == 3
    assert payload["data_source"] == "SIMULATED"

    # Verify 3 hospitals are now marked STALE while keeping data_source SIMULATED
    stale_res = seeded_client.get(
        "/api/v1/hospitals", params={"data_freshness": "STALE"}
    )
    assert stale_res.status_code == 200
    assert stale_res.json()["total"] == 3
    assert all(
        item["readiness"]["data_source"] == "SIMULATED"
        for item in stale_res.json()["items"]
    )

    # Verify history grew for each hospital
    first_id = seeded_client.get("/api/v1/hospitals").json()["items"][0]["id"]
    history = seeded_client.get(f"/api/v1/hospitals/{first_id}/history").json()
    assert len(history) == 2
    assert history[0]["change_reason"] == "SIMULATION_TICK"


def test_simulation_reset_restores_fresh_baseline(seeded_client):
    seeded_client.post(
        "/api/v1/simulation/run",
        json={"seed": 7, "simulate_stale_count": 4},
    )

    reset_res = seeded_client.post("/api/v1/simulation/reset")
    assert reset_res.status_code == 200
    assert reset_res.json()["updated_hospitals"] == 18

    stale_res = seeded_client.get(
        "/api/v1/hospitals", params={"data_freshness": "STALE"}
    )
    assert stale_res.status_code == 200
    assert stale_res.json()["total"] == 0

    # Verify reset left an auditable SIMULATION_RESET log entry
    first_id = seeded_client.get("/api/v1/hospitals").json()["items"][0]["id"]
    history = seeded_client.get(f"/api/v1/hospitals/{first_id}/history").json()
    assert history[0]["change_reason"] == "SIMULATION_RESET"
