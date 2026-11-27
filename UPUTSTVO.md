# Titlovi Studio — uputstvo

Lokalni program za automatsko titlovanje videa i prevod titlova. Radi na tvom računaru,
bez pretplate i bez plaćenih API-ja. Govor se prepoznaje lokalno (Whisper, Qwen3-ASR ili NVIDIA
Parakeet), a prevod je besplatan: Google (online) ili offline (TranslateGemma 12B).

## 1. Instalacija (jednom)

### Mac
1. Python 3.11–3.13: `brew install python@3.12`
2. FFmpeg **sa libass podrškom**: `brew install ffmpeg-full`
   > Običan `brew install ffmpeg` od 2025. nema `subtitles` filter, pa izvoz MP4 ne bi radio.
   > Program sam pronalazi `ffmpeg-full`, nije potrebno menjati PATH.
3. Ollama (za offline prevod): `brew install ollama`
4. Dupli klik na **`start.command`** (ako Mac blokira: desni klik → Open).

### Windows
1. Python 3.12: `winget install Python.Python.3.12` (ili sa python.org, uz „Add to PATH“)
2. FFmpeg: `winget install Gyan.FFmpeg` (može i `winget install ffmpeg`; to je ista „full“ verzija sa libass-om)
3. Ollama (za offline prevod): `winget install Ollama.Ollama`
4. Dupli klik na **`start.bat`**. Ako imaš NVIDIA karticu, instalira se PyTorch sa CUDA podrškom (~2,5 GB).

Prvo pokretanje pravi `.venv` i instalira pakete (nekoliko minuta). Posle toga program
se otvara za par sekundi na adresi **http://127.0.0.1:7860**, a browser se otvara sam.

### Prvo titlovanje preuzima modele (samo jednom)
| Model | Veličina | Kada |
|---|---|---|
| Whisper large-v3-turbo | ~1,6 GB | prvo prepoznavanje govora |
| TranslateGemma 12B (preko Ollame) | ~8 GB | prvi offline prevod (ili kada Google ne radi) |
| Qwen3-ASR 1.7B + ForcedAligner 0.6B | ~4,5 GB | kada izabereš Qwen |
| NVIDIA Parakeet TDT 0.6B v3 (int8) | ~670 MB | kada izabereš Parakeet |
| Whisper small (prepoznavanje jezika za Qwen/Parakeet) | ~460 MB | kada je jezik govora „Automatski“ |

Modeli se čuvaju u folderu `modeli/` (TranslateGemma čuva Ollama u svom folderu).

## 2. Rad u programu

1. **Novi video**: prevuci MP4/MOV bilo gde u prozor ili klikni **Projekti → Novi video** (radi i vertikalni 9:16).
2. Izaberi **jezik govora** (Automatski ili ručno) i **jezik titlova**. Ako izabereš drugi
   jezik, titlovi se automatski prevode.
3. Sačekaj prepoznavanje. Napredak se vidi preko videa.
4. **Titlovi (levi panel)**: radi kao na veed.io.
   - Klik na titl skače na to mesto u videu i otvara izmenu teksta. Reč koja se trenutno izgovara je narandžasta.
   - **Enter** deli titl na mestu kursora, a **Backspace** na početku titla ga spaja sa prethodnim.
     Esc poništava izmenu. Ako izbrišeš sav tekst, titl nestaje.
   - Iznad teksta je vreme početka i kraja, koje možeš direktno da prepraviš (npr. `00:03.40`).
   - **⋮** (ili desni klik) otvara meni: pusti titl, podeli na pola ili na glavi reprodukcije,
     spoji sa prethodnim ili sledećim, dodaj titl posle, obriši.
   - **+ Titl** dodaje novi titl na mestu glave reprodukcije, ako tu ima praznog mesta.
   - **Alati**: ukloni poštapalice (uh, um, hm…), pomeri sve titlove za X ms (kad kasne ili žure),
     latinica ⇄ ćirilica, kopiraj ceo tekst, vrati automatsku podelu.
   - Čim ručno podeliš ili pomeriš titl, podela postaje **ručna**: „Maks. reči/karaktera“ u Stilu više
     ništa ne menja, dok ne klikneš „Vrati automatsku podelu“ (vremena i tekst ostaju).
   - **⌘Z / Ctrl+Z** poništava, a **⇧⌘Z / Ctrl+Y** vraća poništeno (dugmad su i u zaglavlju).
   - Talasasto podvučene reči su one koje je AI prepoznao nesigurno.

   **Vremenska linija (dole)**: lenjir, titlovi i talasni oblik zvuka. Klik ili prevlačenje po praznom
   delu pomera glavu reprodukcije. **Prevuci titl** da ga pomeriš, a **ivice titla** da ga skratiš ili produžiš;
   susedni titlovi su granica. Dupli klik otvara izmenu teksta. Zoom se menja klizačem, sa −/+,
   „Ceo“ ili ⌘ + točkić miša. **Podeli** (ili taster **S**) deli titl na glavi reprodukcije, a pored je i brzina reprodukcije.

   - **Izbor više titlova**: ⌘ (Ctrl) + klik ili Shift + klik na titl, pa u traci iznad: **Spoji**,
     **Razdvoji** (po pravilima stila ili na pojedinačne reči) ili **Obriši** (taster Delete).
   - **↑ reč / reč ↓** (pojave se kad pređeš mišem preko titla) prebacuju prvu reč u titl iznad,
     odnosno poslednju reč u titl ispod. Vremena reči ostaju ista.

5. **Stil**: 14 preseta ili ručno podešavanje.
   - **Reels**: aktivna reč u boji, uvećana i „iskoči“
   - **Marker**: kutija u boji iza reči koja se izgovara
   - **Jedna reč**: reč po reč sa pop animacijom
   - **Senka reči**: naredne reči su zatamnjene (karaoke)
   - **Pisaća mašina**: reči se pojavljuju kako se izgovaraju
   - **Neon**: sjaj oko slova
   - **Pop linija**, **Klizanje**, **Bioskop**: animacija ulaska titla (pop, odozdo, pojavljivanje)
   - **Nagib**: nakrivljen titl sa kutijom iza reči
   - **Kutija**, **Dokumentarni**, **Sport**, **Moderno**

   **Uređivanje stila**: svaka boja ima polje za **#HEX** (npr. `#FF0055`). Klik na kvadratić boje otvara
   paletu, poslednje korišćene boje i sistemski birač („Više…“). Vrednosti pored klizača mogu da se upišu
   (strelice ↑/↓ menjaju vrednost, Shift za veći korak; prozirnost se upisuje u %).
   **Titl na videu se prevlači mišem** gore-dole i levo-desno, a na sredini se sam poravna.
   **+ Sačuvaj moj stil** čuva trenutni izgled kao tvoj preset („Moji stilovi“), dostupan u svim projektima.

   Sve se može podesiti i ručno: prikaz (aktivna reč / cela linija / reč po reč), ulazak linije,
   naredne reči (prikaži / zatamni / sakrij), pop i kutija aktivne reči, sjaj, nagib, font,
   veličina, pozicija (vertikalno i horizontalno), trajanje ulaza, jačina zatamnjenja, maks. reči i karaktera po titlu, boje, obrub, senka, pozadinska kutija,
   VELIKA SLOVA, bez interpunkcije i razmak slova.
6. **Prevod**: prevod na bilo koji ponuđeni jezik, prebacivanje Original/Prevod i
   pretvaranje srpskog teksta u latinicu ili ćirilicu.
7. **Izvezi** (gore desno): MP4 sa „zapečenim“ titlovima, SRT, ASS, VTT ili transkript (TXT).
   MP4 se čuva i u `projekti/<projekat>/izvoz/`.

Prečice: **Space** pusti/pauziraj, **← →** prethodni/sledeći titl, **S** podeli titl, **⌘Z / ⇧⌘Z** poništi/ponovi.

Projekti i novi video su u dugmetu **Projekti** gore levo (fioka se sama otvori kad nijedan projekat nije učitan).

Sve izmene se čuvaju same. Projekti su u folderu `projekti/` i možeš im se vratiti kasnije.

## 3. Podešavanja (⚙ gore desno)
- **Model za govor**:
  - Whisper `large-v3-turbo` (preporučeno) ili `large-v3` (najtačniji, sporiji).
    Jedini dobro radi srpski, hrvatski i bosanski.
  - **Qwen3-ASR 1.7B**: za strane jezike (30 jezika: engleski, nemački, francuski, španski, ruski,
    kineski, japanski, arapski, turski…). Tačno vreme svake reči daje Qwen3-ForcedAligner za 11 jezika
    (engleski, nemački, francuski, španski, italijanski, portugalski, ruski, kineski, japanski, korejski,
    kantonski); za ostale se vreme raspodeljuje unutar kratkih delova govora.
  - **NVIDIA Parakeet v3**: 25 evropskih jezika, radi na procesoru i vrlo je brz.
  - Ako izabrani model ne podržava jezik govora, program sam pređe na Whisper large-v3-turbo.
    Kada je jezik „Automatski“, jezik se prvo prepozna Whisper small modelom.
- **Uređaj**: Automatski bira NVIDIA GPU (CUDA), zatim Apple GPU (Metal), pa procesor.
  Ako GPU javi grešku (npr. fale cuBLAS/cuDNN), program sam pređe na procesor.
- **Prevodilac**: Google (online, besplatno) ili **TranslateGemma 12B** (offline, lokalno preko Ollame;
  na kartici sa 8 GB deo radi na procesoru, ~2 s po rečenici). Uz opciju *Rezerva*, kada Google ne
  odgovara, prevod se automatski radi sa TranslateGemma. Ollama se pokreće sama.
- **Srpsko pismo**: latinica ili ćirilica. Whisper i Google često vraćaju ćirilicu, pa se
  srpski tekst sam pretvara u izabrano pismo.
- **Kvalitet izvoza**: Standardni (`veryfast`) ili Najbolji (`slow`). U oba slučaja je CRF 18.

Podešavanja su u `podesavanja.json`.

## 4. Fontovi
U `fonts/` su OFL fontovi sa Google Fonts-a: Anton, Archivo Black, Big Shoulders Display,
Teko, Familjen Grotesk, Schibsted Grotesk, **Onest** i **Unbounded**. Samo Onest i Unbounded
imaju ćirilicu, i program upozori kada je tekst ćirilični, a font nema ćirilicu. Svi imaju
č ć š ž đ. Licence su u `fonts/licence/`.

Fontovi su pretvoreni u statične bold verzije sa imenima „TS …“, a za svaki je izmereno kako
ga libass crta (`fonts/fonts.json`), da bi pregled u browseru izgledao kao gotov MP4.
Ponovna izrada: `.venv/bin/python tools/build_fonts.py`.

## 5. Rešavanje problema
- **„FFmpeg nema libass“**: Mac `brew install ffmpeg-full`, Windows `winget install Gyan.FFmpeg`.
  Može i ručno: stavi `ffmpeg`/`ffprobe` u folder `bin/` ili postavi `TITLOVI_FFMPEG=/putanja/ffmpeg`.
- **Video se ne vidi u browseru** (HEVC/ProRes): program sam pravi lakši pregled `pregled.mp4`.
  Izvoz se uvek radi iz originala.
- **NVIDIA GPU na Windows-u**: za ubrzanje instaliraj CUDA 12 biblioteke:
  `.venv\Scripts\pip install nvidia-cublas-cu12 nvidia-cudnn-cu12==9.*`. Bez njih radi na procesoru.
- **Port 7860 je zauzet**: pokreni sa `TITLOVI_PORT=7861`.
- **Posle izmene requirements.txt na Windows-u**: obriši `.venv\.req-ok` i ponovo pokreni `start.bat`.

## 6. Testovi
Server mora da radi:
- `.venv/bin/python tools/test_e2e.py`: pravi probne videe (ffmpeg lavfi, i telefon sa
  rotacijom), ubacuje lažne reči sa č ć š ž đ i ćirilicom, renderuje sve modove i izvlači PNG
  frejmove u `test_izlaz/`.
- `.venv/bin/python tools/test_govor.py video.mp4 en`: pravo prepoznavanje + Google i TranslateGemma prevod.
- `tools/test_preview.py` (zahteva Playwright): poređenje pregleda u browseru i libass rendera
  na istom frejmu.
