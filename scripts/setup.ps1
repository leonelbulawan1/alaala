# One-time setup for Windows (PowerShell). Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Test-Path .env)) {
  $secret = [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Maximum 256 }))
  (Get-Content .env.example) -replace '^ALAALA_SECRET_KEY=.*$', "ALAALA_SECRET_KEY=$secret" | Set-Content .env
  Write-Host "Created .env with a random secret key"
}
python -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -q --upgrade pip
backend\.venv\Scripts\pip install -q -r backend\requirements.txt
Push-Location backend; .\.venv\Scripts\python -m app.seed; Pop-Location
Push-Location frontend; npm install; Pop-Location
backend\.venv\Scripts\python scripts\check_environment.py
Write-Host "Setup finished. Start the app with: powershell -File scripts\dev.ps1"
