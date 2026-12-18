Set-Location (Join-Path $PSScriptRoot "..")
Write-Host "== Prolog (plunit) =="; Push-Location backend; swipl -q -g "consult('prolog/tests/access_tests.pl'), run_tests" -t halt; Pop-Location
Write-Host "== Backend (pytest) =="; Push-Location backend; .\.venv\Scripts\python -m pytest -q; Pop-Location
Write-Host "== Frontend (vitest) =="; Push-Location frontend; npm test; Pop-Location
