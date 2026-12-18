def test_list_and_get_hospital_endpoints(seeded_client):
    res = seeded_client.get("/api/v1/hospitals")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 18
    assert len(data["items"]) == 18

    first_id = data["items"][0]["id"]
    detail_res = seeded_client.get(f"/api/v1/hospitals/{first_id}")
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == first_id

    readiness_res = seeded_client.get(f"/api/v1/hospitals/{first_id}/readiness")
    assert readiness_res.status_code == 200
    assert readiness_res.json()["data_source"] == "SIMULATED"
    assert readiness_res.json()["data_freshness"] == "FRESH"


def test_search_hospitals_filters(seeded_client):
    res = seeded_client.get(
        "/api/v1/hospitals/search",
        params={
            "zone": "Western Suburbs",
            "has_stroke_care": True,
            "ct_available": True,
            "min_icu_beds": 5,
        },
    )
    assert res.status_code == 200
    items = res.json()
    assert len(items) >= 1
    assert all(item["zone"] == "Western Suburbs" for item in items)
    assert all(item["has_stroke_care"] is True for item in items)
    assert all(item["readiness"]["available_icu_beds"] >= 5 for item in items)


def test_patch_readiness_updates_values_and_appends_history(seeded_client):
    hospitals = seeded_client.get("/api/v1/hospitals").json()["items"]
    target = hospitals[0]
    hospital_id = target["id"]

    patch_res = seeded_client.patch(
        f"/api/v1/hospitals/{hospital_id}/readiness",
        json={
            "available_icu_beds": 2,
            "incoming_patients": 3,
            "data_source": "MANUAL",
            "confirmation_status": "CONFIRMED",
            "change_reason": "TEST_MANUAL_UPDATE",
        },
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["available_icu_beds"] == 2
    assert updated["incoming_patients"] == 3
    assert updated["data_source"] == "MANUAL"
    assert updated["data_freshness"] == "FRESH"

    history_res = seeded_client.get(f"/api/v1/hospitals/{hospital_id}/history")
    assert history_res.status_code == 200
    logs = history_res.json()
    assert len(logs) == 2
    assert logs[0]["change_reason"] == "TEST_MANUAL_UPDATE"
    assert logs[0]["data_source"] == "MANUAL"


def test_patch_readiness_rejects_available_exceeding_total(seeded_client):
    hospitals = seeded_client.get("/api/v1/hospitals").json()["items"]
    target = hospitals[0]
    hospital_id = target["id"]
    too_many_icu = target["total_icu_beds"] + 5

    res = seeded_client.patch(
        f"/api/v1/hospitals/{hospital_id}/readiness",
        json={"available_icu_beds": too_many_icu},
    )
    assert res.status_code == 422
