def test_list_profiles_returns_fixture_profiles(client):
    resp = client.get("/api/profiles")
    assert resp.status_code == 200
    body = resp.get_json()
    assert [(p["name"], p["kind"]) for p in body] == [
        ("Profile A", "person"), ("Profile B", "person"), ("Household", "household"),
    ]


def test_household_cannot_be_deleted(client):
    household = client.get("/api/profiles").get_json()[-1]
    resp = client.delete(f"/api/profiles/{household['id']}")
    assert resp.status_code == 400


def test_rename_profile(client):
    profile_id = client.get("/api/profiles").get_json()[0]["id"]
    resp = client.put(f"/api/profiles/{profile_id}", json={"name": "Jake"})
    assert resp.status_code == 200
    assert resp.get_json()["name"] == "Jake"
    clash = client.put(f"/api/profiles/{profile_id}", json={"name": "Profile B"})
    assert clash.status_code == 400


def test_create_profile_adds_settings_and_general_pot(client):
    resp = client.post("/api/profiles", json={"name": "New Profile"})
    assert resp.status_code == 201
    profile_id = resp.get_json()["id"]

    names = [p["name"] for p in client.get("/api/profiles").get_json()]
    assert "New Profile" in names

    settings = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert settings["schedule"] == {
        "type": "monthday", "day": 3, "weekday": None,
        "week_ordinal": None, "interval_weeks": None, "anchor_date": None,
    }
    assert settings["theme"] == "light"
    assert "next_date" in settings
    assert settings["needs_pct"] == 0.5
    assert settings["wants_pct"] == 0.3
    assert settings["savings_pct"] == 0.2
    assert settings["needs_label"] == "Needs"
    assert settings["wants_label"] == "Wants"
    assert settings["savings_label"] == "Savings"

    pots = client.get(f"/api/profiles/{profile_id}/pots").get_json()
    assert [p["name"] for p in pots] == ["General"]


def test_create_profile_requires_name(client):
    resp = client.post("/api/profiles", json={"name": ""})
    assert resp.status_code == 400


def test_create_profile_rejects_duplicate_name(client):
    resp = client.post("/api/profiles", json={"name": "Profile A"})
    assert resp.status_code == 400


def test_delete_profile_removes_it(client):
    created = client.post("/api/profiles", json={"name": "Temp Profile"}).get_json()
    resp = client.delete(f"/api/profiles/{created['id']}")
    assert resp.status_code == 204

    names = [p["name"] for p in client.get("/api/profiles").get_json()]
    assert "Temp Profile" not in names


def test_get_settings_defaults(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.get(f"/api/profiles/{profile_id}/settings")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["schedule"]["type"] == "monthday"
    assert body["schedule"]["day"] == 3
    assert body["theme"] == "light"


def _default_pcts():
    return {"needs_pct": 0.5, "wants_pct": 0.3, "savings_pct": 0.2}


def test_update_schedule_monthday(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings/schedule",
        json={"schedule": {"type": "monthday", "day": 15}},
    )
    assert resp.status_code == 200
    resp = client.get(f"/api/profiles/{profile_id}/settings")
    body = resp.get_json()
    assert body["schedule"]["day"] == 15


def test_update_schedule_weekday_ordinal(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings/schedule",
        json={"schedule": {"type": "weekday_ordinal", "weekday": 4, "week_ordinal": 2}},
    )
    assert resp.status_code == 200
    body = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert body["schedule"] == {
        "type": "weekday_ordinal", "day": None, "weekday": 4,
        "week_ordinal": 2, "interval_weeks": None, "anchor_date": None,
    }


def test_update_schedule_does_not_touch_percentages_or_labels(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    client.put(f"/api/profiles/{profile_id}/settings/percentages", json={"needs_pct": 0.1, "wants_pct": 0.1, "savings_pct": 0.8})
    client.put(f"/api/profiles/{profile_id}/settings/schedule", json={"schedule": {"type": "monthday", "day": 15}})
    body = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert body["needs_pct"] == 0.1
    assert body["schedule"]["day"] == 15


def test_update_percentages(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings/percentages",
        json={"needs_pct": 0.1, "wants_pct": 0.1, "savings_pct": 0.8},
    )
    assert resp.status_code == 200
    body = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert body["needs_pct"] == 0.1
    assert body["wants_pct"] == 0.1
    assert body["savings_pct"] == 0.8


def test_update_percentages_rejects_over_100(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings/percentages",
        json={"needs_pct": 0.5, "wants_pct": 0.4, "savings_pct": 0.2},
    )
    assert resp.status_code == 400


def test_update_percentages_rejects_out_of_range(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings/percentages",
        json={"needs_pct": 1.5, "wants_pct": 0.0, "savings_pct": 0.0},
    )
    assert resp.status_code == 400


def test_update_percentages_failure_does_not_affect_labels(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    client.put(f"/api/profiles/{profile_id}/settings/labels", json={"needs_label": "Bills"})
    resp = client.put(
        f"/api/profiles/{profile_id}/settings/percentages",
        json={"needs_pct": 1.5, "wants_pct": 0.0, "savings_pct": 0.0},
    )
    assert resp.status_code == 400
    body = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert body["needs_label"] == "Bills"


def test_update_labels(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings/labels",
        json={"needs_label": "Bills", "wants_label": "Spending", "savings_label": "Savings"},
    )
    assert resp.status_code == 200
    body = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert body["needs_label"] == "Bills"
    assert body["wants_label"] == "Spending"
    assert body["savings_label"] == "Savings"


def test_update_labels_blank_falls_back_to_default(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings/labels",
        json={"needs_label": "  ", "wants_label": "Spending", "savings_label": "Savings"},
    )
    assert resp.status_code == 200
    body = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert body["needs_label"] == "Needs"
