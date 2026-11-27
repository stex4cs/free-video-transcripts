"""Prevod titlova po segmentima (rečenicama), besplatno.

- "google": deep-translator (bez ključa), više redova po zahtevu spojenih sa \\n,
  retry + pauza kada Google uspori zahteve.
- "offline": NLLB-200 distilled 600M u CTranslate2 formatu (radi bez interneta).
Ako Google ne radi, automatski se prelazi na offline.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from pathlib import Path
from typing import Callable

from . import languages as L
from .translit import apply_script, lat_to_cyr

log = logging.getLogger("titlovi.translate")
Progress = Callable[[float, str], None]

NLLB_REPO = "JustFrederik/nllb-200-distilled-600M-ct2-int8"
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


# ---------------------------------------------------------------- NLLB offline
class _Nllb:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.translator = None
        self.sp = None

    def load(self, models_dir: Path, progress: Progress):
        with self.lock:
            if self.translator is not None:
                return
            import ctranslate2
            import sentencepiece as spm
            from huggingface_hub import snapshot_download

            target = models_dir / "nllb-200-600M-ct2-int8"
            if not (target / "model.bin").exists():
                progress(0.0, "Preuzimam offline model za prevod (~620 MB, samo prvi put)")
                snapshot_download(NLLB_REPO, local_dir=str(target),
                                  allow_patterns=["*.bin", "*.json", "*.txt", "*.model"])
            self.sp = spm.SentencePieceProcessor(model_file=str(target / "sentencepiece.bpe.model"))
            dev = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            self.translator = ctranslate2.Translator(str(target), device=dev, compute_type="int8" if dev == "cpu" else "int8_float16")


_nllb = _Nllb()


def nllb_translate(texts: list[str], src: str, tgt: str, models_dir: Path, progress: Progress) -> list[str]:
    if src not in L.NLLB or tgt not in L.NLLB:
        raise RuntimeError(f"Offline prevod ne podržava {L.name(src)} → {L.name(tgt)}")
    _nllb.load(models_dir, progress)
    s_code, t_code = L.NLLB[src], L.NLLB[tgt]
    # NLLB je učen na pojedinačnim rečenicama; duži unos zna da izostavi rečenicu
    sent: list[str] = []
    owner: list[int] = []
    for i, t in enumerate(texts):
        parts = [x for x in re.split(r"(?<=[.!?…])\s+", t.strip()) if x] or [""]
        sent += parts
        owner += [i] * len(parts)
    flat = _nllb_batch(sent, src, s_code, t_code, progress)
    out = [""] * len(texts)
    for i, tr_text in zip(owner, flat):
        out[i] = (out[i] + " " + tr_text).strip()
    return out


def _nllb_batch(texts: list[str], src: str, s_code: str, t_code: str, progress: Progress) -> list[str]:
    out: list[str] = []
    batch = 16
    for b in range(0, len(texts), batch):
        part = texts[b:b + batch]
        if src == "sr":  # NLLB je učen na srpskoj ćirilici
            part = [lat_to_cyr(t) for t in part]
        tokens = [[s_code] + _nllb.sp.encode(t, out_type=str) + ["</s>"] for t in part]
        res = _nllb.translator.translate_batch(tokens, target_prefix=[[t_code]] * len(part),
                                               beam_size=4, max_decoding_length=256, repetition_penalty=1.1)
        for r in res:
            toks = [t for t in r.hypotheses[0] if t not in (t_code, "</s>")]
            out.append(_nllb.sp.decode(toks).strip())
        progress(min(1.0, (b + batch) / len(texts)), f"Offline prevod {min(len(texts), b + batch)}/{len(texts)}")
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
                    script: str, models_dir: Path, progress: Progress) -> dict:
    segs = segments_from_words(words)
    texts = [s["text"] for s in segs]
    used = provider
    if not texts:
        return {"lang": tgt, "provider": used, "words": []}
    if provider == "google":
        try:
            result = google_translate(texts, src, tgt, progress)
        except Exception as e:  # noqa: BLE001
            if not auto_fallback:
                raise RuntimeError(f"Google prevod nije uspeo: {e}") from e
            log.warning("Google nije dostupan (%s) — prelazim na offline", e)
            progress(0.0, "Google ne radi — prelazim na offline prevod")
            used = "offline"
            result = nllb_translate(texts, src, tgt, models_dir, progress)
    else:
        result = nllb_translate(texts, src, tgt, models_dir, progress)

    if tgt == "sr":
        result = [apply_script(t, script) for t in result]
    out_words: list[dict] = []
    for sg, text in zip(segs, result):
        out_words += distribute(text, sg["s"], sg["e"], sg["seg"], tgt)
    return {"lang": tgt, "provider": used, "words": out_words}
