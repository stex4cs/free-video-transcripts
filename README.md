# Titlovi Studio — besplatni automatski titlovi

**Lokalni program za automatsko titlovanje videa i prevod titlova.** Radi na tvom računaru,
bez pretplate, bez naloga i bez plaćenih API-ja. Besplatna alternativa za online alate
za titlove.

*Free, local auto-subtitles for video (word-level karaoke styles, translation, burned-in MP4 / SRT / ASS export).
Runs on your machine with Whisper + FFmpeg. UI is in Serbian (Latin script).*

![Editor](docs/editor.png)

## Šta radi
- **Prepoznavanje govora sa vremenom za svaku reč**: [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
  `large-v3-turbo`, lokalno. Koristi NVIDIA GPU (CUDA), Apple GPU (Metal) ili procesor.
  Za strane jezike tu su i [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR) (30 jezika) i
  [NVIDIA Parakeet v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) (25 evropskih jezika, vrlo brz).
  Ako izabrani model ne zna jezik (npr. srpski), program sam pređe na Whisper.
- **Prevod titlova, besplatno**: Google (online, bez ključa) ili potpuno offline
  [TranslateGemma 12B](https://blog.google/innovation-and-ai/technology/developers-tools/translategemma/)
  preko [Ollame](https://ollama.com). Ako Google ne radi, program sam pređe na offline.
- **Editor kao u pravom alatu za montažu**: lista titlova levo (klik = skok na to mesto, tekst se ispravlja direktno,
  aktivna reč se boji), **Enter deli titl**, **Backspace spaja**, ⋮ meni (podeli, spoji, dodaj, obriši), vreme svakog
  titla se upisuje ručno. Na **vremenskoj liniji sa talasnim oblikom zvuka** titlovi se pomeraju i skraćuju prevlačenjem.
  Ima i undo/redo (⌘Z), podelu na glavi reprodukcije (S), uklanjanje poštapalica, pomeranje svih titlova (sinhronizacija),
  brzinu reprodukcije, Pronađi/Zameni i latinicu ⇄ ćirilicu.
- **14 stilova titlova** (pogledaj ispod) i potpuna kontrola: font, veličina, pozicija, boje, obrub,
  senka, kutija, sjaj, nagib, animacije.
- **Izvoz**: MP4 sa „zapečenim“ titlovima (FFmpeg + libass), SRT, ASS, VTT i čist transkript (TXT).
- **Vertikalni 9:16 (reels)** i horizontalni video, uz ispravnu rotaciju snimaka sa telefona.
- Pregled u browseru je kalibrisan prema libass-u, pa izgleda kao gotov MP4 (`tools/test_preview.py`).

![Stilovi](docs/stilovi.png)

*Reels · Marker · Jedna reč · Senka reči · Pisaća mašina · Neon · Pop linija · Nagib · Kutija · Dokumentarni
(+ Klizanje, Bioskop, Sport, Moderno). Slike su pravi libass render, ne pregled.*

## Brzi start
| | Mac | Windows |
|---|---|---|
| Python | `brew install python@3.12` | `winget install Python.Python.3.12` |
| FFmpeg sa libass | `brew install ffmpeg-full` | `winget install Gyan.FFmpeg` |
| Ollama (offline prevod) | `brew install ollama` | `winget install Ollama.Ollama` |
| Pokretanje | dupli klik na `start.command` | dupli klik na `start.bat` |

Program se otvara na **http://127.0.0.1:7860**. Prvo titlovanje preuzima Whisper model (~1,6 GB),
a prvi offline prevod TranslateGemma 12B (~8 GB). Qwen3-ASR (~4,5 GB sa alignerom)
i Parakeet (~670 MB) se preuzimaju tek kad ih izabereš.

Detaljno uputstvo: **[UPUTSTVO.md](UPUTSTVO.md)** · Arhitektura i plan za SaaS: **[ARHITEKTURA.md](ARHITEKTURA.md)**

## Kako radi
```
video ──► faster-whisper (reči + vreme) ──► [prevod po rečenicama] ──► editor (grupisanje u titlove, stil)
                                                                         │
                                       MP4 (FFmpeg + libass ASS) ◄───────┴──► SRT / ASS
```
Python + Flask backend (`titlovi/`), frontend je jedan `static/index.html` sa čistim JS-om (bez build koraka).

## Licenca
- Kod: [MIT](LICENSE)
- Fontovi u `fonts/`: SIL Open Font License 1.1 (licence u `fonts/licence/`). To su statične instance
  originalnih variable fontova, preimenovane u „TS …“, napravljene sa `tools/build_fonts.py`.
- Modeli se ne nalaze u repozitorijumu, preuzimaju se pri prvom korišćenju: Whisper (MIT), Qwen3-ASR i
  Qwen3-ForcedAligner (Apache 2.0), Parakeet v3 (CC-BY 4.0) i TranslateGemma (Gemma Terms of Use).
