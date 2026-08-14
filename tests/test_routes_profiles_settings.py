def test_list_profiles_returns_fixture_profiles(client):
    resp = client.get("/api/profiles")
    assert resp.status_code == 200
    names = sorted(p["name"] for p in resp.get_json())
    assert names == ["Profile A", "Profile B"]


def test_create_profile_adds_settings_and_general_pot(client):
    resp = client.post("/api/profiles", json={"name": "New Profile"})
    assert resp.status_code == 201
    profile_id = resp.get_json()["id"]

    names = [p["name"] for p in client.get("/api/profiles").get_json()]
    assert "New Profile" in names

    settings = client.get(f"/api/profiles/{profile_id}/settings").get_json()
    assert settings == {"reset_day": 3, "theme": "light"}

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
    assert resp.get_json() == {"reset_day": 3, "theme": "light"}


def test_update_settings(client):
    profiles = client.get("/api/profiles").get_json()
    profile_id = profiles[0]["id"]
    resp = client.put(
        f"/api/profiles/{profile_id}/settings",
        json={"reset_day": 15, "theme": "dark"},
    )
    assert resp.status_code == 200
    resp = client.get(f"/api/profiles/{profile_id}/settings")
    assert resp.get_json() == {"reset_day": 15, "theme": "dark"}
