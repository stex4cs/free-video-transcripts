"""Srpska transliteracija ćirilica <-> latinica (sa lj, nj, dž)."""
from __future__ import annotations

import re

_C2L = {
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Ђ": "Đ", "Е": "E", "Ж": "Ž", "З": "Z", "И": "I",
    "Ј": "J", "К": "K", "Л": "L", "Љ": "Lj", "М": "M", "Н": "N", "Њ": "Nj", "О": "O", "П": "P", "Р": "R",
    "С": "S", "Т": "T", "Ћ": "Ć", "У": "U", "Ф": "F", "Х": "H", "Ц": "C", "Ч": "Č", "Џ": "Dž", "Ш": "Š",
}
_C2L.update({k.lower(): v.lower() for k, v in list(_C2L.items())})
_L2C_DI = {"lj": "љ", "nj": "њ", "dž": "џ", "dž": "џ"}
_L2C = {v.lower(): k.lower() for k, v in _C2L.items() if len(v) == 1}
# reči gde "nj"/"dž" nisu jedno slovo: (početak reči, pozicija digrafa u njemu)
_EXCEPT = [("nadž", 2), ("podž", 2), ("odž", 1), ("injek", 1), ("konjug", 2), ("konjunk", 2), ("tanjug", 2)]
_EXCEPT_RE = re.compile(r"(?i)\b(" + "|".join(e for e, _ in _EXCEPT) + ")")
_EXCEPT_OFF = {e: o for e, o in _EXCEPT}

_CYR = re.compile(r"[Ѐ-ӿ]")
_LAT = re.compile(r"[A-Za-zČĆŠŽĐčćšžđ]")


def is_cyrillic(text: str) -> bool:
    c, l = len(_CYR.findall(text)), len(_LAT.findall(text))
    return c > 0 and c >= l


def cyr_to_lat(text: str) -> str:
    out = []
    for i, ch in enumerate(text):
        t = _C2L.get(ch)
        if t is None:
            out.append(ch)
            continue
        if len(t) == 2 and ch.isupper():
            nxt = text[i + 1] if i + 1 < len(text) else ""
            prv = text[i - 1] if i > 0 else ""
            # ЉУБАВ -> LJUBAV, Љубав -> Ljubav
            if (nxt and nxt.isupper()) or (prv.isupper() and not nxt.isalpha()):
                t = t.upper()
        out.append(t)
    return "".join(out)


def _match_case(src: str, dst: str) -> str:
    if src.isupper():
        return dst.upper()
    if src[:1].isupper():
        return dst[:1].upper() + dst[1:]
    return dst


def lat_to_cyr(text: str) -> str:
    protect = {m.start() + _EXCEPT_OFF[m.group(1).lower()] for m in _EXCEPT_RE.finditer(text)}
    out = []
    i, n = 0, len(text)
    while i < n:
        two = text[i:i + 2]
        if two.lower() in _L2C_DI and i not in protect:
            out.append(_match_case(two, _L2C_DI[two.lower()]))
            i += 2
            continue
        ch = text[i]
        c = _L2C.get(ch.lower())
        out.append((c.upper() if ch.isupper() else c) if c else ch)
        i += 1
    return "".join(out)


def apply_script(text: str, script: str) -> str:
    """script: 'latin' | 'cyrillic'."""
    if script == "cyrillic":
        return text if is_cyrillic(text) else lat_to_cyr(text)
    return cyr_to_lat(text) if _CYR.search(text) else text
