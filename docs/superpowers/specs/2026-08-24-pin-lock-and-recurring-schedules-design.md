# PIN lock + recurring schedules

## Context

Two independent features requested together:

1. A 6-digit PIN lock per profile, settable when creating a profile or later in
   Settings.
2. Richer recurrence options for income payday and the budget reset cycle,
   beyond "day of month" — every-N-weeks-on-a-weekday, Nth weekday of month,
   last weekday of month — plus a "next date" shown at a glance on income
   entries and a dashboard notice board listing upcoming paydays.

The app has no auth of any kind today (profile picker is a plain list backed
by `localStorage`; API routes are open). This is a self-hosted, single-DB,
trusted-network app, so the PIN is a soft privacy screen, not real
authentication — it gates the UI, not the API.

## 1. Recurrence model

One schedule shape, reused by both `income_sources` and `settings`:

| column           | type    | meaning                                                              |
|------------------|---------|------------------------------------------------------------------------|
| `schedule_type`  | TEXT    | `monthday` \| `weekday_ordinal` \| `interval_weeks`                    |
| `schedule_day`   | INTEGER | monthday: day 1-31. This is the existing `pay_day`/`reset_day` column. |
| `weekday`        | INTEGER | 0=Mon..6=Sun. Used by `weekday_ordinal` and `interval_weeks`.          |
| `week_ordinal`   | INTEGER | 1-4 = 1st/2nd/3rd/4th; -1 = last. Used by `weekday_ordinal`.           |
| `interval_weeks` | INTEGER | e.g. 4. Used by `interval_weeks`.                                      |
| `anchor_date`    | TEXT    | ISO date, one known occurrence. Cadence is counted from here. Used by `interval_weeks`. |

`weekday_ordinal` covers both "Nth weekday of month" and "last weekday of
month" via the `-1` sentinel on `week_ordinal` — one code path instead of two.

Existing `pay_day` (income_sources) and `reset_day` (settings) columns are
renamed to `schedule_day` in a migration; all existing rows get
`schedule_type='monthday'` so current data keeps working unchanged.

`backend/schedule.py` (new) provides:

```python
def next_occurrence(schedule: dict, from_date: date) -> date
```

handling all three types. The existing `_clamped_date` logic in
`calculations.py` is reused for the `monthday` case; `days_remaining` and
`burn_rate` keep working against whatever `next_occurrence` returns for the
reset schedule.

## 2. PIN lock

`settings` table gains:

- `pin_hash TEXT NULL`
- `pin_enabled INTEGER NOT NULL DEFAULT 0`

New routes on `settings_bp`:

- `POST /api/profiles/<id>/pin` — body `{pin}`, sets/changes PIN (hashed with
  `werkzeug.security.generate_password_hash`), sets `pin_enabled=1`.
- `DELETE /api/profiles/<id>/pin` — clears `pin_hash`, sets `pin_enabled=0`.
- `POST /api/profiles/<id>/pin/verify` — body `{pin}` → `{ok: bool}`.
- `POST /api/profiles/<id>/pin/reset` — body `{reset_key}`, compared against
  the `PIN_RESET_KEY` environment variable. On match, clears the PIN
  (`pin_enabled=0`, `pin_hash=NULL`) with no new PIN required — the user can
  set a fresh one afterward from Settings.

Frontend:

- Profile picker (`dashboard.js` / `index.html`): profiles with
  `pin_enabled` show a lock glyph. Selecting one opens a 6-digit PIN entry
  modal (calls `/pin/verify`) before `startDashboard()` runs. Wrong PIN shows
  an inline error, no attempt limit. A "Forgot PIN?" link opens a second
  modal asking for the reset key (calls `/pin/reset`).
- Every profile entry re-prompts for the PIN, including reloads that restore
  a saved profile from `localStorage` — there is no "trusted session" grace
  period.
- Add-profile modal (`dashboard.js`): optional "Set a 6-digit PIN" checkbox
  reveals PIN + confirm fields; both must match and be exactly 6 digits
  before the profile is created (create profile, then call `POST /pin` if
  set).
- Settings screen (`settings.js`): new "PIN lock" section — toggle on/off, and
  when on, "change PIN" via two 6-digit fields (new + confirm). No re-entry
  of the current PIN is required to change it, since reaching Settings means
  the profile is already unlocked for this session.
- `PIN_RESET_KEY` documented in `docker-compose.override.yml.example` and
  README as a required env var for the PIN feature; if unset, the "Forgot
  PIN?" flow is disabled with a message saying so.

## 3. Recurring schedule UI/API

New shared frontend module `frontend/js/schedule.js`:

- `renderScheduleFields(container, existing)` — renders a schedule-type
  dropdown (Day of month / Every N weeks / Nth or last weekday of month) and
  the inputs relevant to whichever type is selected, swapping visible fields
  on change.
- `readScheduleFields(container)` → schedule object for the API.
- `describeSchedule(schedule)` → human-readable text, e.g. "Every Tuesday,
  every 4 weeks", "Last Sunday of every month", "3rd of every month".

`income.py` and `settings.py` routes accept/return the full schedule object
(replacing bare `pay_day` / `reset_day` in request and response bodies) and
include a computed `next_date` (ISO date string, from
`schedule.next_occurrence`) in every GET/POST/PUT response.

Frontend usage:

- `income.js`: each row uses `describeSchedule(...)` in place of the current
  `(3rd)` ordinal text, and shows `Next: Fri, 29 Aug` next to the amount. The
  add/edit modal uses the shared schedule picker.
- `settings.js`: the "Payday (day of month)" field is replaced by the shared
  schedule picker, with "Next reset: ..." shown underneath. This stays in
  Settings only — not surfaced on the dashboard.

Migration: `init_db()` gains a step that inspects
`PRAGMA table_info(income_sources)` / `PRAGMA table_info(settings)` and adds
any missing columns (`schedule_type`, `weekday`, `week_ordinal`,
`interval_weeks`, `anchor_date`, `pin_hash`, `pin_enabled`), and renames
`pay_day`/`reset_day` to `schedule_day` if the old column names are found —
so an existing `data/budget.db` upgrades in place without data loss.

## 4. Dashboard notice board

New card on the dashboard view, alongside `summary-strip` and
`burn-calc-card`: "Upcoming" — every income source's `next_date`, soonest
first (e.g. "Salary → Fri, 29 Aug"). No reset-cycle date (stays
settings-only) and no bill/pot warnings (out of scope).

New `frontend/js/notice-board.js`, wired into `refreshDashboard()` alongside
the existing income/buckets/pots renders. No new API endpoint — reuses the
income list response's `next_date` field.

## Out of scope

- Real backend-enforced auth (API stays open; PIN is UI-only).
- Email/SMTP-based PIN recovery.
- Bill/pot status warnings on the notice board.
- PIN attempt lockout/throttling.

## Testing

- `tests/test_calculations.py` gets cases for `schedule.next_occurrence`
  across all three schedule types (monthday including month-end clamping,
  weekday_ordinal including the `-1` last-weekday case, interval_weeks
  including an anchor date crossing a month boundary).
- `tests/test_routes_income.py` / `tests/test_routes_profiles_settings.py`
  get cases for the new schedule fields and `next_date` in responses.
- New `tests/test_routes_pin.py` covering set/verify/change/disable/reset PIN
  flows, including the wrong-PIN and wrong-reset-key error paths.
- Existing DB migration path gets a test that starts from an old-shape
  in-memory DB (`pay_day`/`reset_day`, no PIN columns) and asserts
  `init_db()` upgrades it without dropping existing rows.
