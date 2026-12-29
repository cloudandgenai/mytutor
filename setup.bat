@echo off
rem First-time setup: Python packages, offline models (about 200 MB) and the web app.
cd /d "%~dp0"
python -m pip install --quiet uv || goto failed
python -m uv sync --extra llm || goto failed
.venv\Scripts\python scripts\get_models.py || goto failed
cd web
call npm install || goto failed
call npm run build || goto failed
cd ..
echo.
echo Ready. Run start.bat, or "start.bat phone" to use an Android phone too.
exit /b 0
:failed
echo.
echo Setup stopped. Fix the message above and run setup.bat again.
exit /b 1
