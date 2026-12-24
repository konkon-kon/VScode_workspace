@echo off
setlocal

REM All paths are quoted because parent folder "200 Antigravity Files" contains spaces.
set "APP_ROOT=%~dp0..\.."
set "VENV_PYTHON=%APP_ROOT%\.venv\Scripts\python.exe"

if exist "%VENV_PYTHON%" (
    set "PYTHON_EXE=%VENV_PYTHON%"
) else (
    set "PYTHON_EXE=python"
)

pushd "%APP_ROOT%"
"%PYTHON_EXE%" -m fm_bridge %*
set "EXIT_CODE=%ERRORLEVEL%"
popd

exit /b %EXIT_CODE%
