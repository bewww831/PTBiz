# PTBiz Phase 11.1 — Company and invoice document settings

An incremental patch for Phase 10.3, not a replacement project. No reset,
database migration or credit-term changes. No tax invoice implementation.

## 1. Prepare and extract

Stop Uvicorn and Vite with Ctrl+C in their respective terminals. Keep PostgreSQL
running. Download the ZIP to Downloads.

In VS Code PowerShell:
```powershell
$repo = "C:\Users\kjira\Projects\PTBiz"
$stage = Join-Path $env:TEMP ("PTBiz_11_1_" + (Get-Date -Format "yyyyMMdd-HHmmss"))
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\PTBiz_phase_11_1.zip" -DestinationPath $stage
Set-Location $repo
git status
```

Commit existing work before proceeding. Back up private company assets outside
the repository:
```powershell
$private = Join-Path $env:USERPROFILE ("PTBiz-private-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Path $private
foreach ($name in @("company.json", "company-logo.png")) {
    $path = Join-Path "$repo\backend\app\assets" $name
    if (Test-Path $path) { Copy-Item -LiteralPath $path -Destination $private }
}
```

## 2. Preflight and install

```powershell
Set-Location "$repo\backend"
uv run python "$stage\tools\apply_phase_11_1.py" --repo $repo
```

Proceed only if preflight passes. If a file differs, stop and share the error;
do not overwrite the whole file with an older version.

```powershell
uv add pillow
uv run python "$stage\tools\apply_phase_11_1.py" --repo $repo --apply
if ($LASTEXITCODE -ne 0) { throw "Patch failed; stop here." }
Set-Location $repo
$files = @(
  "backend\app\core\invoice_print_settings.py",
  "backend\app\services\company_settings_service.py",
  "backend\app\api\v1\endpoints\company_settings.py",
  "backend\tests\test_company_settings.py",
  "frontend\src\features\settings\CompanySettingsPage.tsx",
  "frontend\src\features\settings\SettingsPage.tsx"
)
foreach ($file in $files) {
    Copy-Item -LiteralPath (Join-Path $stage $file) -Destination (Join-Path $repo $file)
}
```

The patch backs up only the three modified code files to your home directory.
Existing JSON/logo files are not overwritten during installation.

## 3. Connect the backend route

In backend/app/api/v1/router.py add with the imports:
```python
from app.api.v1.endpoints import company_settings
```
After the other router registrations:
```python
api_router.include_router(company_settings.router)
```
Do not remove any other routes or register this twice.

## 4. Connect the frontend route

In frontend/src/App.tsx replace the existing CatalogueSettingsPage import:
```tsx
import SettingsPage from "@/features/settings/SettingsPage";
```
On your existing settings route, replace element={<CatalogueSettingsPage />}
with element={<SettingsPage />}. Leave other routes and implementedRoutes
unchanged. The new wrapper preserves the old Catalogue settings tab.

## 5. Validate

```powershell
Set-Location "$repo\backend"
uv run ruff check app/core/company_identity.py app/core/invoice_print_settings.py app/services/company_settings_service.py app/services/invoice_pdf.py app/api/v1/endpoints/company_settings.py tests/test_company_settings.py --fix
uv run ruff format app/core/company_identity.py app/core/invoice_print_settings.py app/services/company_settings_service.py app/services/invoice_pdf.py app/api/v1/endpoints/company_settings.py tests/test_company_settings.py
uv run ruff check .
uv run python -m pytest tests/test_company_settings.py -v
uv run python -m pytest tests/test_invoice_pdf.py -v
Set-Location "$repo\frontend"
npm.cmd run build
npm.cmd run lint
```

The existing PDF tests need Playwright Chromium. If missing, from backend run
`uv run playwright install chromium`. Run the full regression suite using your
existing isolated test database procedure (never a live company database).

## 6. Run locally

Backend terminal:
```powershell
Set-Location "C:\Users\kjira\Projects\PTBiz\backend"
$env:PTBIZ_ENABLE_LOCAL_SETTINGS = "1"
uv run uvicorn app.main:app --reload --host 127.0.0.1
```
Frontend terminal:
```powershell
Set-Location "C:\Users\kjira\Projects\PTBiz\frontend"
npm.cmd run dev
```
Use http://localhost:5173 (or http://127.0.0.1:5173). If Vite is already running,
use that instance rather than launching a second. The settings endpoints are
disabled by default, restricted to direct loopback connections and the expected
development frontend origins. Never enable the flag in cloud/shared deployments;
authentication is still needed before production usage.

## 7. Manual acceptance

- Open Settings > Company & Documents. Existing company configuration appears.
- Save company details and optionally upload a PNG/JPEG logo (max 5 MB, 2000x2000).
- Confirm Catalogue tab still opens and functions.
- Default delivery/reserve/accounting titles match earlier invoices.
- Set a distinctive copy title and select two copies. Save and issue a NEW test
  invoice; select Saved copy set on PDF actions. Verify exactly the selected
  copy types, the updated titles and signature labels. Individual copies remain
  printable. Multi-page invoices can occupy more pages than copy count.
- Reprint an old invoice: legacy copies and original saved company text remain.
  Logo is still the current shared asset, so reprinted historical PDFs may show
  the new logo. Keep finalized original PDFs if exact historical artwork matters.
- Restore desired settings after testing. Do not issue artificial invoices in
  a real production database.
- Open billing/returns/commissions/reports to verify no routing regressions.
- Confirm private company settings and logo are not staged in Git:
```powershell
Set-Location $repo
git check-ignore -v backend/app/assets/company.json backend/app/assets/company-logo.png
git ls-files -- backend/app/assets/company.json backend/app/assets/company-logo.png
git status --short
```
If the private assets are not ignored, add both paths to .gitignore before
staging. If already tracked, do not push until you review the exposure.

## Scope and test result

Supports 1–3 invoice copy roles, custom titles and three signature labels.
The saved copy set is a print preference; physical printer settings are not
changed. Other PDF types retain their existing templates.
New invoices embed preferences in their existing company snapshot JSON field.
No invoice numbers, prices, VAT, due dates, payments or balances are changed.

In the packaging environment, eight new tests and four existing non-rendering
invoice PDF tests passed. Two full PDF tests could not render because the
Chromium executable was unavailable. The actual Windows frontend build and
full browser integration must be verified locally.
