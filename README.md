# FiftyTwentyThirty

Self-hosted household accounts manager. One person (the household's "accountant") signs in and
looks after everyone's money: each person's bank accounts, income, bills, spending and savings,
plus a household record for joint accounts and joint bills. Every person keeps their own
budget cycle and 50/30/20-style split.

## Features

- **Overview** - a status card per person, an exceptions list (an account that will go below
  zero before its next top-up, balances that haven't been confirmed for a week, plans that
  exceed income, scheduled items with no account), a 14-day timeline, balances and the cycle
  budget for everyone at once.
- **Timeline** - one lane per person, one column per day. Every scheduled income and bill
  shows its amount and the account's running balance afterwards; anything that takes an
  account below zero is flagged. Click an item to edit it. The Schedule page shows 14, 31 or
  62 days plus the full list of scheduled items.
- **Transfers** - planned moves between any two accounts, repeating or one-off. They show on
  both lanes of the timeline and run through both balances. Regular moves to someone else's
  account count as money out for one person and in for the other; across the household they
  cancel out. A shortfall suggests an account that can spare the money all fortnight, and
  "Plan it" opens a one-off transfer already filled in.
- **Accounts** - each account belongs to a person or the household and has a role (income,
  bills, spending, savings, other). Balances are entered by hand for now.
- **Recurring schedules** - day of month, Nth or last weekday of month, or every N weeks from
  an anchor date. Savings items are allocations, so they never carry a date.
- **Configurable split and bucket names** per person, under Settings.
- **CSV import/export** per person, same format as v1.

## Running it

```bash
docker compose up -d
```

Open `http://localhost:5000`. On first run you'll be asked for the `SETUP_KEY` from
`docker-compose.yml` and a new password (10+ characters). After that it's a normal sign-in.
There's one login: whoever runs the household's accounts. The people whose money is managed
(and the household itself, for joint accounts and bills) are records, not users.

- `SETUP_KEY` sets the first password and resets a forgotten one from the sign-in screen.
  Leave it set to something long and private.
- `SECRET_KEY` (optional) signs the session cookie. If unset, one is generated and kept in
  `./data/secret_key`.
- `COOKIE_SECURE` defaults to `1`, so the session cookie only travels over https. Set it to
  `0` if you browse to the app over plain http on your LAN.

Five failed sign-ins lock the login for five minutes. Changing the password signs out every
other browser.

Data lives in `./data/budget.db` on the host, bind-mounted into the container. `docker compose
down` does not touch that directory; deleting `./data` would, if you ever want a clean slate.

## Bank data

Every account gets its balance (and, where possible, transactions) from one of four places.
Mix them freely: a bank that won't connect can still be imported from statements.

| Source | Set up | Renewal |
|---|---|---|
| Typed in | Nothing. Confirm balances on the Accounts page. | none |
| Statement import | Accounts > Import on any account. CSV, OFX or QFX. A CSV layout is set up once per bank and remembered. | none |
| Starling | Create a personal access token at developer.starlingbank.com (Personal Access, after linking the account with the QR code in the app). Paste it in Accounts > Connect a bank. Each Space (Bills Manager, spending, savings) can be linked as its own account, with its own balance and transactions. | none known |
| Monzo | Create a confidential client at developers.monzo.com with redirect URL `PUBLIC_URL/api/connect/callback`; set `MONZO_CLIENT_ID` and `MONZO_CLIENT_SECRET`. After logging in, approve access in the Monzo app and press Check access. | every 90 days |
| Enable Banking | Sign up at enablebanking.com, create an application, put its private key in `./data/enablebanking.pem`, set `ENABLE_BANKING_APP_ID`, and add `PUBLIC_URL/api/connect/callback` as a redirect URL. Activate it in restricted mode by linking your own accounts. | up to 90 days |

Each connection is one login at one bank, so Jake's Barclays and Lisa's Barclays are two
connections. After connecting, link each account the bank shares to an account here (or create a
new one). Tokens are stored encrypted (`TOKEN_KEY`, or derived from the secret key).

The `bank-sync` service syncs every six hours (`SYNC_INTERVAL_HOURS`); Open Banking banks only
allow a few unattended refreshes a day, so don't go much lower. Sync now is on the Accounts page.

With transactions coming in, the overview also checks each planned bill, income and transfer
from the last 10 days against what actually happened, allowing three days and 15% either way.
Anything that didn't show up once the account's data reaches two days past the due date is
flagged as missed; dismiss it if it was handled another way. The Schedule page lists the
last 10 days as planned against actual. Connections due to expire within 14 days are flagged
for renewal.

## Seeding data for a profile

New profiles start empty except for a built-in "General" savings pot. To populate one:

1. Pick a profile, go to **Settings & import**.
2. Click **Download example CSV** to see the expected format, or **Download template CSV**
   for a blank starting point.
3. Edit the CSV with your own income sources, bills, wants, savings line items, and pots.
4. Upload it, choose **Replace** (wipes that profile's data first) or **Append**, click
   **Preview** to check for row errors, then **Import these rows**.
5. Repeat for any other profiles, each profile's data is fully independent.

The CSV format uses one `type` column to cover income, line items, and pots in a single file:

```
type,bucket,name,amount,day,target,status
income,,Salary,2500.00,3,,
income,,Bonus,800.00,15,,
line_item,needs,Rent,900.00,,,normal
line_item,needs,Prescription,12.00,,,urgent
line_item,wants,Monthly Food,400.00,,,normal
line_item,savings,Rainy Day Fund,300.00,,,normal
pot,,Rainy Day,1500.00,,1000,
pot,,Car,-150.00,,2000,
```

Amounts accept a `£` prefix and thousands commas (`£2,500.00`). `bucket` must be `needs`,
`wants`, or `savings` (case-insensitive). `status` is `normal`, `warning`, or `urgent`, and
defaults to `normal` if left blank. `target` on pots is optional.

The same screen exports your current data back to this format at any time, as a backup or to
move to another install.

## Local development

Backend:

```bash
pip install -r requirements.txt
DB_PATH=./data/dev.db PYTHONPATH=. python backend/app.py
```

Run from the repo root, not from inside `backend/`: `app.py` imports itself as `backend.app`,
so the repo root needs to be on `PYTHONPATH`. Serves on `http://localhost:5000` with Flask's
dev server and auto-reload. The frontend is static files served by Flask directly, no build
step, edit `frontend/` and reload the page.

Tests:

```bash
pytest
```

Building the Docker image from source instead of pulling it:

```bash
cp docker-compose.override.yml.example docker-compose.override.yml
docker compose up -d --build
```

`docker-compose.override.yml` is gitignored and auto-merges into `docker-compose.yml`, adding
`build: .` so `up` builds from your working tree instead of pulling the published image.

## Layout

```
backend/     Flask app, routes, calculations, CSV handling (all data logic)
frontend/    HTML/CSS/vanilla JS, talks to the backend only through js/api.js
tests/       pytest suite for calculations.py and csv_format.py, plus route tests
```

Backend and frontend are separated so UI changes never require touching Python, and API
changes only ever require updating `frontend/js/api.js`.

## License

Copyright (C) 2026 Jake Flanagan

Licensed under the GNU Affero General Public License v3.0 (AGPLv3). See
[`LICENSE`](LICENSE) for the full text. Anyone running a modified version of this planner as
a network service must make their modified source available to users of that service.
