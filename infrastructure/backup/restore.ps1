# Restore a dump into a NEW database so nothing live is overwritten. Check it, then switch over
# (see docs/deployment/DEPLOYMENT_GUIDE.md).
#   .\infrastructure\backup\restore.ps1 -File backups\aiforge-20260101-020000.dump -Database aiforge_restore
param(
  [Parameter(Mandatory)][string]$File,
  [string]$Database = "aiforge_restore",
  [string]$ComposeFile = "docker-compose.prod.yml",
  [string]$EnvFile = ""
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path $File)) { throw "No such file: $File" }
if ($Database -notmatch '^[a-z_][a-z0-9_]*$') { throw "Use a simple lowercase database name" }
if ($Database -eq "aiforge") { throw "Restore into a new database, not the live one" }
$compose = @("compose", "-f", $ComposeFile)
if ($EnvFile) { $compose += @("--env-file", $EnvFile) }
& docker @compose exec -T postgres psql -U aiforge -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $Database"
if ($LASTEXITCODE -ne 0) { throw "Could not create $Database (does it already exist?)" }
cmd /c "docker $($compose -join ' ') exec -T postgres pg_restore -U aiforge -d $Database --no-owner < `"$File`""
if ($LASTEXITCODE -ne 0) { throw "Restore reported errors" }
Write-Host "Restored into database $Database"
