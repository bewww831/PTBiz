# PTBiz full demo dataset — Phase 10.1 compatible

**This package deliberately deletes existing business data, including the
commission ledger, when applied. Only use it on an expendable local DEMO
database. Never run it against actual company accounts.** No operation has
been executed on your database. The default command is read-only. The
destructive command requires a typed confirmation and validated backup.

The seed creates records for the current and preceding Bangkok calendar months
(November and December 2026 if run on 24 December 2026). No invoice, return,
payment or billing date is in the future. Every seeded invoice and order is
due on the last day of its document month, including February leap years.
Credit days are the actual number of days until that month-end, not a fixed
30-day invoice term. Existing customer master credit_days remains a 30-day
legacy default; the seed explicitly overrides it on each order/invoice. This
package does **not** yet change the production order-entry default.

| Item | Count |
|---|---:|
| Fictional customers | 12 |
| Regional salesmen | 4 |
| Products | 10 |
| Services | 3 |
| Sales orders | 30 (8 direct company) |
| Issued invoices | 26 |
| Remaining drafts | 4 |
| Approved returns | 4 |
| Recorded payments | 9 (4 full, 5 partial) |
| Confirmed bulk billing runs | 2 |
| Individual billing statements/batches | Created by current services |
| Commission entries | Created automatically by Phase 9.12 triggers |
| Pending legacy commissions | 0 |

Each month includes all regional salesmen and direct company sales. The prior
month contains unpaid invoices due at its month-end; the current month includes
both newly billed and unbilled invoices and prior statements carried forward.
The second run is dated today, with a month-end due date for new statements;
the previous run uses the prior month-end. Prior statements retain their
original due dates. Returns, payments and commissions are genuine records
created through the business services, not fake dashboard totals. Commission
uses original invoice rates (varied sample rates 2.5–3.5%) and excludes VAT.
All customer/product names are marked as test data.

## 1. Make sure the dashboard API actually works

Before resetting anything, start the existing backend (one terminal).
In another terminal test the new Phase 10.1 endpoint:

```powershell
$today = Get-Date
$from = $today.ToString("yyyy-MM-01")
$to = $today.ToString("yyyy-MM-dd")
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/dashboard/summary?date_from=$from&date_to=$to" | ConvertTo-Json -Depth 6
```

A 404 indicates the Phase 10.1 dashboard router needs registration. A 500
requires inspecting the backend traceback. If the original dashboard still
shows dashes instead of numeric values, ensure the new DashboardPage.tsx
was copied and the frontend was restarted. This seed does not replace frontend
files. A working endpoint returns numeric values as Decimal strings even for
an empty month.

## 2. Install

Stop backend and frontend servers using Ctrl+C, disconnect DBeaver and keep
Docker Desktop running. Check that all existing data is expendable DEMO data.
Use PowerShell:

```powershell
$repo = "C:\Users\kjira\Projects\PTBiz"
$zip = Join-Path $HOME "Downloads\PTBiz_full_demo_seed.zip"
$stage = Join-Path $env:TEMP ("PTBiz_full_demo_" + [guid]::NewGuid().ToString("N"))
Set-Location $repo
if (!(Test-Path $zip)) { throw "Download the ZIP first." }
if (!(Test-Path "$repo\backend\app\services\dashboard_service.py")) { throw "Install Phase 10.1 first." }
if (!(Test-Path "$repo\backend\tests\test_phase913_postgres_workflow.py")) { throw "Install Phase 9.13 first." }
Expand-Archive -LiteralPath $zip -DestinationPath $stage
New-Item -ItemType Directory -Force "$repo\backend\scripts" | Out-Null
Copy-Item "$stage\backend\scripts\demo_full*.py" "$repo\backend\scripts\"
Copy-Item "$stage\backend\tests\test_demo_full*.py" "$repo\backend\tests\"
docker compose up -d
docker compose ps
Set-Location "$repo\backend"
uv run alembic current
uv run alembic heads
uv run ruff check scripts/demo_full_data.py scripts/demo_full_seed.py tests/test_demo_full_seed.py tests/test_demo_full_seed_postgres.py
uv run python -m pytest -v tests/test_demo_full_seed.py
```

Expected 15 standalone tests passed. The current migration and head must both
be d912c0a55101. No new migration, dependencies, production code replacements,
company configuration or schema changes are required.

## 3. Run the disposable PostgreSQL acceptance test first

This creates a new empty test database, then Phase 9.13's fixture creates an
isolated schema and tears it down. It does not use the normal PTBiz database.
Keep the local Docker container running.

```powershell
Set-Location $repo
$qaDb = "ptbiz_qa_" + [guid]::NewGuid().ToString("N")
docker compose exec -T postgres sh -c 'createdb -U "$POSTGRES_USER" "$1"' sh $qaDb
if ($LASTEXITCODE -ne 0) { throw "Could not create disposable QA database." }
$dbUser = (docker compose exec -T postgres sh -c 'printf "%s" "$POSTGRES_USER"')
$dbPass = (docker compose exec -T postgres sh -c 'printf "%s" "$POSTGRES_PASSWORD"')
$env:PTBIZ_QA_DATABASE_URL = "postgresql+psycopg://$([uri]::EscapeDataString($dbUser)):$([uri]::EscapeDataString($dbPass))@127.0.0.1:5432/$qaDb"
Set-Location "$repo\backend"
uv run python -m pytest -v tests/test_demo_full_seed_postgres.py
$qaExit = $LASTEXITCODE
Remove-Item Env:PTBIZ_QA_DATABASE_URL
Remove-Variable dbPass
if ($qaExit -ne 0) { throw "QA seed failed. Do not reset. Share the traceback." }
```

Expected one passed, not skipped. The test exercises actual installed models
and services, real commission triggers and the dashboard query. The empty
QA database can remain. The 15 standalone tests and Ruff passed in the
authoring workspace, but the complete repo and PostgreSQL were unavailable
there, so the real acceptance test must pass on your PC.

## 4. Read-only preview

```powershell
Set-Location "$repo\backend"
uv run python -m scripts.demo_full_seed
```

Read all table counts and verify the target is the local development database.
The script refuses unknown schema tables, non-loopback hosts, different
ports/databases, nondevelopment environment flags, unexpected Alembic
revision, and active competing clients. It allows only ptbiz or ptbiz_demo
on port 5432. No destructive command has run yet.

## 5. Reset ONLY confirmed disposable demo data

```powershell
uv run python -m scripts.demo_full_seed --apply
```

The prompt asks for `RESET LOCAL ptbiz` (or `RESET LOCAL ptbiz_demo`).
Only type it if you are sure every existing business record is expendable.
The script checks the company configuration and confirms that the connected
Postgres cluster matches the Docker container, creates a custom-format
pg_dump backup and verifies its archive listing. Backup is printed and stored
outside the repo under ~/PTBiz-demo-backups. If anything fails, stop; do not
bypass guards. All deletes and seed writes are contained in one PostgreSQL
transaction (service commits use savepoints). Validation includes the expected
document counts, month-end terms, commission entries and nonzero dashboard
metrics. Failure before commit rolls back the reset.

This intentionally resets customers, products, orders, invoices, returns,
payments, billing history, document number sequences AND commission history.
Units, categories, Alembic schema, company logo and configuration are retained.
No CASCADE and no migration downgrade are used.

## 6. Restart and inspect

Terminal 1:

```powershell
cd C:\Users\kjira\Projects\PTBiz\backend
uv run uvicorn app.main:app --reload
```

Terminal 2:

```powershell
cd C:\Users\kjira\Projects\PTBiz\frontend
npm.cmd run dev
```

Open http://localhost:5173 and use Dashboard > This Month > Refresh. Check
Commissions > This Month > All salesmen > Refresh. Billing Centre lists two
runs with their individual collection packages. Receivables should show
fully unpaid/partially paid balances and overdue prior-month debts. Go to
Sales Orders to try issuing one of the four remaining drafts.

If dashes remain, revisit step 1 and provide the API response or backend
traceback. Seeding does not fix a broken frontend deployment.

## Backup recovery

Keep the generated backup private, not in Git. The archive was validated for
readability; a recovery rehearsal is still recommended. Restore it into a new
database, never over your active database without a separate recovery plan:

```powershell
$dump = "C:\Users\kjira\PTBiz-demo-backups\REPLACE-WITH-EXACT-FILENAME.dump"
$dbUser = (docker exec ptbiz-postgres printenv POSTGRES_USER).Trim()
if (-not (Test-Path -LiteralPath $dump)) { throw "Backup missing" }
docker cp "$dump" ptbiz-postgres:/tmp/ptbiz-demo-recovery.dump
if ($LASTEXITCODE -ne 0) { throw "Copy failed" }
docker exec ptbiz-postgres createdb -w -U $dbUser ptbiz_restore_check
if ($LASTEXITCODE -ne 0) { throw "Could not create a new recovery database" }
docker exec ptbiz-postgres pg_restore -w --exit-on-error --single-transaction --no-owner --no-privileges -U $dbUser -d ptbiz_restore_check /tmp/ptbiz-demo-recovery.dump
if ($LASTEXITCODE -ne 0) { throw "Recovery restore failed" }
docker exec ptbiz-postgres rm /tmp/ptbiz-demo-recovery.dump
```

Never run docker compose down -v to do this reset.
