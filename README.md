# BMG Controltech — Frappe v15 custom app

**CLOUD APP NOT DEPLOYED. Windows task schedules remain unchanged.** This repository is an installable
application, not proof of an installed or running Frappe Cloud integration.
No production reads/writes, cutover, scheduler changes or credential migration are
performed by the local test suite. GitHub Actions only tests/builds packages.

## What runs on the server

- Frappe scheduler enqueues locations every five minutes, on the long worker.
- Hourly activity readiness checks release the previous completed day at **06:00
  Africa/Dar_es_Salaam (EAT)**, never the current day. Scheduler/queue latency can
  delay execution. Before 06:00, older eligible missing days may still be retried.
- One missing day per hourly execution, oldest first in a configurable 1–31-day
  rolling window (default 7), no earlier than Start Date. Completion records, not
  a high-water mark, identify holes. Failed days retry next hourly run. Missing
  days older than the window require an explicitly reviewed window/start change.
- Both workers share a site-namespaced Redis lock. Jobs time out at 30 minutes;
  locks expire after 35 minutes if the process dies. Queue IDs deduplicate jobs.
- All units accessible to the selected token are paginated. A group identifier
  supplies report context, **not** the inventory limit. Templates 8 and 3 each receive the
  explicit complete unit ID list. Membership changes/duplicates abort extraction.
- Writes use stable external keys and compare every intended value after reading
  the document back. Source activity, interval rows, draft projection and completion
  marker commit together; failure rolls back the whole transaction.

## Data semantics and compatibility

The source is template 8 `unit_group_digital_sensors`, Working digital-sensor
activation, **not ignition, billable or independently measured physical hours**.
Durations retain seconds and fractional hours. String and dictionary report cells
are supported. Child counts, unit identity, day bounds and raw grand totals are
checked. Absent rows abort the day's completion; no activation is not invented
zero. Availability flags distinguish missing numeric values from database zero.
A missing GPS fix retains the previous device timestamp and last-known position.

Engine hours are fetched separately from existing template 3's
`unit_group_engine_hours` duration column, never by modifying vendor templates.
`engine_seconds` retains the reported duration sum; `engine_hours` is a read-only
Float with precision 6. `engine_hours_known` is false for zero-duration placeholder
rows without real timestamps. Valid timestamped zero is a known zero. Engine
hours never replace Working-sensor, physical or variance hours. `engine_source`
and source-only `engine_source_rows` retain provenance. Missing engine unit rows,
changed column layout, invalid durations or out-of-day timestamps abort the pull.

`controltech_type` (Type Indicated in Controltech) is derived conservatively from
the original unit name: explicit Flatbed/Lowbed/Tipper or machine labels win;
HOWO, SHACMAN or FAW alone mean Truck, not an invented body type. Names without
an explicit supported type remain Unknown/Needs review. Original names and
equipment registration mapping are preserved. The fields are added to both
Controltech Daily Activity and Automatic Fleet Tracker. Existing sites must add
the new fields before enabling this version; validation fails closed otherwise.

### Physical hours reconciliation

Physical Hours is manually entered on Automatic Fleet Tracker and remains editable
(`physical_hours`, `physical_hours_known` labelled **Physical Hours Confirmed**).
Variance is calculated only when the required source measurement and confirmed
physical hours are both known: **Trucks use Controltech Engine Hours; heavy
machines use Working Hours**. Unknown equipment types stay `Needs classification`
and never receive a guessed basis. A positive Physical Hours entry auto-confirms;
a genuine zero requires ticking Physical Hours Confirmed, so a missing figure is
never treated as confirmed zero. `variance_basis`, `variance_basis_hours` (Float,
precision 6), `variance_hours` (precision 6) and `variance_direction`
(`Tracker Greater` / `Physical Greater` / `No Variance`) are server-maintained
read-only fields. Negative physical hours are refused.

The app registers one Frappe `doc_events` validate hook on Automatic Fleet Tracker
(`bmg_controltech.reconciliation.validate_document`) to apply this logic to manual
and legacy-writer saves. Existing legacy Server Scripts remain unchanged; their
duplicate validation is idempotent. The cloud activity job persists records
directly and bypasses document validate, so it preserves the existing manual
physical fields and recomputes reconciliation itself after each source refresh
(including when a unit's type or hours basis changes). `domain.project` no longer
writes a stale data-quality sentence, so reconciliation owns the clear explanation.
Manual operational status, reason, company, billing, standard Fleet Tracker and
business operation hours are never updated by this app.

### Daily Fleet Reconciliation Report

The standard Script Report fixture `Daily Fleet Reconciliation Report` is shipped
for Automatic Fleet Tracker in module `BMG Controltech` (JSON, Python and JS under
`bmg_controltech/bmg_controltech/report/daily_fleet_reconciliation_report/`).
It mirrors the live read-only query and filters: date range, Fleet Owner, Asset
Group, Type Indicated in Controltech, Equipment Machine, Variance Direction,
Exceptions Only and Missing Reason Only. Columns include Working Hours, Engine
Hours, Physical Hours, Variance Basis, Basis Hours, Variance Hours, Variance
Direction and Reason Required. Missing hours stay blank, never zero. Report roles
are System Manager and Stock User. The packaging manifest includes the report
Python, JSON and JavaScript assets.

Uses the existing Machine Location, Controltech Daily Activity, Controltech
Activity Interval and Automatic Fleet Tracker field names. Registration matching
normalizes case/spacing only; collisions remain Ambiguous with no equipment link.
Equipment Machine is an external dependency: install the site's owning app before
enabling activity. No fake Equipment Machine master is created. On a new site the
compatibility schemas use Data equipment references so installation can remain
disabled until that dependency is available; existing Link fields are preserved.

Install/migrate creates **only missing** compatibility DocTypes from a curated
schema and validates existing field types/naming without overwriting them. It does
not replace the standard Fleet Tracker, operation logs, settings, permissions or
Server Scripts. Incompatible schemas fail explicitly for operator review.
Fresh compatibility records are System Manager-readable only; grant any additional
read roles after an access review. Existing audience permissions are untouched.

The app deliberately has only the one Automatic Fleet Tracker `validate` document
hook described above; there are no source-document hooks on Controltech Daily
Activity. Integration writes directly persist only these integration-owned
records, bypassing existing source Server Script hooks to avoid a second
projector. The app performs its own verified projection and reconciliation in the
same transaction. Existing scripts remain active for other writers and existing
live behavior is unchanged until cutover. Review this direct persistence policy
on staging: it also bypasses other custom document validations.
Submitted/cancelled targets are never rewritten; a differing submitted projection
blocks day completion and needs human review. No automation submits documents.
Manual physical hours are preserved and reconciled by the job; operational status,
reason, company, billing, standard Fleet Tracker and business operation hours are
never updated by this app.

## Frappe Cloud deployment and cutover

1. Review source and deploy to a **staging site first**. Use a Frappe Cloud bench
   capable of custom apps, with Frappe/ERPNext v15 and a running long worker/Redis.
   Add this Git repository as a custom app, build the bench and install
   `bmg_controltech` on the chosen site through Cloud's supported app workflow.
   The repository itself and CI do not install the app on a tenant.
2. Migrate. For a self-managed staging Bench the equivalents are:
   ```sh
   bench get-app <reviewed-repository-url>
   bench --site <staging-site> install-app bmg_controltech
   bench --site <staging-site> migrate
   ```
   No Frappe/ERPNext framework is vendored or pip-installed by this application.
3. Confirm site timezone is `Africa/Dar_es_Salaam`. Install the external Equipment
   Machine app/schema and review registration mappings. Inspect compatibility
   schema checks; never resolve failures by overwriting live DocTypes blindly.
4. Open **Controltech Integration Settings** as System Manager. Enabled defaults
   **off**. Enter Location Token and Report Token separately in Password fields,
   plus the authorized report resource and group IDs, Start Date and Catchup Days.
   IDs/tokens have no production defaults. Report token needs inventory, sensor and
   template execution rights over the complete intended fleet. Tokens are read
   server-side with `get_password`; retain the site's encryption key securely.
5. On staging only, enable, run the scheduler/worker and inspect **Controltech
   Integration Run**. Confirm a Completed location batch and activity day, counts,
   every source/interval/projection readback, unknown flags and a repeat run without
   duplicates. Check submitted target behavior, insufficient rights, partial vendor
   data, stopped worker, recovery, timezone boundary and existing-script coexistence.
6. Production cutover is a **separate authorized maintenance action**: take a
   backup, deploy/migrate with Enabled off, pause the old Windows jobs and wait for
   any in-flight run, then enter credentials and enable the server app. Do not run
   both writers concurrently: the Redis lock cannot lock an external Windows job.
   Verify actual scheduled execution and readbacks before declaring PC independence.
7. Rollback: disable this app first and wait for running workers, then explicitly
   re-enable the previous Windows jobs if required. Do not delete telemetry, logs,
   or source schemas to roll back. Disabling does not cancel an already running job.

**Nothing here disables or changes the existing Windows jobs.** A working cloud
scheduler must be demonstrated before those jobs are retired.

## Security and operations

Fixed HTTPS Wialon host; redirects refused; bounded request/overall extraction
timeouts; sessions logged out in `finally`. No public RPC for sync or secrets.
Password settings are System Manager-only. Run logs contain fixed status vocabulary,
date, counts and finish time, never raw exceptions or source bodies. Source rows
belong only in restricted telemetry records, not logs. Treat site backups as
sensitive. Failed logs intentionally omit raw error detail; diagnose using reviewed
configuration/schema and a controlled staging reproduction, not by logging tokens.

## Local verification

```sh
python -m pip install . build
python -m unittest discover -s tests -v
python -m compileall -q bmg_controltech
python -m build
python tests/check_artifacts.py
```

Tests use anonymous synthetic fixtures and injected storage/transport/framework
adapters; they do not authenticate against a vendor or tenant. Package checks
verify both sdist and wheel include hooks, schemas, controllers and the report
Python/JSON/JavaScript fixture. A passing local
suite **does not prove** Bench install/migrate, MariaDB child persistence, Redis
locks, Cloud worker execution, production permissions or live template scope.
Those are explicit staging acceptance gates above. This app is v15-only.
