from datetime import date

from backend.statements import guess_mapping, parse_amount, parse_date, read_statement

MONZO_STYLE = """Transaction ID,Date,Time,Type,Name,Emoji,Category,Amount,Currency,Local amount,Local currency,Notes and #tags,Address,Receipt,Description,Category split,Money Out,Money In
tx_1,01/12/2026,09:00:00,Faster payment,Landlord,,Bills,-575.00,GBP,-575.00,GBP,,,,RENT DEC,,-575.00,
tx_2,02/12/2026,10:30:00,Card payment,Tesco,,Groceries,-23.40,GBP,-23.40,GBP,,,,TESCO STORES,,-23.40,
tx_3,28/11/2026,08:00:00,Faster payment,Employer,,Income,742.00,GBP,742.00,GBP,,,,SALARY,,,742.00
"""

BARCLAYS_STYLE = """Account summary
Number,Date,Account,Amount,Subcategory,Memo
,03/12/2026,20-00-00 12345678,-24.99,Direct Debit,PUREGYM
,05/12/2026,20-00-00 12345678,-61.48,Direct Debit,CAR INSURE LTD
"""

PAID_IN_OUT = """Date,Description,Paid out,Paid in,Balance
2026-12-07,PHONE CO,162.50,,49.85
2026-12-05,CAR INSURE,61.48,,212.35
2026-12-01,TRANSFER FROM JAKE,,100.00,273.83
"""

OFX = """OFXHEADER:100
DATA:OFXSGML
<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261203<TRNAMT>-24.99<FITID>A1<NAME>PUREGYM</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261209120000<TRNAMT>520.00<FITID>A2<NAME>SALARY<MEMO>ACME LTD</STMTTRN>
</BANKTRANLIST><LEDGERBAL><BALAMT>532.40<DTASOF>20261209</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""


def test_parse_amount_variants():
    assert parse_amount("£1,234.50") == 1234.5
    assert parse_amount("(12.00)") == -12.0
    assert parse_amount("12.00 DR") == -12.0
    assert parse_amount("12.00CR") == 12.0
    assert parse_amount("−36.22") == -36.22
    assert parse_amount("") is None
    assert parse_amount("n/a") is None


def test_parse_date_variants():
    assert parse_date("03/12/2026") == date(2026, 12, 3)
    assert parse_date("2026-12-03T10:00:00Z") == date(2026, 12, 3)
    assert parse_date("3 Dec 2026") == date(2026, 12, 3)
    assert parse_date("12/03/2026", "mdy") == date(2026, 12, 3)
    assert parse_date("03/12/26 09:15") == date(2026, 12, 3)


def test_monzo_style_csv():
    out = read_statement(MONZO_STYLE)
    assert out["kind"] == "csv"
    assert not out["needs_mapping"]
    amounts = sorted(t["amount"] for t in out["transactions"])
    assert amounts == [-575.0, -23.4, 742.0]
    rent = next(t for t in out["transactions"] if t["amount"] == -575.0)
    assert rent["date"] == date(2026, 12, 1)
    assert "Landlord" in rent["description"]


def test_preamble_and_memo_csv():
    out = read_statement(BARCLAYS_STYLE)
    assert [t["amount"] for t in out["transactions"]] == [-24.99, -61.48]
    assert out["transactions"][0]["description"] == "PUREGYM"


def test_paid_in_out_with_balance_newest_first():
    out = read_statement(PAID_IN_OUT)
    assert [t["amount"] for t in out["transactions"]] == [-162.5, -61.48, 100.0]
    assert out["balance"] == {"amount": 49.85, "date": date(2026, 12, 7)}


def test_ids_stable_across_reimport():
    a = read_statement(PAID_IN_OUT)["transactions"]
    b = read_statement(PAID_IN_OUT)["transactions"]
    assert [t["external_id"] for t in a] == [t["external_id"] for t in b]
    assert len({t["external_id"] for t in a}) == 3


def test_ofx():
    out = read_statement(OFX)
    assert out["kind"] == "ofx"
    assert [(t["date"], t["amount"]) for t in out["transactions"]] == [(date(2026, 12, 3), -24.99), (date(2026, 12, 9), 520.0)]
    assert out["transactions"][1]["description"] == "SALARY · ACME LTD"
    assert out["transactions"][0]["external_id"] == "ofx:A1"
    assert out["balance"]["amount"] == 532.40


def test_odd_headers_guessed_from_values():
    out = read_statement("When,Payee,Value\n28/11/2026,Employer,742.00\n29/11/2026,Tesco,-12.40\n")
    assert [(t["amount"], t["description"]) for t in out["transactions"]] == [(742.0, "Employer"), (-12.4, "Tesco")]


def test_unknown_layout_asks_for_mapping_then_remembers():
    text = "When,What,How much\nsoon,Rent,-575\n01/12/2026,Rent,-575\n"
    first = read_statement(text)
    assert first["needs_mapping"]
    mapping = {**guess_mapping(first["headers"]), "date": 0, "amount": 2, "description": [1]}
    second = read_statement(text, mapping=mapping)
    assert [t["amount"] for t in second["transactions"]] == [-575.0]
    assert second["errors"] == ["Row 1: couldn't read the date or amount"]
    third = read_statement(text, saved_mappings={first["signature"]: mapping})
    assert third["known"] and third["transactions"][0]["description"] == "Rent"


def _account(client):
    pid = client.get("/api/profiles").get_json()[0]["id"]
    return client.post(f"/api/profiles/{pid}/accounts", json={"name": "Bills", "role": "bills", "balance": 10}).get_json()


def test_import_route_dedupes_and_sets_balance(client):
    acc = _account(client)
    preview = client.post(f"/api/accounts/{acc['id']}/statement/preview", json={"text": PAID_IN_OUT}).get_json()
    assert preview["count"] == 3 and preview["balance"]["amount"] == 49.85
    first = client.post(f"/api/accounts/{acc['id']}/statement/import", json={"text": PAID_IN_OUT, "use_balance": True}).get_json()
    assert first == {"imported": 3, "new": 3, "through": "2026-12-07", "balance_updated": True}
    again = client.post(f"/api/accounts/{acc['id']}/statement/import", json={"text": PAID_IN_OUT}).get_json()
    assert again["new"] == 0
    accounts = client.get("/api/accounts").get_json()
    assert accounts[0]["balance"] == 49.85 and accounts[0]["balance_source"] == "import"
    assert accounts[0]["txn_through"] == "2026-12-07"
    txns = client.get(f"/api/accounts/{acc['id']}/transactions").get_json()
    assert [t["amount"] for t in txns] == [-162.5, -61.48, 100.0]


def test_import_route_rejects_unreadable(client):
    acc = _account(client)
    resp = client.post(f"/api/accounts/{acc['id']}/statement/import", json={"text": "a,b\n1,2\n"})
    assert resp.status_code == 400
