from backend.csv_format import parse_rows, export_profile, EXAMPLE_CSV


def test_parses_example_csv_without_errors():
    parsed, errors = parse_rows(EXAMPLE_CSV)
    assert errors == []
    assert len(parsed) == 10


def test_parses_pound_and_comma_amounts():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        'line_item,needs,Rent,"£2,500.00",,,normal\n'
    )
    parsed, errors = parse_rows(csv_text)
    assert errors == []
    assert parsed[0]["amount"] == 2500.00


def test_empty_optional_columns_handled():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        "pot,,Rainy Day,1500.00,,,\n"
    )
    parsed, errors = parse_rows(csv_text)
    assert errors == []
    assert parsed[0]["target"] is None


def test_status_defaults_to_normal_when_blank():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        "line_item,wants,Food,400,,,\n"
    )
    parsed, errors = parse_rows(csv_text)
    assert errors == []
    assert parsed[0]["status"] == "normal"


def test_bucket_matched_case_insensitively():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        "line_item,NEEDS,Rent,900.00,,,normal\n"
    )
    parsed, errors = parse_rows(csv_text)
    assert errors == []
    assert parsed[0]["bucket"] == "needs"


def test_bad_bucket_flagged_with_row_number():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        "line_item,groceries,Food,400,,,normal\n"
    )
    parsed, errors = parse_rows(csv_text)
    assert parsed == []
    assert len(errors) == 1
    assert "Row 2" in errors[0]


def test_unparseable_amount_flagged_with_row_number():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        "line_item,needs,Rent,notanumber,,,normal\n"
    )
    parsed, errors = parse_rows(csv_text)
    assert len(errors) == 1
    assert "Row 2" in errors[0]


def test_missing_required_field_flagged():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        "income,,,2500.00,3,,\n"
    )
    parsed, errors = parse_rows(csv_text)
    assert len(errors) == 1
    assert "Row 2" in errors[0]


def test_bad_status_flagged():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        "line_item,needs,Rent,900.00,,,angry\n"
    )
    parsed, errors = parse_rows(csv_text)
    assert len(errors) == 1
    assert "Row 2" in errors[0]


def test_multiple_bad_rows_all_flagged_with_correct_row_numbers():
    csv_text = (
        "type,bucket,name,amount,day,target,status\n"
        "line_item,needs,Rent,900.00,,,normal\n"
        "line_item,bogus,Food,400,,,normal\n"
        "income,,Salary,notanumber,3,,\n"
    )
    parsed, errors = parse_rows(csv_text)
    assert len(parsed) == 1
    assert len(errors) == 2
    assert "Row 3" in errors[0]
    assert "Row 4" in errors[1]


def test_export_then_parse_round_trip():
    income_sources = [{"name": "Salary", "amount": 2500.00, "pay_day": 3}]
    line_items = [{"bucket": "needs", "name": "Rent", "amount": 900.00, "status": "normal"}]
    pots = [
        {"name": "General", "balance": 0.0, "target": None},
        {"name": "Rainy Day", "balance": 1500.00, "target": 1000.0},
    ]
    csv_text = export_profile(income_sources, line_items, pots)
    parsed, errors = parse_rows(csv_text)
    assert errors == []

    reparsed_income = [r for r in parsed if r["type"] == "income"]
    reparsed_items = [r for r in parsed if r["type"] == "line_item"]
    reparsed_pots = [r for r in parsed if r["type"] == "pot"]

    assert reparsed_income == [{"type": "income", "name": "Salary", "amount": 2500.00, "pay_day": 3}]
    assert reparsed_items == [
        {"type": "line_item", "bucket": "needs", "name": "Rent", "amount": 900.00, "status": "normal"}
    ]
    assert reparsed_pots == [
        {"type": "pot", "name": "General", "balance": 0.0, "target": None},
        {"type": "pot", "name": "Rainy Day", "balance": 1500.00, "target": 1000.0},
    ]
