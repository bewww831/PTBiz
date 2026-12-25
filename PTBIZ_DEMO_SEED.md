# PTBiz demo reset and seed (through Phase 9.10)

**Destructive operation when explicitly applied. Use only the local development
database.** Never run against real company accounting records. No reset was
executed on your database while creating this package.

## Contents and scope

- backend/scripts/demo_seed.py: guarded CLI; default read-only dry run.
- backend/scripts/demo_seed_data.py: deterministic fictional fixture definitions.
- backend/tests/test_demo_seed.py: guard/backup/atomicity and isolated full-model tests.

No migration, app source, frontend route, company.json, logo, unit definitions,
categories, or configuration is replaced. Units and categories stay intact;
missing standard PCS/DOZEN/BOX/BUNDLE unit definitions are added if needed.
An inactive or differently named required unit aborts the reset rather than
changing the reference data.

Known business tables (including document number sequences) are truncated in
one PostgreSQL transaction with RESTRICT, never CASCADE. Existing customer,
salesman, catalog, order, invoice, return, payment, billing and batch records
will be deleted. The script refuses unknown/missing tables and requires the
Phase 9.7 Alembic head b97d41a0c352 (Phase 9.8–9.10 add no migrations).
It also refuses non-loopback URLs, other databases/ports, production
environment flags, non-public schemas and additional database client sessions.
It is specifically intended for your Docker container ptbiz-postgres
and local database ptbiz (or ptbiz_demo) on port 5432.

## 1. Install (PowerShell)

Stop the frontend/backend dev servers using Ctrl+C. Disconnect DBeaver and
close other database sessions. Keep Docker Desktop running.

```powershell
cd C:\Users\kjira\Projects\PTBiz
git status
Expand-Archive -LiteralPath "$HOME\Downloads\PTBiz_demo_seed.zip" -DestinationPath . -Force
docker compose up -d
docker compose ps
cd backend
uv run alembic current
uv run alembic heads
uv run alembic check
uv run ruff check scripts tests/test_demo_seed.py
uv run python -m pytest tests/test_demo_seed.py -v
```

If any check fails, stop and resolve it before proceeding. The full-model test
creates an entirely separate in-memory SQLite database and rolls it back;
it does not modify PostgreSQL. In the isolated development workspace, 12
standalone tests passed; the one real-ORM integration test requires your
installed PTBiz repository and must pass on your PC before applying.

## 2. Inspect the reset plan (read-only)

```powershell
uv run python -m scripts.demo_seed
```

Review the target and table counts. It should say
"Dry run only: no database changes." If an unexpected table or revision is
reported, do not bypass the check; report the output.

## 3. Apply ONLY if all the data is expendable

```powershell
uv run python -m scripts.demo_seed --apply
```

The program asks for the exact phrase:

```text
RESET LOCAL ptbiz
```

(If you intentionally configured ptbiz_demo, it asks for RESET LOCAL ptbiz_demo.)

Type the phrase interactively only after checking the database name.
The script compares the configured database server's PostgreSQL system
identifier with the Docker container, runs pg_dump in custom archive format,
validates that pg_restore can read the archive's table of contents, and saves
the binary backup to:

```text
C:\Users\kjira\PTBiz-demo-backups\ptbiz-before-demo-<timestamp>.dump
```

The exact location is printed. You can specify another location outside the
repo with --backup-dir. If backup fails, no reset is attempted. The container
must support local socket authentication for its PostgreSQL user; if it does
not, the command stops safely. The pg_control_system query requires the
appropriate PostgreSQL permissions. Use your existing local dev database
account; do not grant production privileges.

After the backup, the script rechecks schema/offline status, truncates only
the explicitly listed business tables and inserts fixtures via validated
customer/salesman/order services and catalog ORM objects. The service-level
commits operate on savepoints within one outer PostgreSQL transaction.
The entire transaction rolls back if seed or count validation fails.
Keep all other clients stopped until it finishes. The backup precedes the
transaction and is best taken while no other clients are writing.

## 4. Expected demo counts

| Record | Count |
|---|---:|
| Customers | 12 |
| Salesmen | 4 |
| Products | 10 |
| Services | 3 |
| Product-specific packaging units | 43 (40 product, 3 service) |
| Sales orders | 30 drafts |
| Direct company orders | 8 |
| Northern / Southern / Central / Northeastern | 6 / 6 / 5 / 5 |
| November / December 2026 drafts | 15 / 15 |
| Invoices / returns / payments | 0 |
| Billing statements / batches / runs | 0 |
| Document number sequence rows | 0 |

Customer names, codes and notes are visibly marked DEMO/test. Addresses are
fictional; no tax IDs, contact numbers or emails are fabricated. The orders
contain different product packaging, negotiated-style quantity mixes,
percentage/fixed discounts and optional VAT. Some customers have both direct
and salesman orders. Quantities always remain in their selected packaging
units; 12 pieces never auto-convert to a dozen. Product-specific box size is
6, 9 or 12 dozen, bundle size 2 or 4 boxes. Services use pieces.

## 5. Start the app

In a backend PowerShell terminal:

```powershell
cd C:\Users\kjira\Projects\PTBiz\backend
uv run uvicorn app.main:app --reload
```

In a separate frontend terminal:

```powershell
cd C:\Users\kjira\Projects\PTBiz\frontend
npm.cmd run dev
```

Open http://localhost:5173. Products and Customers should show demo data.
Sales Orders should show 30 drafts. Issue invoices manually, using an invoice
date on/after the order date; if you want to test November/December billing
periods, choose the appropriate historic invoice dates yourself in the app.
Billing Centre will remain empty until you issue invoices and generate batches.

## Restore / recovery

The backup is an original PostgreSQL custom archive. Keep it private and
do not commit it or send it to ChatGPT. To verify a restore without overwriting
your existing database, restore into a NEW database named ptbiz_restore_check.
Run from PowerShell with Docker running (requires the dev DB user to have
CREATEDB; abort if that database already exists). Use the exact backup path
printed by the script:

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

Inspect the new database in DBeaver before considering a production restore.
This procedure does not replace the original ptbiz database.
Do not use docker compose down -v; that would delete the PostgreSQL volume.
