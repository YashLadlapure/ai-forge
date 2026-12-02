# Dump the AI-FORGE database to ./backups and keep the newest N dumps.
#   .\infrastructure\backup\backup.ps1 -ComposeFile docker-compose.prod.yml -EnvFile .env.production
param(
  [string]$ComposeFile = "docker-compose.prod.yml",
  [string]$EnvFile = "",
  [string]$OutDir = "backups",
  [int]$Keep = 14
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $OutDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$file = Join-Path $OutDir "aiforge-$stamp.dump"
$compose = @("compose", "-f", $ComposeFile)
if ($EnvFile) { $compose += @("--env-file", $EnvFile) }
# -Fc is PostgreSQL's compressed custom format; pg_restore can restore parts of it.
cmd /c "docker $($compose -join ' ') exec -T postgres pg_dump -U aiforge -d aiforge -Fc > `"$file`""
if ($LASTEXITCODE -ne 0 -or (Get-Item $file).Length -eq 0) { Remove-Item $file -ErrorAction SilentlyContinue; throw "Backup failed" }
Write-Host "Wrote $file ($((Get-Item $file).Length) bytes)"
Get-ChildItem $OutDir -Filter "aiforge-*.dump" | Sort-Object LastWriteTime -Descending | Select-Object -Skip $Keep | Remove-Item
