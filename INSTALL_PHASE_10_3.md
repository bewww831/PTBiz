# PTBiz Phase 10.3 — Business Reports

Incremental patch on Phase 10.1. Phase 10.2 was intentionally skipped:
no changes to credit terms, existing invoices, orders, payments or database
schema. All report operations are read-only. Requires Phase 9.12 ledger,
Phase 10.1 dashboard, and existing Thai PDF fonts/Chromium for PDF export.

## What is included

- Sales by invoice/return document date, customer, salesman (including direct
  company), or catalog product. All sales/returns/net values exclude VAT and
  include applicable discounts. Product grouping excludes manual lines and
  services; other groups include them. Returns can produce a negative net
  amount when the invoice was issued in an earlier period.
- Receivables ageing: current unpaid balances, including applicable VAT, for
  all invoice dates. Due today is not overdue. Buckets are not overdue,
  1–30, 31–60, 61–90, and 91+ days past due. This does not reconstruct
  a historical balance as of an arbitrary date.
- Payments: receipt-date report, one row per issued receipt, including VAT
  if relevant. No duplicate amounts from payment allocations.
- Returns: one row per issued return item, retaining original selling-unit
  quantity, VAT-exclusive value, VAT, and total credit. Quantities across
  incompatible packaging units are not summed.
- Search matches the text columns of the displayed report, including
  grouped sales labels. This is not a cross-dimensional sales filter.
- Excel and PDF contain all matching rows, not merely the UI's current
  page. Export is a fresh read-only snapshot: it may differ from a preview
  if company records changed in the meantime. Maximum period 366 days;
  5,000 matching output rows; PDF maximum 500 rows. Narrow large reports
  using dates or search. Excel stores ordinary monetary amounts as numeric
  cells, but oversized numbers beyond Excel's precision are preserved as
  exact text. Exports are internal management reports, not tax documents.

## 1. Install files

Stop the backend and frontend development servers with Ctrl+C.
Keep Docker running. From PowerShell:

```powershell
$repo = "C:\Users\kjira\Projects\PTBiz"
$zip = Join-Path $HOME "Downloads\PTBiz_phase_10_3.zip"
$stage = Join-Path $env:TEMP ("PTBiz_103_" + [guid]::NewGuid().ToString("N"))
Set-Location $repo
git status
if (!(Test-Path $zip)) { throw "Download the ZIP first." }
if (!(Test-Path "$repo\backend\app\services\dashboard_service.py")) { throw "Install Phase 10.1 first." }
Expand-Archive -LiteralPath $zip -DestinationPath $stage
Copy-Item "$stage\backend\app\schemas\business_report.py" "$repo\backend\app\schemas\"
Copy-Item "$stage\backend\app\services\business_report*.py" "$repo\backend\app\services\"
Copy-Item "$stage\backend\app\api\v1\endpoints\business_reports.py" "$repo\backend\app\api\v1\endpoints\"
Copy-Item "$stage\backend\tests\test_business_report*.py" "$repo\backend\tests\"
New-Item -ItemType Directory -Force "$repo\frontend\src\features\reports" | Out-Null
Copy-Item "$stage\frontend\src\features\reports\ReportsPage.tsx" "$repo\frontend\src\features\reports\ReportsPage.tsx"
Set-Location "$repo\backend"
uv add openpyxl
```

Openpyxl is the only new package. This also updates pyproject.toml and uv.lock.
No Alembic migration is necessary.

## 2. Register the backend endpoint

Open backend/app/api/v1/router.py. Add an import beside the existing endpoint
imports, without deleting any of them:

```python
from app.api.v1.endpoints import business_reports
```

Below the existing include_router calls, add exactly once:

```python
api_router.include_router(business_reports.router)
```

## 3. Register the actual frontend page

Open frontend/src/App.tsx and add:

```tsx
import ReportsPage from "@/features/reports/ReportsPage";
```

Inside the existing implementedRoutes Set, add:

```tsx
"/reports",
```

Inside the AppLayout route (beside invoices, payments, etc.), add:

```tsx
<Route path="reports" element={<ReportsPage />} />
```

This prevents the existing Reports navigation entry from being mapped to the
placeholder. Keep the existing navigation and every other page unchanged.
If your current App.tsx uses a different placeholder filtering mechanism,
exclude /reports there instead. Do not add a second Reports route.

## 4. Check backend and frontend

```powershell
Set-Location "$repo\backend"
uv run ruff check app/api/v1/router.py --fix
uv run ruff format app/api/v1/router.py
uv run ruff check app/schemas/business_report.py app/services/business_report_calculation.py app/services/business_report_service.py app/services/business_report_export.py app/api/v1/endpoints/business_reports.py tests/test_business_report.py tests/test_business_report_postgres.py
uv run python -m pytest -v tests/test_business_report.py
uv run alembic current
uv run alembic heads
Set-Location "$repo\frontend"
npm.cmd run build
npm.cmd run lint
```

Expected four pure tests passed; no new migration.

## 5. Recommended full database reconciliation test

Requires installed Phase 9.13 test fixture and the full demo seed scripts.
Do not run any reset on your existing database. This creates a separate
disposable QA database, whose randomly named schema is torn down by the
existing guarded fixture.

```powershell
Set-Location $repo
docker compose up -d
$qaDb = "ptbiz_qa_" + [guid]::NewGuid().ToString("N")
docker compose exec -T postgres sh -c 'createdb -U "$POSTGRES_USER" "$1"' sh $qaDb
if ($LASTEXITCODE -ne 0) { throw "Could not create disposable QA database." }
$dbUser = (docker compose exec -T postgres sh -c 'printf "%s" "$POSTGRES_USER"')
$dbPass = (docker compose exec -T postgres sh -c 'printf "%s" "$POSTGRES_PASSWORD"')
$env:PTBIZ_QA_DATABASE_URL = "postgresql+psycopg://$([uri]::EscapeDataString($dbUser)):$([uri]::EscapeDataString($dbPass))@127.0.0.1:5432/$qaDb"
Set-Location "$repo\backend"
uv run python -m pytest -v tests/test_business_report_postgres.py
$qaExit = $LASTEXITCODE
Remove-Item Env:PTBIZ_QA_DATABASE_URL
Remove-Variable dbPass
if ($qaExit -ne 0) { throw "QA report failed. Save the traceback." }
```

Expected one test passed, not skipped. It uses the actual demo services and
compares sales by date, customer, salesman, payments, returns and ageing to
the dashboard. No company records are changed. The empty QA database may
remain. Four pure tests and Ruff passed in the authoring workspace; the actual
installed repository, live PostgreSQL and frontend build were unavailable.
PDF HTML escaping was tested; a real PDF must be rendered locally.

## 6. Start and test

Terminal 1:

```powershell
cd C:\Users\kjira\Projects\PTBiz
docker compose up -d
cd backend
uv run uvicorn app.main:app --reload
```

Terminal 2:

```powershell
cd C:\Users\kjira\Projects\PTBiz\frontend
npm.cmd run dev
```

Open http://localhost:5173/reports. Select Sales, This Month, and Group by
Customer; click Generate report. Try each grouping and report, then download
both formats. Select November/December 2026 to compare your existing demo data.
Sales by date/customer/salesman should match the dashboard net sales. Product
grouping intentionally excludes services. Payment receipt totals should match
dashboard payments. All five ageing buckets together must match outstanding.
The overdue buckets exclude due-today invoices.

If missing, verify GET /api/v1/reports/data and /api/v1/reports/export in
http://127.0.0.1:8000/docs. If PDF export fails, confirm your company.json and
Thai fonts are installed and run `uv run playwright install chromium`.
Do not reset the database.
