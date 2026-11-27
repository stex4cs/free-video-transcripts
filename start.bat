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

rem .req-v2: posle dodavanja Qwen3-ASR / Parakeet (torch) paketi se instaliraju ponovo
if not exist ".venv\.req-v2" (
  echo Instaliram potrebne pakete ^(samo prvi put, par minuta^)...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
  where nvidia-smi >nul 2>&1
  if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install torch || (echo Instalacija nije uspela. & pause & exit /b 1)
  ) else (
    echo NVIDIA GPU pronadjen - instaliram PyTorch sa CUDA podrskom ^(~2,5 GB^)...
    ".venv\Scripts\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cu126 || (echo Instalacija nije uspela. & pause & exit /b 1)
  )
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo Instalacija nije uspela. & pause & exit /b 1)
  echo ok> ".venv\.req-v2"
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo.
  echo UPOZORENJE: FFmpeg nije pronadjen ^(potreban za izvoz MP4 sa titlovima^).
  echo Instaliraj:  winget install Gyan.FFmpeg   ^(pa ponovo pokreni start.bat^)
  echo.
)

if not exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
  where ollama >nul 2>&1
  if errorlevel 1 (
    echo Napomena: za najbolji offline prevod ^(TranslateGemma^) instaliraj Ollamu:  winget install Ollama.Ollama
  )
)

".venv\Scripts\python.exe" run.py
pause
