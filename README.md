# FiftyTwentyThirty

Self-hosted 50/30/20 monthly allocation planner, one profile per person. Each profile lists
bills, wants, and savings as line items under three buckets and tracks savings pot balances
separately. This is a planner, not a transaction ledger: no history, no receipts,
current-month plan only.

<p>
  <img src="docs/budget.png" width="49%" alt="Budget page">
  <img src="docs/board.png" width="49%" alt="Notice board">
</p>

This is finished and no longer maintained. It works as it is.

## Features

- **Recurring schedules** - income sources and needs/wants line items can repeat on a day of
  month, an Nth or last weekday of month, every N weeks from an anchor date, or carry no due
  date at all. Each shows its next occurrence at a glance. Savings items are assignments, not
  bills, so they never carry a schedule.
- **Notice board** - the first tab. Pins every income payday plus any needs/wants item due
  before the next reset date, soonest first. Items with no due date can still show up permanently
  via a "Show on Notice Board" checkbox.
- **Configurable budget split** - the needs/wants/savings percentages default to 50/30/20 but
  are adjustable per profile under Settings, and the three bucket names can be renamed too
  (e.g. "Bills" and "Spending" instead of "Needs" and "Wants").
- **Burn rate calculator** - the calculator icon in the header, usable from any screen.
- **PIN lock** - optional 6-digit PIN per profile, set at creation or later under Settings (see
  below).

## Running it

```bash
docker compose up -d
```

Open `http://localhost:5000`. Pick a profile on the profile picker screen, or add one with the
**+** button if none exist yet; the choice is remembered in your browser. Each profile can
optionally require a 6-digit PIN (set it when creating the profile, or later under Settings) -
this is a privacy screen for the UI, not real authentication, so only run this on a trusted LAN.
If a PIN is forgotten, the "Forgot PIN?" link on the lock screen accepts the `PIN_RESET_KEY`
set below to clear it. Each profile has its own **Delete this profile** button under Settings
if you want to remove one later.

Set `PIN_RESET_KEY` in `docker-compose.yml` to your own secret before exposing this beyond your
own machine; without it, the "Forgot PIN?" flow is disabled and a forgotten PIN can only be
cleared by editing `./data/budget.db` directly.

Data lives in `./data/budget.db` on the host, bind-mounted into the container. `docker compose
down` does not touch that directory; deleting `./data` would, if you ever want a clean slate.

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
