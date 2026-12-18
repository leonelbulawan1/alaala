# Start backend (:8000) in a new window and the frontend (:5173) in this one.
Set-Location (Join-Path $PSScriptRoot "..")
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd backend; .\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000"
Set-Location frontend
npm run dev
