"""Bank statement files (CSV and OFX/QFX) into transactions.

Every bank lays out its CSV differently, so a CSV is read through a mapping
(which column is the date, the amount, the description...). The mapping is
guessed from the header row and remembered against that header, so a bank's
export only needs setting up once.
"""

import csv
import hashlib
import io
import re
from datetime import date, datetime

# --- shared helpers -------------------------------------------------------

_CURRENCY = re.compile(r"[£$€\s,]")


def parse_amount(raw):
    """'£1,234.50' -> 1234.5, '(12.00)' -> -12.0, '12.00 DR' -> -12.0, '' -> None."""
    if raw is None:
        return None
    s = str(raw).strip()
    if s in ("", "-", "--"):
        return None
    negative = False
    upper = s.upper()
    if upper.endswith("DR"):
        negative, s = True, s[:-2]
    elif upper.endswith("CR"):
        s = s[:-2]
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1]
    s = _CURRENCY.sub("", s).replace("−", "-")
    if s.startswith("+"):
        s = s[1:]
    try:
        value = float(s)
    except ValueError:
        return None
    return round(-value if negative else value, 2)


_FORMATS = {
    "dmy": ("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d-%m-%y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d %b %y"),
    "mdy": ("%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%b %d %Y", "%b %d, %Y"),
    "ymd": ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"),
}


def parse_date(raw, order="dmy"):
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    # ISO timestamps like 2026-11-30T09:14:00Z or "2026-11-30 09:14:00"
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[T ]", s)
    if m:
        s = m.group(1)
    else:
        s = re.sub(r"\s+\d{1,2}:\d{2}(:\d{2})?$", "", s)
    for fmt in _FORMATS.get(order, ()) + _FORMATS["ymd"]:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _external_ids(rows):
    """Stable ids for rows that carry none: identical rows in one file get a counter."""
    seen = {}
    for r in rows:
        key = f"{r['date']}|{r['amount']:.2f}|{r['description']}"
        n = seen.get(key, 0)
        seen[key] = n + 1
        r.setdefault("external_id", "h:" + hashlib.sha1(f"{key}|{n}".encode()).hexdigest()[:20])
    return rows


# --- OFX / QFX ------------------------------------------------------------

def looks_like_ofx(text):
    head = text[:2000].upper()
    return "<OFX>" in head or "OFXHEADER" in head


def _tag(block, name):
    m = re.search(rf"<{name}>\s*([^<\r\n]+)", block, re.IGNORECASE)
    return m.group(1).strip() if m else None


def _ofx_date(raw):
    if not raw or len(raw) < 8:
        return None
    try:
        return date(int(raw[0:4]), int(raw[4:6]), int(raw[6:8]))
    except ValueError:
        return None


def parse_ofx(text):
    transactions, errors = [], []
    for i, block in enumerate(re.findall(r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>)", text, re.S | re.I)):
        d = _ofx_date(_tag(block, "DTPOSTED"))
        amount = parse_amount(_tag(block, "TRNAMT"))
        if d is None or amount is None:
            errors.append(f"Transaction {i + 1}: missing date or amount")
            continue
        name = _tag(block, "NAME") or ""
        memo = _tag(block, "MEMO") or ""
        description = name if not memo or memo == name else (f"{name} · {memo}" if name else memo)
        row = {"date": d, "amount": amount, "description": description}
        fitid = _tag(block, "FITID")
        if fitid:
            row["external_id"] = f"ofx:{fitid}"
        transactions.append(row)
    balance = None
    lb = re.search(r"<LEDGERBAL>(.*?)(?:</LEDGERBAL>|<AVAILBAL>|</STMTRS>)", text, re.S | re.I)
    if lb:
        amt = parse_amount(_tag(lb.group(1), "BALAMT"))
        when = _ofx_date(_tag(lb.group(1), "DTASOF"))
        if amt is not None:
            balance = {"amount": amt, "date": when}
    return {"transactions": _external_ids(transactions), "balance": balance, "errors": errors}


# --- CSV ------------------------------------------------------------------

def _read_rows(text):
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return [row for row in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in row)]


def _norm(h):
    return re.sub(r"\s+", " ", h.strip().lower())


def find_header(rows):
    """Index of the header row: the first that names a date column. Some banks
    put an account summary above the table."""
    for i, row in enumerate(rows[:20]):
        cells = [_norm(c) for c in row]
        if len([c for c in cells if c]) >= 2 and any("date" in c for c in cells):
            return i
    return 0


def signature(headers):
    return "|".join(_norm(h) for h in headers)


def _find(headers, *needles, exclude=()):
    for needle in needles:
        for i, h in enumerate(headers):
            n = _norm(h)
            if needle in n and not any(x in n for x in exclude):
                return i
    return None


def guess_mapping(headers):
    date_col = _find(headers, "transaction date", "posted", "completed date", "date")
    debit = _find(headers, "paid out", "money out", "debit", "withdrawal", "out", exclude=("balance",))
    credit = _find(headers, "paid in", "money in", "credit", "deposit", exclude=("balance", "card"))
    amount = _find(headers, "amount", "value", exclude=("balance", "local"))
    if debit is not None and credit is not None:
        amount = None
    else:
        debit = credit = None
    desc = [i for i in (
        _find(headers, "description", "details", "narrative", "transaction description"),
        _find(headers, "name", "merchant", "payee", "counter party", "counterparty"),
        _find(headers, "reference", "memo", "notes"),
    ) if i is not None]
    desc = list(dict.fromkeys(desc))
    return {
        "date": date_col, "amount": amount, "debit": debit, "credit": credit,
        "description": desc, "balance": _find(headers, "balance"),
        "date_order": "dmy", "invert": False,
    }


def guess_from_values(mapping, data_rows):
    """Fill in date/amount/description from what the cells look like, for
    headers that name nothing recognisable ("When", "Value"...)."""
    rows = data_rows[:20]
    if not rows:
        return mapping
    width = max(len(r) for r in rows)

    def share(test, i):
        cells = [r[i] for r in rows if i < len(r) and r[i].strip()]
        return sum(1 for c in cells if test(c)) / len(cells) if cells else 0

    m = dict(mapping)
    taken = {m.get(k) for k in ("date", "amount", "debit", "credit", "balance")}
    if m.get("date") is None:
        for i in range(width):
            if i not in taken and share(lambda c: parse_date(c) is not None, i) >= 0.8:
                m["date"] = i
                taken.add(i)
                break
    if m.get("amount") is None and m.get("debit") is None:
        for i in range(width):
            if i not in taken and share(lambda c: parse_amount(c) is not None and parse_date(c) is None, i) >= 0.8:
                m["amount"] = i
                taken.add(i)
                break
    if not m.get("description"):
        text_cols = [i for i in range(width) if i not in taken and share(lambda c: parse_amount(c) is None, i) >= 0.8]
        m["description"] = text_cols[:2]
    return m


def mapping_problems(mapping, headers):
    problems = []
    if mapping.get("date") is None:
        problems.append("Choose the date column.")
    if mapping.get("amount") is None and (mapping.get("debit") is None or mapping.get("credit") is None):
        problems.append("Choose an amount column, or both a money-out and a money-in column.")
    for key in ("date", "amount", "debit", "credit", "balance"):
        v = mapping.get(key)
        if v is not None and not (isinstance(v, int) and 0 <= v < len(headers)):
            problems.append(f"Column for {key} is out of range.")
    return problems


def apply_mapping(data_rows, mapping):
    out, errors = [], []
    for n, row in enumerate(data_rows, start=1):
        cell = lambda i: row[i] if i is not None and i < len(row) else ""
        d = parse_date(cell(mapping["date"]), mapping.get("date_order", "dmy"))
        if mapping.get("amount") is not None:
            amount = parse_amount(cell(mapping["amount"]))
        else:
            out_amt = parse_amount(cell(mapping["debit"])) or 0.0
            in_amt = parse_amount(cell(mapping["credit"])) or 0.0
            amount = round(in_amt - abs(out_amt), 2) if (out_amt or in_amt) else None
        if d is None or amount is None:
            errors.append(f"Row {n}: couldn't read the date or amount")
            continue
        if mapping.get("invert"):
            amount = -amount
        desc = " · ".join(cell(i).strip() for i in mapping.get("description", []) if cell(i).strip())
        r = {"date": d, "amount": amount, "description": desc}
        if mapping.get("balance") is not None:
            r["balance"] = parse_amount(cell(mapping["balance"]))
        out.append(r)
    return _external_ids(out), errors


def latest_balance(rows):
    """The running balance after the newest row, from a statement's balance column."""
    with_bal = [(i, r) for i, r in enumerate(rows) if r.get("balance") is not None]
    if not with_bal:
        return None
    newest = max(r["date"] for _, r in with_bal)
    candidates = [(i, r) for i, r in with_bal if r["date"] == newest]
    # Files run either oldest-first or newest-first; the last transaction of
    # the newest day is the bottom of an oldest-first file or the top of a
    # newest-first one.
    newest_first = rows[0]["date"] > rows[-1]["date"]
    i, r = candidates[0] if newest_first else candidates[-1]
    return {"amount": r["balance"], "date": newest}


def read_statement(text, saved_mappings=None, mapping=None):
    """Parse a statement file.

    Returns a dict: kind, headers, signature, mapping, transactions, balance,
    errors, needs_mapping.
    """
    text = text.lstrip("﻿")
    if looks_like_ofx(text):
        parsed = parse_ofx(text)
        return {"kind": "ofx", "headers": [], "signature": None, "mapping": None, "needs_mapping": False, **parsed}

    rows = _read_rows(text)
    if not rows:
        return {"kind": "csv", "headers": [], "signature": None, "mapping": None, "needs_mapping": True,
                "transactions": [], "balance": None, "errors": ["The file is empty."]}
    h = find_header(rows)
    headers, data_rows = rows[h], rows[h + 1:]
    sig = signature(headers)
    known = (saved_mappings or {}).get(sig)
    mapping = mapping or known or guess_from_values(guess_mapping(headers), data_rows)
    problems = mapping_problems(mapping, headers)
    if problems:
        return {"kind": "csv", "headers": headers, "signature": sig, "mapping": mapping, "needs_mapping": True,
                "transactions": [], "balance": None, "errors": problems, "known": bool(known),
                "sample": data_rows[:5]}
    transactions, errors = apply_mapping(data_rows, mapping)
    return {
        "kind": "csv", "headers": headers, "signature": sig, "mapping": mapping,
        "needs_mapping": not known and bool(errors) and not transactions,
        "transactions": transactions, "balance": latest_balance(transactions), "errors": errors,
        "known": bool(known), "sample": data_rows[:5],
    }
