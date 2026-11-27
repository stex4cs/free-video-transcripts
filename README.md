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
- **Prevod titlova, besplatno**: Google (online, bez ključa) ili potpuno offline
  [NLLB-200](https://huggingface.co/facebook/nllb-200-distilled-600M). Ako Google ne radi, program sam pređe na offline.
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
| Pokretanje | dupli klik na `start.command` | dupli klik na `start.bat` |

Program se otvara na **http://127.0.0.1:7860**. Prvo titlovanje preuzima Whisper model (~1,6 GB),
a prvi offline prevod NLLB model (~620 MB).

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
- Modeli (Whisper: MIT; NLLB-200: CC-BY-NC 4.0) se ne nalaze u repozitorijumu, preuzimaju se pri prvom korišćenju.
  NLLB je za **nekomercijalnu** upotrebu.
