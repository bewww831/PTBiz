# PTBiz Phase 9.8 — bulk billing confirmation

Incremental backend patch. Install over the completed Phase 8 and Phase 9.7
project. This does not replace any existing invoices, returns, payments,
individual billing statements or frontend functionality.

## Installation (Windows PowerShell, from PTBiz root)

Stop Uvicorn before replacing files. Check git status and commit or back up
your existing changes. Use a development database with sample data.

```powershell
cd C:\Users\kjira\Projects\PTBiz
git status
$zip = "$HOME\Downloads\PTBiz_phase_9_8.zip"
Expand-Archive -LiteralPath $zip -DestinationPath . -Force
docker compose up -d
cd backend
uv run alembic upgrade head
uv run alembic current
uv run alembic check
uv run ruff check . --fix
uv run ruff format .
uv run ruff check .
uv run python -m pytest tests/test_billing_batch_confirmation.py -v
uv run python -m pytest -v
uv run uvicorn app.main:app --reload
```

Phase 9.8 uses the Phase 9.7 migration (b97d41a0c352) and adds no new migration.
Do not autogenerate another migration. Confirm that the Phase 9.7 billing
router is already registered. Configure the existing company.json before
confirming a run with new invoices.

## API

- POST /api/v1/billing-batches/preview (unchanged)
- POST /api/v1/billing-batches/confirm (201; exact retries also return 201)
- GET /api/v1/billing-batches (optional salesman_id OR direct_only, skip, limit)
- GET /api/v1/billing-batches/{batch_id}
- GET /api/v1/billing-batches/runs/{run_id}

Open http://127.0.0.1:8000/docs. Confirmation body is:
```json
{
  "filters": {
    "scope": "company",
    "period_start": "2026-12-01",
    "period_end": "2026-12-23",
    "billing_date": "2026-12-23",
    "include_older": true
  },
  "preview_token": "<64-character hash from preview>",
  "request_id": "<new UUID>"
}
```

For a narrowed selection, send selected_invoice_ids in the preview filters
and reuse the same filters on confirmation. Omitted selection includes all
eligible invoices. For one salesman, use scope salesman and salesman_id.
Other scopes: all_salesmen, direct, company.

Optional due_date overrides new statement due dates only and cannot precede
billing_date. Without override, each new statement uses the latest original
invoice due date or the billing date, whichever is later. Existing statements
retain their original dates. Included older invoices expand the period of
new individual statements if needed.

Use a fresh request_id for a distinct run. Keep the SAME request_id, preview
token, filters and due_date on network retry; changed requests using the same
ID return conflict. Review a fresh preview if balances or eligibility changed.

## Smoke test (second PowerShell terminal)

Use sample invoices only; confirmation issues real billing documents in the
connected development database. Adjust the dates or scope to match your data.

```powershell
$base = "http://127.0.0.1:8000/api/v1/billing-batches"
$today = Get-Date -Format yyyy-MM-dd
$start = Get-Date -Day 1 -Format yyyy-MM-dd
$filters = @{
    scope = "company"
    period_start = $start
    period_end = $today
    billing_date = $today
    include_older = $true
}
$preview = Invoke-RestMethod -Method Post -Uri "$base/preview" -ContentType "application/json" -Body ($filters | ConvertTo-Json -Depth 20)
$preview | ConvertTo-Json -Depth 20
```

Inspect the preview. Only proceed if it has at least one invoice and you
want to issue the sample documents. Run the next block once, then retry
using the same $body:

```powershell
$body = @{
    filters = $filters
    preview_token = $preview.preview_token
    request_id = [guid]::NewGuid().ToString()
} | ConvertTo-Json -Depth 20
$run = Invoke-RestMethod -Method Post -Uri "$base/confirm" -ContentType "application/json" -Body $body
$run | ConvertTo-Json -Depth 20
$retry = Invoke-RestMethod -Method Post -Uri "$base/confirm" -ContentType "application/json" -Body $body
$run.id -eq $retry.id
Invoke-RestMethod -Uri "$base/runs/$($run.id)" | ConvertTo-Json -Depth 20
Invoke-RestMethod -Uri $base | ConvertTo-Json -Depth 20
$batchId = $run.batches[0].id
Invoke-RestMethod -Uri "$base/$batchId" | ConvertTo-Json -Depth 20
```

Expected: equal run IDs (True), identical batch numbers, one batch per
salesman or direct group, one newly issued statement per customer within each
owner group if they have new invoices, no duplicate receivables or automatic
payments. A subsequent preview shows those outstanding invoices as
carry_forward, pointing to existing statement IDs. It does not issue anything.

Also test stale preview: save a preview, record a legitimate sample payment
against one of its invoices, then attempt confirmation using the old token
and a NEW request ID. Expect conflict (409), with no run, batch or statement
created by that request.

## Transaction / records

The run's request ID is unique. The database field preview_token stores the
hash of the full confirmation payload, including the original preview token
and due-date override, for idempotent retries. Confirmed runs are immutable
snapshots. A run includes one or more owner batches; each line links to its
original invoice and existing/new billing statement. No additional debt or
payment allocation is created. New documents, reservations, run/batch records
and BAT/BILL sequence updates commit together. Locks are acquired in stable
UUID order, and balances are checked again before issuing.

Existing active statements are not modified, even if they contain other
invoices outside the current group. Batch details include only the selected
invoice lines, with historical amounts and current linked statement status.
A new run with a different request ID may carry an unpaid invoice forward
again; it reuses the statement and is not a new sale. The commission/collection
report must use original invoice identity (not cumulative batch totals) to
avoid double-counting. Cancelled historical statements remain linked to old
batches. There is no batch cancellation, PDF export or frontend confirmation
UI in this patch.

## Testing

The new tests use an isolated SQLite database with the real Phase 8 / 9.7
billing models and projected upstream fixture tables. They verify:
- atomic rollback even after creating the first customer statement;
- exact request replay and conflict on reuse with a changed payload;
- fresh balance and post-lock preview revalidation;
- carried-forward reuse and historical amounts after payments;
- batch/list/run retrieval and registered endpoint shapes.

Local isolated source checks passed (17 tests including Phase 9.7 tests).
The complete Windows project and real PostgreSQL concurrency were not
available here; run the full suite and smoke test before use in production.
