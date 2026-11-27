@echo off
rem Titlovi Studio - pokretanje na Windows-u (dupli klik)
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
for %%V in (3.12 3.11 3.13) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo Python nije pronadjen. Instaliraj ga:  winget install Python.Python.3.12
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Pravim virtuelno okruzenje...
  %PY% -m venv .venv || (pause & exit /b 1)
)

if not exist ".venv\.req-ok" (
  echo Instaliram potrebne pakete ^(samo prvi put, par minuta^)...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo Instalacija nije uspela. & pause & exit /b 1)
  echo ok> ".venv\.req-ok"
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo.
  echo UPOZORENJE: FFmpeg nije pronadjen ^(potreban za izvoz MP4 sa titlovima^).
  echo Instaliraj:  winget install Gyan.FFmpeg   ^(pa ponovo pokreni start.bat^)
  echo.
)

".venv\Scripts\python.exe" run.py
pause
