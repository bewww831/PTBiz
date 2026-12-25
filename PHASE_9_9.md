# PTBiz Phase 9.9 — Billing Centre frontend

Apply over installed Phase 9.8. The existing sidebar route
`/billing-statements` now opens the Billing Centre by default.
The Individual statements button preserves the original billing list, draft
editor, payment form, cancellation and PDF actions. Existing deep links
`?id=...` still open the original individual document details.

## Install

Stop the frontend dev server. Save/commit any custom local modifications.
From the PTBiz root in PowerShell:

```powershell
cd C:\Users\kjira\Projects\PTBiz
git status
Expand-Archive -LiteralPath "$HOME\Downloads\PTBiz_phase_9_9.zip" -DestinationPath . -Force
docker compose up -d
cd frontend
npm.cmd run build
npm.cmd run lint
node --experimental-strip-types --test tests/billingBatchWorkflow.test.mjs
npm.cmd run dev
```

Start the Phase 9.8 backend in a second terminal:
```powershell
cd C:\Users\kjira\Projects\PTBiz\backend
uv run alembic current
uv run uvicorn app.main:app --reload
```

No new dependencies, migration, route registration or sidebar edit is needed.
The archive replaces BillingStatementsPage.tsx using the Phase 8.8 source
and adds five source/test files. If you have customised the original page
since Phase 8.8, merge the new import and final list/centre branch rather than
overwriting those customisations.

## Workflow

1. Open Billing Statements in the sidebar; it opens Billing Centre.
2. New batch → choose one salesman, all salesmen, direct company sales, or
   entire company. Salesman options include inactive reps for older debt.
3. Set the period and billing date; include older unpaid invoices if needed.
   An optional due date applies to new statements only.
4. Find outstanding invoices. Select/deselect across all invoices or by
   salesman/customer. The selection subtotal uses exact integer cents.
5. Review selected invoices. This makes a second API preview using explicit
   invoice IDs; authoritative balances and a new preview token are returned.
6. Confirm billing batch after reviewing. New statements issue while existing
   active statements are reused. No receipt or payment is created.
7. View confirmed run, owner batch and individual linked statement.
   Existing statement PDF actions remain available via individual details.

Batch history filters by owner and supports pagination. Amounts shown in
confirmed histories are snapshots, not today's balance. A carried-forward
statement may contain additional historic invoices outside this batch.

## Safe retries

Before sending a confirm, the browser saves the exact payload and request
ID in localStorage under ptbiz-billing-batch-pending-v1. It will not send
a new mutation if this save fails. A network or server uncertainty leaves
the same pending request available on returning to Billing Centre, including
after refresh. Retry saved confirmation uses the same request ID.
A 409/422 rejection clears that request and requires a fresh preview.
Do not clear browser data during a confirmation. If storage is unreadable,
check the batch history and request outcome with the administrator first.

## Manual tests (development sample data only)

- Check one salesman, all salesmen, direct company sales and entire company.
- Ensure individual/group/customer selections change the subtotal and that
  reviewing shows only selected invoice IDs.
- Verify an empty selection cannot proceed; invalid dates cannot confirm.
- Confirm a batch with multiple owners; check one batch per owner.
- Open historical batches and check the original linked billing statements.
- Preview again; previously issued unpaid invoices show Carry forward.
- Create a sample payment after review and confirm the stale preview;
  expect conflict with no new batch created.
- Simulate offline/network uncertainty before confirmation; restore network,
  reload the page and retry the saved request. Verify exactly one run for
  the same request_id. Only use sample data.
- Open Individual statements and confirm legacy list, editor, detail and PDFs.
- Check desktop and mobile layouts; wide invoice tables scroll horizontally.

## Verification / boundaries

Six standalone Node workflow tests passed: selection, exact subtotal,
validation, reviewed payload, idempotent recovery and failure-closed storage.
The actual Windows repository, frontend dependencies, and live browser were
not available in this workspace, so run the build, lint and manual smoke
tests above before merging. No backend changes are included.

Collection report PDF, revised commission report and bulk-print packages
are subsequent phases. Existing individual billing PDF functions are not
replaced. Billing Centre does not automatically record money collected by
salesmen or calculate their commission.
