@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "ROOT=%~dp0"
set "VENV_DIR=%ROOT%.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"

if not defined PYTHON_BIN (
  set "PYTHON_BIN=py"
)

if not exist "%VENV_PY%" (
  %PYTHON_BIN% -m venv "%VENV_DIR%" 2>nul
  if errorlevel 1 (
    python -m venv "%VENV_DIR%" || exit /b 1
  )
)

"%VENV_PY%" -m pip install --upgrade pip || exit /b 1
"%VENV_PY%" -m pip install -r "%ROOT%requirements.txt" || exit /b 1

set "FORWARD_ARGS="
:collect_args
if "%~1"=="" goto run_scraper
set "FORWARD_ARGS=%FORWARD_ARGS% "%~1""
shift
goto collect_args

:run_scraper
"%VENV_PY%" "%ROOT%main.py" --vehicle_scraper %FORWARD_ARGS%
exit /b %errorlevel%
