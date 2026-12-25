# Run from any working directory. Creates a verified local backup; no DB writes.
param(
    [string]$Repo = (Split-Path -Parent $PSScriptRoot),
    [string]$BackupRoot = (Join-Path $env:USERPROFILE "PTBiz-private-backups")
)
$ErrorActionPreference = "Stop"
$repoPath = (Resolve-Path $Repo).Path
$backupPath = [IO.Path]::GetFullPath($BackupRoot)
$prefix = $repoPath.TrimEnd([char]92) + [char]92
if ($backupPath -eq $repoPath -or $backupPath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Backup directory must be outside the Git repository."
}
New-Item -ItemType Directory -Path $backupPath -Force | Out-Null
$id = (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + [Guid]::NewGuid().ToString("N").Substring(0,8)
$dest = Join-Path $backupPath $id
New-Item -ItemType Directory -Path $dest | Out-Null
$temp = "/tmp/ptbiz-backup-$id.dump"
function Check($operation) { if ($LASTEXITCODE -ne 0) { throw "$operation failed." } }
Push-Location $repoPath
try {
    $dbUser = (docker compose exec -T postgres printenv POSTGRES_USER).Trim()
    Check "Read DB user"
    $dbName = (docker compose exec -T postgres printenv POSTGRES_DB).Trim()
    Check "Read DB name"
    if (!$dbUser -or !$dbName) { throw "Database name or user is missing." }
    docker compose exec -T postgres pg_dump -U $dbUser -d $dbName -Fc -f $temp
    Check "Database dump"
    docker compose exec -T postgres pg_restore --list $temp | Out-Null
    Check "Archive inventory"
    docker compose cp "postgres:$temp" (Join-Path $dest "ptbiz.dump")
    Check "Copy database dump"
    foreach ($name in @("company.json", "company-logo.png")) {
        $asset = Join-Path "$repoPath\backend\app\assets" $name
        if (Test-Path -LiteralPath $asset) { Copy-Item -LiteralPath $asset -Destination $dest }
    }
    Get-ChildItem -File $dest | Get-FileHash -Algorithm SHA256 |
        Select-Object @{n="filename";e={Split-Path -Leaf $_.Path}},Hash |
        ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $dest "SHA256.json")
    Write-Host "Backup complete: $dest"
    Write-Host "Archive inventory checked; a separate restore drill is still required."
} catch {
    Set-Content -Path (Join-Path $dest "BACKUP_FAILED.txt") -Value "Backup incomplete. Do not use."
    throw
} finally {
    docker compose exec -T postgres rm -f $temp | Out-Null
    Pop-Location
}
