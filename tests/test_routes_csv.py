EXAMPLE_CSV_BODY = (
    "type,bucket,name,amount,day,target,status\n"
    "income,,Salary,2500.00,3,,\n"
    "income,,Bonus,800.00,15,,\n"
    "line_item,needs,Rent,900.00,,,normal\n"
    "line_item,needs,Prescription,12.00,,,urgent\n"
    "line_item,wants,Monthly Food,400.00,,,normal\n"
    "line_item,savings,Rainy Day Fund,300.00,,,normal\n"
    "pot,,Rainy Day,1500.00,,1000,\n"
    "pot,,Car,-150.00,,2000,\n"
)


def _profile_id(client):
    return client.get("/api/profiles").get_json()[0]["id"]


def test_preview_parses_without_writing_to_db(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/csv/preview", data=EXAMPLE_CSV_BODY, content_type="text/csv"
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["errors"] == []
    assert len(body["rows"]) == 8
    assert client.get(f"/api/profiles/{pid}/income").get_json() == []


def test_preview_flags_errors_with_row_numbers(client):
    pid = _profile_id(client)
    bad_csv = "type,bucket,name,amount,day,target,status\nline_item,bogus,Food,400,,,normal\n"
    resp = client.post(f"/api/profiles/{pid}/csv/preview", data=bad_csv, content_type="text/csv")
    body = resp.get_json()
    assert len(body["errors"]) == 1
    assert "Row 2" in body["errors"][0]


def test_commit_append_writes_rows(client):
    pid = _profile_id(client)
    resp = client.post(
        f"/api/profiles/{pid}/csv/commit?mode=append", data=EXAMPLE_CSV_BODY, content_type="text/csv"
    )
    assert resp.status_code == 200
    assert resp.get_json()["imported"] == 8

    income = client.get(f"/api/profiles/{pid}/income").get_json()
    items = client.get(f"/api/profiles/{pid}/line_items").get_json()
    pots = client.get(f"/api/profiles/{pid}/pots").get_json()
    assert len(income) == 2
    assert len(items) == 4
    assert len(pots) == 3  # General + Rainy Day + Car


def test_commit_replace_wipes_existing_data_first(client):
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/income", json={"name": "Old", "amount": 1, "schedule": {"type": "monthday", "day": 1}})
    client.post(
        f"/api/profiles/{pid}/csv/commit?mode=replace", data=EXAMPLE_CSV_BODY, content_type="text/csv"
    )
    income = client.get(f"/api/profiles/{pid}/income").get_json()
    assert sorted(i["name"] for i in income) == ["Bonus", "Salary"]


def test_commit_rejects_when_any_row_has_errors(client):
    pid = _profile_id(client)
    bad_csv = "type,bucket,name,amount,day,target,status\nline_item,bogus,Food,400,,,normal\n"
    resp = client.post(f"/api/profiles/{pid}/csv/commit?mode=append", data=bad_csv, content_type="text/csv")
    assert resp.status_code == 400
    assert "errors" in resp.get_json()
    assert client.get(f"/api/profiles/{pid}/line_items").get_json() == []


def test_export_then_replace_import_round_trip(client):
    pid = _profile_id(client)
    client.post(f"/api/profiles/{pid}/income", json={"name": "Salary", "amount": 2500.00, "schedule": {"type": "monthday", "day": 3}})
    client.post(
        f"/api/profiles/{pid}/line_items",
        json={"bucket": "needs", "name": "Rent", "amount": 900.00, "status": "normal"},
    )
    client.post(f"/api/profiles/{pid}/pots", json={"name": "Rainy Day", "balance": 1500.00, "target": 1000})

    def snapshot():
        strip = lambda rows: sorted(
            [{k: v for k, v in r.items() if k != "id"} for r in rows], key=lambda r: r["name"]
        )
        return (
            strip(client.get(f"/api/profiles/{pid}/income").get_json()),
            strip(client.get(f"/api/profiles/{pid}/line_items").get_json()),
            strip(client.get(f"/api/profiles/{pid}/pots").get_json()),
        )

    before = snapshot()
    exported = client.get(f"/api/profiles/{pid}/csv/export").get_data(as_text=True)
    commit_resp = client.post(f"/api/profiles/{pid}/csv/commit?mode=replace", data=exported, content_type="text/csv")
    assert commit_resp.status_code == 200
    after = snapshot()

    assert before == after


def test_template_and_example_downloads(client):
    resp = client.get("/api/csv/template")
    assert resp.status_code == 200
    assert resp.get_data(as_text=True).strip() == "type,bucket,name,amount,day,target,status"

    resp = client.get("/api/csv/example")
    assert resp.status_code == 200
    assert "Salary,2500.00,3" in resp.get_data(as_text=True)
