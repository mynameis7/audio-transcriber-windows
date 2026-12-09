@echo off
setlocal
cd /d "%~dp0"

echo === AudioTranscriber Windows build (uv) ===
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] The "py" launcher was not found.
    echo Install Python 3.12 from https://www.python.org/downloads/ and rerun this script.
    pause
    exit /b 1
)

echo [1/4] Checking for uv...
where uv >nul 2>nul
if errorlevel 1 (
    echo       uv not found - installing via the official PowerShell installer...
    powershell -NoProfile -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    if errorlevel 1 (
        echo [ERROR] uv install failed. You can install it manually from https://docs.astral.sh/uv/ and rerun.
        pause
        exit /b 1
    )
    set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)

echo [2/4] Creating virtual environment + installing dependencies...
uv python install 3.12
uv sync
if errorlevel 1 (
    echo [ERROR] dependency install failed.
    pause
    exit /b 1
)

echo [3/4] Building executable (takes a few minutes)...
uv run pyinstaller --noconfirm --clean audio_transcriber.spec
if errorlevel 1 (
    echo [ERROR] build failed - see messages above.
    pause
    exit /b 1
)

echo [4/4] Done.
echo.
echo Output: dist\AudioTranscriber\AudioTranscriber.exe
echo Distribute the ENTIRE dist\AudioTranscriber folder.
echo.
pause
