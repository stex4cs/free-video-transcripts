"""Priprema fontova za Titlovi Studio.

1. Preuzme OFL fontove sa Google Fonts GitHub-a (fonts/izvor/).
2. Variable fontove pretvori u statične instance zadate težine (fontTools instancer)
   i svim fontovima da jedinstveno ime porodice ("TS ..."), da libass uvek pogodi
   pravi fajl i ne meša ga sa sistemski instaliranim fontom.
3. Proveri da font ima č ć š ž đ (obavezno) i ćirilicu (informativno).
4. Izmeri kako libass zaista crta font: renderuje "HHH" kroz ffmpeg/libass i uporedi
   visinu slova H sa cap-height iz fonta. Rezultat (odnos veličine, baseline, visina
   reda) ide u fonts/fonts.json, i tako ga koristi CSS pregled.

Pokretanje:  .venv/bin/python tools/build_fonts.py   (ili --skip-download)
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fontTools.ttLib import TTFont  # noqa: E402
from fontTools.varLib import instancer  # noqa: E402

from titlovi.core.media import find_ffmpeg  # noqa: E402

FONTS = ROOT / "fonts"
SRC = FONTS / "izvor"
RAW = "https://raw.githubusercontent.com/google/fonts/main/ofl/{dir}/{file}"

# key, ime u UI, folder, fajl, težina za instancu (None = statičan font)
SPEC = [
    ("anton", "Anton", "anton", "Anton-Regular.ttf", None),
    ("archivo-black", "Archivo Black", "archivoblack", "ArchivoBlack-Regular.ttf", None),
    ("big-shoulders", "Big Shoulders Display", "bigshouldersdisplay", "BigShouldersDisplay[wght].ttf", 800),
    ("teko", "Teko", "teko", "Teko[wght].ttf", 600),
    ("familjen", "Familjen Grotesk", "familjengrotesk", "FamiljenGrotesk[wght].ttf", 700),
    ("schibsted", "Schibsted Grotesk", "schibstedgrotesk", "SchibstedGrotesk[wght].ttf", 800),
    ("onest", "Onest", "onest", "Onest[wght].ttf", 700),
    ("unbounded", "Unbounded", "unbounded", "Unbounded[wght].ttf", 700),
]
LATIN_REQUIRED = "čćšžđČĆŠŽĐ"
CYRILLIC_TEST = "АБВГДЂЕЖЗИЈКЛЉМНЊОПРСТЋУФХЦЧЏШабвгдђежзијклљмнњопрстћуфхцчџш"

UI_FONT = ("instrumentsans", "InstrumentSans[wdth,wght].ttf")


def download(dirname: str, filename: str, dest: Path) -> None:
    if dest.exists():
        return
    url = RAW.format(dir=dirname, file=urllib.request.quote(filename))
    print("  preuzimam", url)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as r:
        dest.write_bytes(r.read())


def set_family(font: TTFont, family: str) -> None:
    """Jedinstveno ime porodice, stil 'Regular' (libass ne sme da dodaje bold)."""
    ps = family.replace(" ", "") + "-Regular"
    name = font["name"]
    for rec in list(name.names):
        if rec.nameID in (1, 2, 3, 4, 6, 16, 17, 21, 22, 25):
            name.removeNames(nameID=rec.nameID)
    for nid, val in ((1, family), (2, "Regular"), (3, ps), (4, family), (6, ps)):
        name.setName(val, nid, 3, 1, 0x409)
        name.setName(val, nid, 1, 0, 0)
    os2 = font["OS/2"]
    os2.fsSelection = (os2.fsSelection & ~0b100001) | 0b1000000  # skini bold/italic, postavi REGULAR
    font["head"].macStyle &= ~0b11
    for tag in ("STAT", "fvar", "gvar", "avar", "HVAR", "MVAR"):
        if tag in font:
            del font[tag]


def build_static(spec) -> tuple[Path, dict]:
    key, label, dirname, filename, weight = spec
    src = SRC / filename
    font = TTFont(src)
    if weight is not None and "fvar" in font:
        font = instancer.instantiateVariableFont(font, {"wght": weight}, updateFontNames=False)
    family = f"TS {label}"
    set_family(font, family)
    out = FONTS / f"TS-{key}.ttf"
    font.save(out)

    font = TTFont(out)
    cmap = font.getBestCmap()
    missing = [c for c in LATIN_REQUIRED if ord(c) not in cmap]
    if missing:
        raise SystemExit(f"{label}: nedostaju slova {''.join(missing)}")
    cyr = all(ord(c) in cmap for c in CYRILLIC_TEST)
    upm = font["head"].unitsPerEm
    gs = font.getGlyphSet()
    from fontTools.pens.boundsPen import BoundsPen

    pen = BoundsPen(gs)
    gs[cmap[ord("H")]].draw(pen)
    cap = pen.bounds[3] / upm
    return out, {
        "key": key,
        "label": label,
        "family": family,
        "file": out.name,
        "weight": weight or font["OS/2"].usWeightClass,
        "cyrillic": cyr,
        "cap": round(cap, 5),
    }


def render_gray(ffmpeg: str, ass_text: str, w: int, h: int) -> list[bytes]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()
        (tmp / "t.ass").write_text(ass_text, encoding="utf-8")
        import os

        fontsdir = os.path.relpath(FONTS.resolve(), tmp)
        cmd = [ffmpeg, "-v", "error", "-f", "lavfi", "-i", f"color=black:s={w}x{h}:d=1",
               "-vf", f"subtitles=t.ass:fontsdir={fontsdir}", "-frames:v", "1",
               "-f", "rawvideo", "-pix_fmt", "gray", "-"]
        data = subprocess.run(cmd, cwd=tmp, capture_output=True, check=True).stdout
    return [data[i * w:(i + 1) * w] for i in range(h)]


def ink_rows(rows: list[bytes], thr: int = 128) -> list[int]:
    return [y for y, r in enumerate(rows) if max(r) >= thr]


def measure(ffmpeg: str, family: str, cap: float) -> dict:
    W, H, F, Y = 2400, 1400, 200, 1000

    def ass(text: str) -> str:
        return (
            "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: D,%s,%d,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,0,0,0,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            "Dialogue: 0,0:00:00.00,0:00:05.00,D,,0,0,0,,{\\pos(%d,%d)}%s\n"
        ) % (W, H, family, F, W // 2, Y, text)

    one = ink_rows(render_gray(ffmpeg, ass("HHH"), W, H))
    if not one:
        raise SystemExit(f"libass nije nacrtao {family} — proveri fontsdir")
    fallback = ink_rows(render_gray(ffmpeg, ass("HHH").replace(family, "NePostojiFont XYZ"), W, H))
    if fallback == one:
        raise SystemExit(f"libass nije učitao {family} (crta rezervni font) — proveri fontsdir")
    top, bottom = one[0], one[-1] + 1
    cap_px = bottom - top
    two = ink_rows(render_gray(ffmpeg, ass("HHH\\NHHH"), W, H))
    # dva bloka: nađi prekid
    gaps = [b for a, b in zip(two, two[1:]) if b - a > 1]
    first_bottom = two[two.index(gaps[0]) - 1] + 1
    line_h = (two[-1] + 1) - first_bottom
    return {
        "size_ratio": round(cap_px / (F * cap), 5),   # CSS font-size = Fontsize * size_ratio
        "descent": round((Y - bottom) / F, 5),        # baseline je ovoliko * Fontsize iznad \pos y
        "line_height": round(line_h / F, 5),          # razmak baseline-ova (u Fontsize jedinicama)
    }


def main() -> None:
    skip = "--skip-download" in sys.argv
    if not skip:
        for _, _, d, f, _ in SPEC:
            download(d, f, SRC / f)
        download(UI_FONT[0], UI_FONT[1], ROOT / "static" / "ui" / "InstrumentSans.ttf")
        download(UI_FONT[0], "OFL.txt", ROOT / "static" / "ui" / "OFL-InstrumentSans.txt")
        for _, label, d, _, _ in SPEC:
            download(d, "OFL.txt", FONTS / "licence" / f"OFL-{label.replace(' ', '')}.txt")
    ff = find_ffmpeg()
    if not ff.ok:
        raise SystemExit("Nema ffmpeg-a sa libass podrškom: " + ff.error)
    out = {}
    for spec in SPEC:
        path, info = build_static(spec)
        info.update(measure(ff.ffmpeg, info["family"], info["cap"]))
        out[info["key"]] = info
        print(f"  {info['label']:24} ćirilica={'da' if info['cyrillic'] else 'ne':2}  "
              f"ratio={info['size_ratio']}  descent={info['descent']}  line={info['line_height']}")
    (FONTS / "fonts.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Sačuvano:", FONTS / "fonts.json")


if __name__ == "__main__":
    main()
