@echo off
TITLE E-Commerce Product Recommender - Local Launcher
echo ========================================================
echo   Starting E-Commerce Product Recommender (Local Mode)
echo   Note: Local mode uses SQLite (ecommerce.db)
echo ========================================================

:: 1. Start Backend in a new window
echo [1/2] Starting FastAPI Backend on http://localhost:8000 ...
start "E-Commerce Backend" cmd /k "cd backend && python -m alembic upgrade head && python -m uvicorn app.main:app --reload --port 8000"

:: 2. Wait 2 seconds
timeout /t 2 /nobreak >nul

:: 3. Start Frontend in a new window
echo [2/2] Starting React Frontend on http://localhost:5173 ...
start "E-Commerce Frontend" cmd /k "cd frontend && npm run dev"

echo.
echo ========================================================
echo  All services started!
echo  - Frontend Web App : http://localhost:5173
echo  - FastAPI Swagger  : http://localhost:8000/docs
echo ========================================================
echo Press any key to exit this launcher window...
pause >nul
