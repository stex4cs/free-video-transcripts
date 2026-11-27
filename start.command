#!/bin/bash
# Titlovi Studio — pokretanje na Mac-u (dupli klik)
cd "$(dirname "$0")" || exit 1

PY=""
for c in python3.12 python3.11 python3.13 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Python nije pronađen. Instaliraj ga:  brew install python@3.12"
  read -r -p "Pritisni Enter za izlaz..."; exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "Pravim virtuelno okruženje ($PY)..."
  "$PY" -m venv .venv || { read -r -p "Greška. Enter za izlaz..."; exit 1; }
fi

if [ ! -f .venv/.req-ok ] || [ requirements.txt -nt .venv/.req-ok ]; then
  echo "Instaliram potrebne pakete (samo prvi put, par minuta)..."
  .venv/bin/python -m pip install --upgrade pip -q
  .venv/bin/python -m pip install torch || { read -r -p "Instalacija nije uspela. Enter za izlaz..."; exit 1; }
  .venv/bin/python -m pip install -r requirements.txt || { read -r -p "Instalacija nije uspela. Enter za izlaz..."; exit 1; }
  touch .venv/.req-ok
fi

if [ ! -x /opt/homebrew/opt/ffmpeg-full/bin/ffmpeg ] && [ ! -x /usr/local/opt/ffmpeg-full/bin/ffmpeg ]; then
  if ! ffmpeg -hide_banner -filters 2>/dev/null | grep -q " subtitles "; then
    echo ""
    echo "UPOZORENJE: nema FFmpeg-a sa libass podrškom (potreban za izvoz MP4 sa titlovima)."
    echo "Instaliraj:  brew install ffmpeg-full"
    echo ""
  fi
fi

if ! command -v ollama >/dev/null 2>&1 && [ ! -d /Applications/Ollama.app ]; then
  echo "Napomena: za najbolji offline prevod (TranslateGemma) instaliraj Ollamu:  brew install ollama"
fi

exec .venv/bin/python run.py
