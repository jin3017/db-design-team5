@echo off
setlocal
cd /d "%~dp0"
set "DB_NAME=team5_db_test_codex_20261202_dbbc7d"
echo Using isolated MySQL test database: %DB_NAME%
".venv\Scripts\python.exe" run.py
endlocal
