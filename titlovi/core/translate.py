"""Prevod titlova po segmentima (rečenicama), besplatno.

- "google": deep-translator (bez ključa), više redova po zahtevu spojenih sa \\n,
  retry + pauza kada Google uspori zahteve.
- "gemma": Google TranslateGemma 12B lokalno preko Ollame (offline). Ollama se pokreće sama
  ako je instalirana, a model se preuzima pri prvom korišćenju (~8 GB).
Ako Google ne radi, automatski se prelazi na TranslateGemma.
"""
from __future__ import annotations

import logging
import os
import re
import time
from typing import Callable

from . import languages as L
from .translit import apply_script

log = logging.getLogger("titlovi.translate")
Progress = Callable[[float, str], None]

GOOGLE_CHUNK = 3800


class TranslateUnavailable(Exception):
    pass


# ---------------------------------------------------------------- Google
def _google_one(translator, text: str, retries: int = 4) -> str:
    delay = 2.0
    for attempt in range(retries):
        try:
            out = translator.translate(text)
            if out is None:
                raise RuntimeError("prazan odgovor")
            return out
        except Exception as e:  # noqa: BLE001
            msg = str(e).lower()
            if attempt == retries - 1:
                raise TranslateUnavailable(str(e)) from e
            if "429" in msg or "too many" in msg or "request" in msg:
                delay *= 2
            log.info("Google pokušaj %d nije uspeo (%s), čekam %.0fs", attempt + 1, e, delay)
            time.sleep(delay)
    raise TranslateUnavailable("Google ne odgovara")


GTX_URL = "https://translate.googleapis.com/translate_a/single"


def _gtx_one(text: str, src: str, tgt: str, retries: int = 4) -> str:
    """Googleov javni "gtx" endpoint (bez ključa). Rezerva kada deep-translator-ov /m endpoint
    vrati redirect/consent stranicu (deep-translator to prijavi kao TooManyRequests)."""
    import requests

    delay = 2.0
    for attempt in range(retries):
        try:
            r = requests.post(GTX_URL, params={"client": "gtx", "sl": src or "auto", "tl": tgt, "dt": "t"},
                              data={"q": text}, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 429:
                raise RuntimeError("429 too many requests")
            r.raise_for_status()
            return "".join(part[0] for part in r.json()[0] if part and part[0])
        except Exception as e:  # noqa: BLE001
            if attempt == retries - 1:
                raise TranslateUnavailable(str(e)) from e
            delay *= 2 if "429" in str(e) else 1
            log.info("Google (gtx) pokušaj %d nije uspeo (%s), čekam %.0fs", attempt + 1, e, delay)
            time.sleep(delay)
    raise TranslateUnavailable("Google ne odgovara")


def google_translate(texts: list[str], src: str, tgt: str, progress: Progress) -> list[str]:
    from deep_translator import GoogleTranslator

    g_src, g_tgt = (L.GOOGLE.get(src, "auto") if src else "auto"), L.GOOGLE.get(tgt, tgt)
    tr = GoogleTranslator(source=g_src, target=g_tgt)
    use_gtx = False

    def one(text: str) -> str:
        nonlocal use_gtx
        if not use_gtx:
            try:
                return _google_one(tr, text, retries=1)
            except TranslateUnavailable as e:
                log.info("deep-translator ne radi (%s) — koristim Google gtx endpoint", e)
                use_gtx = True
        return _gtx_one(text, g_src, g_tgt)

    # pakovanje u blokove do ~3800 karaktera, redovi spojeni sa \n
    chunks: list[list[int]] = [[]]
    size = 0
    for i, t in enumerate(texts):
        if size + len(t) + 1 > GOOGLE_CHUNK and chunks[-1]:
            chunks.append([])
            size = 0
        chunks[-1].append(i)
        size += len(t) + 1
    out = [""] * len(texts)
    for ci, idx in enumerate(chunks):
        block = [texts[i].replace("\n", " ") for i in idx]
        res = one("\n".join(block))
        lines = [x.strip() for x in res.split("\n")]
        if len(lines) != len(block):
            lines = [x for x in lines if x]
        if len(lines) != len(block):
            # broj redova se ne poklapa -> red po red
            lines = [one(b) if b.strip() else "" for b in block]
        for i, line in zip(idx, lines):
            out[i] = line
        progress((ci + 1) / len(chunks), f"Google prevod {ci + 1}/{len(chunks)}")
        if ci + 1 < len(chunks):
            time.sleep(0.4)
    return out


# ---------------------------------------------------------------- TranslateGemma (Ollama)
OLLAMA_URL = os.environ.get("TITLOVI_OLLAMA", "http://127.0.0.1:11434")
GEMMA_MODEL = "translategemma:12b"
GEMMA_PROMPT = ("You are a professional {sl} ({sc}) to {tl} ({tc}) translator. Your goal is to accurately convey "
                "the meaning and nuances of the original {sl} text while adhering to {tl} grammar, vocabulary, and "
                "cultural sensitivities. Produce only the {tl} translation, without any additional explanations or "
                "commentary. Please translate the following {sl} text into {tl}:\n\n\n{text}")
_QUOTES = "\"'„“”«»"


def _ollama_exe() -> str | None:
    import shutil

    cands = [shutil.which("ollama") or ""]
    if os.name == "nt":
        cands.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"))
    else:
        cands += ["/usr/local/bin/ollama", "/opt/homebrew/bin/ollama",
                  "/Applications/Ollama.app/Contents/Resources/ollama"]
    return next((c for c in cands if c and os.path.exists(c)), None)


def _ollama_up(timeout: float = 2.0) -> bool:
    import requests

    try:
        return requests.get(f"{OLLAMA_URL}/api/version", timeout=timeout).ok
    except Exception:  # noqa: BLE001
        return False


def ollama_status() -> dict:
    up = _ollama_up()
    return {"installed": up or bool(_ollama_exe()), "running": up}


def _ensure_ollama(model: str, progress: Progress) -> None:
    import json as _json
    import subprocess

    import requests

    if not _ollama_up():
        exe = _ollama_exe()
        if not exe:
            raise TranslateUnavailable("Ollama nije instalirana (winget install Ollama.Ollama ili ollama.com)")
        progress(0.0, "Pokrećem Ollamu")
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x08000000 if os.name == "nt" else 0)
        for _ in range(40):
            if _ollama_up():
                break
            time.sleep(0.5)
        else:
            raise TranslateUnavailable("Ollama se ne pokreće")
    tags = requests.get(f"{OLLAMA_URL}/api/tags", timeout=10).json().get("models", [])
    if any(model in (t.get("name"), t.get("model")) for t in tags):
        return
    progress(0.0, f"Preuzimam {model} (~8 GB, samo prvi put)")
    with requests.post(f"{OLLAMA_URL}/api/pull", json={"model": model, "stream": True}, stream=True,
                       timeout=None) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            ev = _json.loads(line)
            if ev.get("error"):
                raise TranslateUnavailable(ev["error"])
            if ev.get("total"):
                frac = ev.get("completed", 0) / ev["total"]
                progress(frac * 0.99, f"Preuzimam {model} — {int(frac * 100)}%")


def _gemma_code(code: str, script: str) -> str:
    if code == "sr":
        return "sr-Cyrl" if script == "cyrillic" else "sr-Latn"
    return {"zh": "zh-Hans", "no": "nb"}.get(code, code)


def gemma_translate(texts: list[str], src: str, tgt: str, model: str, script: str, progress: Progress,
                    free_gpu: Callable[[], None] | None = None) -> list[str]:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    import requests

    if src not in L.ENGLISH or tgt not in L.ENGLISH:
        raise TranslateUnavailable(f"TranslateGemma ne podržava {L.name(src)} → {L.name(tgt)}")
    _ensure_ollama(model, progress)
    if free_gpu:
        free_gpu()  # model za govor više nije potreban, oslobodi VRAM za prevod
    fmt = dict(sl=L.ENGLISH[src], sc=_gemma_code(src, script), tl=L.ENGLISH[tgt], tc=_gemma_code(tgt, script))

    def one(text: str) -> str:
        if not text.strip():
            return ""
        last: Exception | None = None
        for attempt in range(3):
            try:
                r = requests.post(f"{OLLAMA_URL}/api/chat", timeout=300, json={
                    "model": model, "stream": False, "keep_alive": "5m",
                    "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 400},
                    "messages": [{"role": "user", "content": GEMMA_PROMPT.format(text=text.strip(), **fmt)}]})
                r.raise_for_status()
                out = (r.json().get("message") or {}).get("content", "")
                out = re.sub(r"\s+", " ", out).strip().strip(_QUOTES).strip()
                if out:
                    return out
            except Exception as e:  # noqa: BLE001
                last = e
            time.sleep(1 + attempt)
        raise TranslateUnavailable(f"TranslateGemma ne odgovara: {last}")

    out = [""] * len(texts)
    done = 0
    progress(0.0, f"Prevodim lokalno ({model})")
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(one, t): i for i, t in enumerate(texts)}
        for f in as_completed(futs):
            out[futs[f]] = f.result()
            done += 1
            progress(done / len(texts), f"TranslateGemma {done}/{len(texts)}")
    return out


# ---------------------------------------------------------------- zajedničko
def segments_from_words(words: list[dict]) -> list[dict]:
    """Grupiše reči po Whisper segmentu (seg) u rečenice."""
    segs: list[dict] = []
    for i, w in enumerate(words):
        if not segs or segs[-1]["seg"] != w.get("seg"):
            segs.append({"seg": w.get("seg"), "s": w["s"], "e": w["e"], "words": []})
        segs[-1]["words"].append(i)
        segs[-1]["e"] = w["e"]
    for sg in segs:
        sg["text"] = " ".join(words[i]["w"] for i in sg["words"])
    return segs


def split_words(text: str, lang: str) -> list[str]:
    text = text.strip()
    if lang in L.NO_SPACES and " " not in text:
        # kineski/japanski: delovi od po 2 znaka da animacija reč-po-reč radi
        return [text[i:i + 2] for i in range(0, len(text), 2)]
    return [w for w in re.split(r"\s+", text) if w]


def distribute(text: str, s: float, e: float, seg: int, lang: str) -> list[dict]:
    """Vreme segmenta raspodeljuje na reči proporcionalno dužini reči."""
    ws = split_words(text, lang)
    if not ws:
        return []
    weights = [len(w) + 1 for w in ws]
    total = sum(weights)
    dur = max(0.05, e - s)
    out, t = [], s
    for w, wt in zip(ws, weights):
        d = dur * wt / total
        out.append({"w": w, "s": round(t, 3), "e": round(t + d, 3), "seg": seg})
        t += d
    out[-1]["e"] = round(e, 3)
    return out


def translate_words(words: list[dict], src: str, tgt: str, *, provider: str, auto_fallback: bool,
                    script: str, progress: Progress, free_gpu: Callable[[], None] | None = None) -> dict:
    segs = segments_from_words(words)
    texts = [s["text"] for s in segs]
    used = provider
    if not texts:
        return {"lang": tgt, "provider": used, "words": []}

    def gemma() -> list[str]:
        try:
            return gemma_translate(texts, src, tgt, GEMMA_MODEL, script, progress, free_gpu)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"TranslateGemma prevod nije uspeo: {e}") from e

    if provider == "google":
        try:
            result = google_translate(texts, src, tgt, progress)
        except Exception as e:  # noqa: BLE001
            if not auto_fallback:
                raise RuntimeError(f"Google prevod nije uspeo: {e}") from e
            log.warning("Google nije dostupan (%s) — prelazim na TranslateGemma", e)
            progress(0.0, "Google ne radi — prevodim offline (TranslateGemma)")
            result, used = gemma(), "gemma"
    else:
        result, used = gemma(), "gemma"

    if tgt == "sr":
        result = [apply_script(t, script) for t in result]
    out_words: list[dict] = []
    for sg, text in zip(segs, result):
        out_words += distribute(text, sg["s"], sg["e"], sg["seg"], tgt)
    return {"lang": tgt, "provider": used, "words": out_words}
