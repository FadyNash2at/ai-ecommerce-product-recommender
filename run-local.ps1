# E-Commerce Product Recommender - Local PowerShell Launcher
Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "  Starting E-Commerce Product Recommender (Local Mode)  " -ForegroundColor Cyan
Write-Host "  Note: Local mode uses SQLite (ecommerce.db)           " -ForegroundColor Yellow
Write-Host "========================================================" -ForegroundColor Cyan

$projectRoot = $PSScriptRoot

# 1. Start Backend in a new terminal window
Write-Host "`n[1/2] Starting FastAPI Backend on http://localhost:8000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$projectRoot\backend'; python -m alembic upgrade head; python -m uvicorn app.main:app --reload --port 8000"

Start-Sleep -Seconds 2

# 2. Start Frontend in a new terminal window
Write-Host "[2/2] Starting React Frontend on http://localhost:5173 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$projectRoot\frontend'; npm run dev"

Write-Host "`n========================================================" -ForegroundColor Cyan
Write-Host " All services started!" -ForegroundColor Yellow
Write-Host " - Frontend Web App : http://localhost:5173" -ForegroundColor White
Write-Host " - FastAPI Swagger  : http://localhost:8000/docs" -ForegroundColor White
Write-Host "========================================================" -ForegroundColor Cyan
