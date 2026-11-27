"""ASS i SRT iz gotovih grupa (grupe pravi isključivo frontend, da pregled = render).

Grupa: {"s": float, "e": float, "words": [{"w": str, "s": float, "e": float}]}
Tekst u grupama je već konačan (VELIKA SLOVA / bez interpunkcije primenjeno u JS-u).

Pravila (ista u JS pregledu — vidi frameState()/renderOverlay() u index.html):
  - reč k je aktivna od (k == 0 ? g.s : w_k.s) do (k == poslednja ? g.e : w_{k+1}.s)
  - mod "karaoke": cela linija, aktivna reč u boji (+ uvećanje / kutija iza reči / pop),
                   naredne reči: prikaži | zatamni | sakrij (pisaća mašina)
  - mod "static":  cela linija od g.s do g.e
  - mod "word":    samo aktivna reč, sa "pop" animacijom
  - ulazak linije (fade | slide | pop) traje ENTRANCE_MS od početka grupe; svi prelazi su
    linearni, pa event koji počne usred ulaska kreće od međuvrednosti (isto računa JS).
"""
from __future__ import annotations

import math

DEFAULT_STYLE = {
    "font": "anton", "mode": "karaoke", "size": 7.0, "posY": 70.0,
    "maxWords": 4, "maxChars": 22,
    "color": "#FFFFFF", "activeColor": "#FFD400", "activeScale": 110,
    "outline": 10.0, "outlineColor": "#000000",
    "shadow": 0.0, "shadowColor": "#000000", "shadowOpacity": 0.6,
    "box": False, "boxColor": "#000000", "boxOpacity": 0.75, "boxPad": 22.0,
    "uppercase": True, "noPunct": False, "spacing": 0.0,
    # efekti
    "entrance": "none",          # none | fade | slide | pop  (ulazak linije)
    "upcoming": "show",          # show | dim | hide          (naredne reči u karaoke modu)
    "activePop": False,          # aktivna reč "iskoči" kada počne
    "activeBox": False,          # kutija iza aktivne reči (marker)
    "activeBoxColor": "#FFD60A", "activeBoxOpacity": 1.0, "activeBoxPad": 14.0,
    "glow": 0.0,                 # zamućen obrub = sjaj (% veličine fonta)
    "rotate": 0.0,               # nagib u stepenima (pozitivno = suprotno od kazaljke)
    "posX": 50.0,                # horizontalna pozicija centra titla (% širine)
    "entranceMs": 180,           # trajanje ulaska linije
    "dimOpacity": 0.35,          # vidljivost zatamnjenih narednih reči
}
ENTRANCE_MS = 180
SLIDE = 0.35            # klizanje: početni pomeraj = SLIDE * Fontsize (odozdo)
LINE_POP_FROM = 0.75    # pop linije: početna skala
ACTIVE_POP_MS = 120
ACTIVE_POP_FROM = 0.80  # pop aktivne reči: početna skala (× activeScale)
DIM_OPACITY = 0.35      # zatamnjene naredne reči
POP = {"from": 80, "peak": 112, "t1": 80, "t2": 150}  # mod "reč po reč"


def ass_color(hex_color: str, opacity: float = 1.0) -> str:
    h = (hex_color or "#FFFFFF").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{_a(opacity)}{b}{g}{r}".upper()


def _a(opacity: float) -> str:
    return f"{max(0, min(255, round(255 * (1 - float(opacity))))):02X}"


def ass_time(t: float) -> str:
    cs = max(0, int(math.floor(t * 100 + 1e-6)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def srt_time(t: float) -> str:
    ms = max(0, int(round(t * 1000)))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def word_spans(g: dict) -> list[tuple[float, float]]:
    ws = g["words"]
    out = []
    for k, w in enumerate(ws):
        a = g["s"] if k == 0 else w["s"]
        b = g["e"] if k == len(ws) - 1 else ws[k + 1]["s"]
        out.append((a, max(a + 0.01, b)))
    return out


def _num(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def build_ass(groups: list[dict], style: dict, width: int, height: int, fonts: dict) -> str:
    st = {**DEFAULT_STYLE, **(style or {})}
    font = fonts.get(st["font"]) or next(iter(fonts.values()))
    F = round(float(st["size"]) / 100 * height, 2)
    box = bool(st["box"])
    text_c, act_c = ass_color(st["color"]), ass_color(st["activeColor"])
    if box:
        # BorderStyle 4 (libass): JEDNA kutija oko celog titla u BackColour; Outline = unutrašnji razmak,
        # sam obrub je potpuno providan. (BorderStyle 3 pravi kutiju po delu teksta -> šavovi.)
        border_style, outline = 4, round(float(st["boxPad"]) / 100 * F, 2)
        outline_c, shadow = "&HFF000000", 0
        back_c = ass_color(st["boxColor"], st["boxOpacity"])
        base_3a, base_4a = "FF", None          # \4a se ne dira (to je kutija)
    else:
        border_style, outline = 1, round(float(st["outline"]) / 100 * F, 2)
        outline_c, shadow = ass_color(st["outlineColor"]), round(float(st["shadow"]) / 100 * F, 2)
        back_c = ass_color(st["shadowColor"], st["shadowOpacity"])
        base_3a, base_4a = "00", _a(st["shadowOpacity"])
    spacing = round(float(st["spacing"]) / 100 * F, 2)
    margin = round(width * 0.05)
    x, y = round(float(st["posX"]) / 100 * width), round(float(st["posY"]) / 100 * height)
    mode = st["mode"]
    karaoke = mode == "karaoke"
    hl = bool(st["activeBox"]) and mode != "static"
    act_scale = 100 if hl else int(st["activeScale"])  # libass dvostruko skalira BS3 kutiju -> bez uvećanja
    hl_pad = round(float(st["activeBoxPad"]) / 100 * F, 2)
    hl_3a = _a(st["activeBoxOpacity"])
    glow = round(float(st["glow"]) / 100 * F, 2) if not box and outline > 0 else 0
    rot = float(st["rotate"] or 0)

    head = [
        "[Script Info]", "; Titlovi Studio", "ScriptType: v4.00+",
        f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 0", "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: None", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Default,{font['family']},{F},{text_c},{text_c},{outline_c},{back_c},0,0,0,0,100,100,{spacing},0,"
        f"{border_style},{outline},{shadow},2,{margin},{margin},0,1",
        # nevidljiv tekst, samo kutija iza aktivne reči (BorderStyle 3 po delu teksta)
        f"Style: Marker,{font['family']},{F},&HFF000000,&HFF000000,{ass_color(st['activeBoxColor'])},&HFF000000,"
        f"0,0,0,0,100,100,{spacing},0,3,{hl_pad},0,2,{margin},{margin},0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    ev: list[str] = []

    for g in groups:
        ws = [w for w in g.get("words", []) if str(w.get("w", "")).strip()]
        if not ws:
            continue
        g = {**g, "words": ws}
        words = [esc(str(w["w"])) for w in ws]
        if mode == "static":
            events = [(g["s"], g["e"], -1)]
        else:
            events = [(a, b, k) for k, (a, b) in enumerate(word_spans(g))]
        for a, b, k in events:
            if ass_time(b) <= ass_time(a):
                continue
            dur_ms = max(10, round((b - a) * 1000))
            off = (a - g["s"]) * 1000
            ent = st["entrance"] if mode != "word" else "none"
            ent_ms = max(20.0, float(st["entranceMs"]))
            rem = ent_ms - off
            animating = ent != "none" and rem > 0
            p0 = (off / ent_ms) if animating else 1.0
            rem_i = max(1, round(rem))

            # ---- tagovi cele linije
            line = []
            if ent == "slide" and animating:
                line.append(f"\\move({x},{_num(y + SLIDE * F * (1 - p0))},{x},{y},0,{rem_i})")
            else:
                line.append(f"\\pos({x},{y})")
            if ent == "fade" and animating:
                line.append(f"\\fade({round(255 * (1 - p0))},0,0,0,{rem_i},{dur_ms + 1000},{dur_ms + 1000})")
            if rot:
                line.append(f"\\frz{_num(rot)}")

            def scale_tags(s: float, active: bool, tau_pop: bool) -> str:
                if ent == "pop" and animating:
                    f0 = LINE_POP_FROM + (1 - LINE_POP_FROM) * p0
                    return f"\\fscx{_num(s * f0)}\\fscy{_num(s * f0)}\\t(0,{rem_i},\\fscx{_num(s)}\\fscy{_num(s)})"
                if active and tau_pop:
                    return (f"\\fscx{_num(s * ACTIVE_POP_FROM)}\\fscy{_num(s * ACTIVE_POP_FROM)}"
                            f"\\t(0,{ACTIVE_POP_MS},\\fscx{_num(s)}\\fscy{_num(s)})")
                return f"\\fscx{_num(s)}\\fscy{_num(s)}"

            def runs(marker: bool) -> str:
                if mode == "word":
                    anim = (f"\\fscx{POP['from']}\\fscy{POP['from']}\\t(0,{POP['t1']},\\fscx{POP['peak']}\\fscy{POP['peak']})"
                            f"\\t({POP['t1']},{POP['t2']},\\fscx100\\fscy100)")
                    tag = f"\\3a&H{hl_3a}&" if marker else ""
                    return f"{{{anim}{tag}}}{words[k]}"
                parts = []
                for j, w in enumerate(words):
                    active = karaoke and j == k
                    s = act_scale if active else 100
                    tags = [scale_tags(s, active, bool(st["activePop"]) and not hl)]
                    if marker:
                        tags.append(f"\\3a&H{hl_3a if active else 'FF'}&")
                    else:
                        tags.append(f"\\1c{act_c if active else text_c}")
                        if hl and not box and outline > 0:
                            # reč u kutiji (marker) bez obruba, ostale reči sa obrubom
                            tags.append("\\bord0" if active else f"\\bord{_num(outline)}")
                        if karaoke and j > k and st["upcoming"] in ("dim", "hide"):
                            op = 0.0 if st["upcoming"] == "hide" else float(st["dimOpacity"])
                            tags.append(f"\\1a&H{_a(op)}&\\3a&H{_a(op) if base_3a == '00' else 'FF'}&")
                            if base_4a is not None:
                                tags.append(f"\\4a&H{_a(op * float(st['shadowOpacity']))}&")
                        else:
                            tags.append(f"\\1a&H00&\\3a&H{base_3a}&" + (f"\\4a&H{base_4a}&" if base_4a is not None else ""))
                    if j:
                        # razmak u veličini linije (kao u CSS-u, gde je razmak van <span>-a reči)
                        sp = [scale_tags(100, False, False)] + (["\\3a&HFF&"] if marker else [])
                        parts.append("{" + "".join(sp) + "} ")
                    parts.append("{" + "".join(tags) + "}" + w)
                return "".join(parts)

            text_line = "".join(line) + (f"\\blur{_num(glow)}" if glow else "")
            if hl and (k >= 0):
                ev.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Marker,,0,0,0,,{{{''.join(line)}}}{runs(True)}")
            ev.append(f"Dialogue: 1,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{{{text_line}}}{runs(False)}")
    return "\n".join(head + ev) + "\n"


def build_vtt(groups: list[dict]) -> str:
    out = ["WEBVTT", ""]
    for g in groups:
        text = " ".join(str(w["w"]) for w in g.get("words", []) if str(w.get("w", "")).strip())
        if text:
            out.append(f"{srt_time(g['s']).replace(',', '.')} --> {srt_time(g['e']).replace(',', '.')}\n{text}\n")
    return "\n".join(out)


def build_txt(groups: list[dict]) -> str:
    """Čist transkript: titlovi spojeni u pasuse, novi red posle kraja rečenice."""
    out, line = [], []
    for g in groups:
        text = " ".join(str(w["w"]) for w in g.get("words", []) if str(w.get("w", "")).strip())
        if not text:
            continue
        line.append(text)
        if text.rstrip().endswith((".", "!", "?", "…")):
            out.append(" ".join(line))
            line = []
    if line:
        out.append(" ".join(line))
    return "\n".join(out) + "\n"


def build_srt(groups: list[dict]) -> str:
    out = []
    n = 0
    for g in groups:
        text = " ".join(str(w["w"]) for w in g.get("words", []) if str(w.get("w", "")).strip())
        if not text:
            continue
        n += 1
        out.append(f"{n}\n{srt_time(g['s'])} --> {srt_time(g['e'])}\n{text}\n")
    return "\n".join(out)
