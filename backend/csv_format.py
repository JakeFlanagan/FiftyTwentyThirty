import csv
import io

FIELDNAMES = ["type", "bucket", "name", "amount", "day", "target", "status"]
VALID_BUCKETS = {"needs", "wants", "savings"}
VALID_STATUSES = {"normal", "warning", "urgent"}


class RowError(Exception):
    pass


def _parse_amount(raw, row_num, field_label):
    raw = (raw or "").strip()
    if raw == "":
        raise RowError(f"Row {row_num}: {field_label} is required")
    cleaned = raw.replace("£", "").replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        raise RowError(f"Row {row_num}: {field_label} '{raw}' is not a valid amount")


def _parse_income_row(raw_row, row_num):
    name = (raw_row.get("name") or "").strip()
    if not name:
        raise RowError(f"Row {row_num}: income name is required")
    amount = _parse_amount(raw_row.get("amount"), row_num, "amount")
    day_raw = (raw_row.get("day") or "").strip()
    if not day_raw:
        raise RowError(f"Row {row_num}: income day is required")
    try:
        pay_day = int(day_raw)
    except ValueError:
        raise RowError(f"Row {row_num}: day '{day_raw}' is not a valid integer")
    return {"type": "income", "name": name, "amount": amount, "pay_day": pay_day}


def _parse_line_item_row(raw_row, row_num):
    bucket = (raw_row.get("bucket") or "").strip().lower()
    if bucket not in VALID_BUCKETS:
        raise RowError(f"Row {row_num}: bucket '{raw_row.get('bucket')}' must be needs, wants, or savings")
    name = (raw_row.get("name") or "").strip()
    if not name:
        raise RowError(f"Row {row_num}: line item name is required")
    amount = _parse_amount(raw_row.get("amount"), row_num, "amount")
    status = (raw_row.get("status") or "").strip().lower() or "normal"
    if status not in VALID_STATUSES:
        raise RowError(f"Row {row_num}: status '{status}' must be normal, warning, or urgent")
    return {"type": "line_item", "bucket": bucket, "name": name, "amount": amount, "status": status}


def _parse_pot_row(raw_row, row_num):
    name = (raw_row.get("name") or "").strip()
    if not name:
        raise RowError(f"Row {row_num}: pot name is required")
    balance = _parse_amount(raw_row.get("amount"), row_num, "balance")
    target_raw = (raw_row.get("target") or "").strip()
    target = _parse_amount(target_raw, row_num, "target") if target_raw else None
    return {"type": "pot", "name": name, "balance": balance, "target": target}


def parse_rows(csv_text):
    reader = csv.DictReader(io.StringIO(csv_text))
    parsed = []
    errors = []
    for row_num, raw_row in enumerate(reader, start=2):  # header is row 1
        row_type = (raw_row.get("type") or "").strip().lower()
        try:
            if row_type == "income":
                parsed.append(_parse_income_row(raw_row, row_num))
            elif row_type == "line_item":
                parsed.append(_parse_line_item_row(raw_row, row_num))
            elif row_type == "pot":
                parsed.append(_parse_pot_row(raw_row, row_num))
            else:
                raise RowError(f"Row {row_num}: unknown type '{raw_row.get('type')}'")
        except RowError as exc:
            errors.append(str(exc))
    return parsed, errors


def export_profile(income_sources, line_items, pots):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=FIELDNAMES)
    writer.writeheader()
    for src in income_sources:
        writer.writerow({
            "type": "income", "bucket": "", "name": src["name"],
            "amount": f"{src['amount']:.2f}", "day": src["pay_day"],
            "target": "", "status": "",
        })
    for item in line_items:
        writer.writerow({
            "type": "line_item", "bucket": item["bucket"], "name": item["name"],
            "amount": f"{item['amount']:.2f}", "day": "", "target": "",
            "status": item["status"],
        })
    for pot in pots:
        writer.writerow({
            "type": "pot", "bucket": "", "name": pot["name"],
            "amount": f"{pot['balance']:.2f}", "day": "",
            "target": f"{pot['target']:.2f}" if pot.get("target") is not None else "",
            "status": "",
        })
    return output.getvalue()


TEMPLATE_CSV = "type,bucket,name,amount,day,target,status\n"

EXAMPLE_CSV = (
    "type,bucket,name,amount,day,target,status\n"
    "income,,Salary,2500.00,3,,\n"
    "income,,Bonus,800.00,15,,\n"
    "line_item,needs,Rent,900.00,,,normal\n"
    "line_item,needs,Prescription,12.00,,,urgent\n"
    "line_item,needs,Home Insurance,18.50,,,warning\n"
    "line_item,wants,Monthly Food,400.00,,,normal\n"
    "line_item,savings,Rainy Day Fund,300.00,,,normal\n"
    "pot,,Rainy Day,1500.00,,2000,\n"
    "pot,,Car,-150.00,,2000,\n"
    "pot,,Christmas,0,,1500,\n"
)
