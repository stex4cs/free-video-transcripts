"""Dodatni modeli za prepoznavanje govora, pored Whisper-a.

- Qwen3-ASR (Alibaba, Apache 2.0): 30 jezika. Vreme po reči daje Qwen3-ForcedAligner,
  ali samo za 11 jezika; za ostale se vreme raspodeljuje unutar kratkih delova govora.
- NVIDIA Parakeet TDT 0.6B v3 (CC-BY 4.0) preko onnx-asr: 25 evropskih jezika,
  vrlo brz, vreme po reči dolazi direktno iz modela. Radi na procesoru (ONNX Runtime).

Oba modela ne podržavaju srpski/hrvatski/bosanski kao poseban jezik, pa ih dispečer u
transcribe.py za te jezike prebacuje na Whisper.
"""
from __future__ import annotations

import logging
import re
import subprocess
import threading
from pathlib import Path
from typing import Callable

import numpy as np

from .media import CREATE_NO_WINDOW, find_ffmpeg

log = logging.getLogger("titlovi.asr")
Progress = Callable[[float, str], None]
SR = 16000

QWEN_REPOS = {"qwen3-asr-1.7b": "Qwen/Qwen3-ASR-1.7B"}
QWEN_ALIGNER = "Qwen/Qwen3-ForcedAligner-0.6B"
QWEN_LANGS = {
    "zh": "Chinese", "en": "English", "ar": "Arabic", "de": "German", "fr": "French", "es": "Spanish",
    "pt": "Portuguese", "id": "Indonesian", "it": "Italian", "ko": "Korean", "ru": "Russian", "th": "Thai",
    "vi": "Vietnamese", "ja": "Japanese", "tr": "Turkish", "hi": "Hindi", "ms": "Malay", "nl": "Dutch",
    "sv": "Swedish", "da": "Danish", "fi": "Finnish", "pl": "Polish", "cs": "Czech", "fa": "Persian",
    "el": "Greek", "hu": "Hungarian", "mk": "Macedonian", "ro": "Romanian", "yue": "Cantonese", "fil": "Filipino",
}
QWEN_NAME_TO_ISO = {v.lower(): k for k, v in QWEN_LANGS.items()}
ALIGNER_LANGS = {"zh", "en", "yue", "fr", "de", "it", "ja", "ko", "pt", "ru", "es"}

PARAKEET_MODEL = "nemo-parakeet-tdt-0.6b-v3"
PARAKEET_LANGS = {"bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr", "de", "el", "hu", "it", "lv", "lt", "mt",
                  "pl", "pt", "ro", "sk", "sl", "es", "sv", "ru", "uk"}

NO_SPACE_LANGS = {"zh", "ja", "yue", "th"}

_lock = threading.Lock()
_loaded: dict[str, object] = {}


class Cancelled(Exception):
    pass


# ---------------------------------------------------------------- zajedničko
def unload() -> None:
    with _lock:
        if not _loaded:
            return
        _loaded.clear()
    try:
        import gc

        import torch

        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001
        pass


def load_audio(media: Path) -> np.ndarray:
    ff = find_ffmpeg()
    if not ff.ffmpeg:
        raise RuntimeError(ff.error or "FFmpeg nije pronađen.")
    r = subprocess.run([ff.ffmpeg, "-v", "error", "-i", str(media), "-map", "0:a:0?", "-ac", "1", "-ar", str(SR),
                        "-f", "s16le", "-"], capture_output=True, creationflags=CREATE_NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError("Čitanje zvuka nije uspelo: " + r.stderr.decode("utf-8", "replace")[-300:])
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def speech_chunks(audio: np.ndarray, max_s: float, gap_s: float = 0.6) -> list[tuple[int, int]]:
    """Delovi govora (Silero VAD iz faster-whisper-a) spojeni u komade do `max_s` sekundi."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    opts = VadOptions(min_silence_duration_ms=300, speech_pad_ms=200, max_speech_duration_s=max_s)
    spans = [(s["start"], s["end"]) for s in get_speech_timestamps(audio, opts)]
    chunks: list[list[int]] = []
    for s, e in spans:
        if chunks and (s - chunks[-1][1]) <= gap_s * SR and (e - chunks[-1][0]) <= max_s * SR:
            chunks[-1][1] = e
        else:
            chunks.append([s, e])
    return [(max(0, s), min(len(audio), e)) for s, e in chunks if e - s > 0.2 * SR]


def resegment(words: list[dict], max_words: int = 18, max_gap: float = 0.8) -> list[dict]:
    """Deli reči na rečenice (seg) po interpunkciji i pauzama, kao Whisper segmenti.
    Prevod ide po segmentima, pa kraći segmenti daju tačnije vreme prevoda."""
    seg, count = 0, 0
    for i, w in enumerate(words):
        if i > 0:
            prev = words[i - 1]
            if (re.search(r"[.!?…。！？]$", prev["w"]) or w["s"] - prev["e"] > max_gap or count >= max_words
                    or (count >= 10 and re.search(r"[,;:，、]$", prev["w"]))):
                seg += 1
                count = 0
        w["seg"] = seg
        count += 1
    return words


def _spread(text: str, s: float, e: float, lang: str) -> list[dict]:
    """Kada model ne daje vreme po reči: raspodela po dužini reči unutar dela govora."""
    text = text.strip()
    if not text:
        return []
    if lang in NO_SPACE_LANGS and " " not in text:
        parts = [text[i:i + 2] for i in range(0, len(text), 2)]
    else:
        parts = text.split()
    weights = [len(p) + 1 for p in parts]
    total, dur, t, out = sum(weights), max(0.05, e - s), s, []
    for p, wt in zip(parts, weights):
        d = dur * wt / total
        out.append({"w": p, "s": round(t, 3), "e": round(t + d, 3), "p": 1.0})
        t += d
    return out


def detect_language(audio: np.ndarray, models_dir: Path, progress: Progress) -> str:
    """Brzo prepoznavanje jezika Whisper "small" modelom na procesoru (prvih ~30 s govora)."""
    from faster_whisper import WhisperModel

    progress(0.0, "Prepoznajem jezik (Whisper small)")
    with _lock:
        m = _loaded.get("lid")
        if m is None:
            m = _loaded["lid"] = WhisperModel("small", device="cpu", compute_type="int8",
                                              download_root=str(models_dir / "whisper"))
    chunks = speech_chunks(audio, 30)
    sample = np.concatenate([audio[s:e] for s, e in chunks])[: 30 * SR] if chunks else audio[: 30 * SR]
    lang, prob, _ = m.detect_language(sample)
    log.info("Jezik: %s (%.2f)", lang, prob)
    return lang


# ---------------------------------------------------------------- Qwen3-ASR
def _torch_device(device_pref: str):
    import torch

    if device_pref in ("auto", "cuda") and torch.cuda.is_available():
        dt = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        return "cuda:0", dt, "cuda"
    if device_pref in ("auto", "mps") and torch.backends.mps.is_available():
        return "mps", torch.float16, "mps"
    return "cpu", torch.float32, "cpu"


def _qwen(model: str, device_pref: str, models_dir: Path, with_aligner: bool, progress: Progress):
    from huggingface_hub import snapshot_download
    from qwen_asr import Qwen3ASRModel

    dev, dtype, dev_name = _torch_device(device_pref)
    key = f"qwen:{model}:{dev}:{with_aligner}"
    with _lock:
        if key in _loaded:
            return _loaded[key], dev_name
    unload()
    progress(0.0, f"Učitavam {model} ({dev_name}) — prvi put se preuzima")
    root = models_dir / "qwen"
    path = snapshot_download(QWEN_REPOS[model], local_dir=str(root / QWEN_REPOS[model].split("/")[1]))
    kw = dict(dtype=dtype, device_map=dev, max_inference_batch_size=4, max_new_tokens=512)
    if with_aligner:
        apath = snapshot_download(QWEN_ALIGNER, local_dir=str(root / QWEN_ALIGNER.split("/")[1]))
        kw.update(forced_aligner=apath, forced_aligner_kwargs=dict(dtype=dtype, device_map=dev))
    m = Qwen3ASRModel.from_pretrained(path, **kw)
    with _lock:
        _loaded[key] = m
    return m, dev_name


def _item(x, *names):
    for n in names:
        v = getattr(x, n, None) if not isinstance(x, dict) else x.get(n)
        if v is not None:
            return v
    return None


def transcribe_qwen(media: Path, *, language: str | None, model: str, device_pref: str, models_dir: Path,
                    progress: Progress, cancel: threading.Event | None) -> dict:
    audio = load_audio(media)
    lang = language or detect_language(audio, models_dir, progress)
    if lang not in QWEN_LANGS:
        raise UnsupportedLanguage(lang)
    aligned = lang in ALIGNER_LANGS
    m, dev_name = _qwen(model, device_pref, models_dir, aligned, progress)
    # bez alignera vreme se raspodeljuje unutar komada, pa su komadi kraći
    chunks = speech_chunks(audio, 30 if aligned else 8)
    words: list[dict] = []
    batch = 4
    for b in range(0, len(chunks), batch):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        part = chunks[b:b + batch]
        res = m.transcribe(audio=[(audio[s:e], SR) for s, e in part], language=[QWEN_LANGS[lang]] * len(part),
                           return_time_stamps=aligned)
        for (s, e), r in zip(part, res):
            off = s / SR
            stamps = getattr(r, "time_stamps", None) if aligned else None
            if stamps:
                items = stamps[0] if stamps and isinstance(stamps[0], (list, tuple)) else stamps
                items = getattr(items, "items", items)
                cw: list[dict] = []
                for it in items:
                    t = str(_item(it, "text", "word") or "").strip()
                    st, en = _item(it, "start_time", "start"), _item(it, "end_time", "end")
                    if not t or st is None or en is None:
                        continue
                    st, en = float(st) + off, float(en) + off
                    cw.append({"w": t, "s": round(st, 3), "e": round(max(en, st + 0.05), 3), "p": 1.0})
                words += _restore_punct(cw, r.text or "")
            else:
                words += _spread(r.text or "", off, e / SR, lang)
        done = min(len(chunks), b + batch)
        progress(min(0.99, done / max(1, len(chunks))), f"Prepoznajem govor (Qwen) — {done}/{len(chunks)}")
    return {"language": lang, "device": dev_name, "words": resegment(words)}


def _restore_punct(words: list[dict], text: str) -> list[dict]:
    """Aligner vraća reči bez interpunkcije; vraćamo je iz teksta (zbog prikaza i podele na rečenice)."""
    pos = 0
    for w in words:
        # znakovi unutar reči su dozvoljeni: aligner od "2-1" pravi "21", od "don't" "dont"
        pat = r"[^\w\s]*".join(map(re.escape, w["w"]))
        m = re.compile(pat, re.IGNORECASE).search(text, pos)
        if not m or m.start() - pos > 40:
            continue
        i, j = m.start(), m.end()
        k = i
        while k > pos and not text[k - 1].isspace() and not text[k - 1].isalnum():
            k -= 1
        while j < len(text) and not text[j].isspace() and not text[j].isalnum():
            j += 1
        w["w"], pos = text[k:j], j
    return words


# ---------------------------------------------------------------- Parakeet
def _parakeet(models_dir: Path, progress: Progress):
    import onnx_asr

    with _lock:
        if "parakeet" in _loaded:
            return _loaded["parakeet"]
    unload()
    progress(0.0, "Učitavam NVIDIA Parakeet v3 — prvi put se preuzima (~670 MB)")
    path = models_dir / "parakeet-tdt-0.6b-v3-int8"
    m = onnx_asr.load_model(PARAKEET_MODEL, path=str(path), quantization="int8",
                            providers=["CPUExecutionProvider"]).with_timestamps()
    with _lock:
        _loaded["parakeet"] = m
    return m


def _tokens_to_words(tokens: list[str], stamps: list[float], end: float) -> list[dict]:
    """Parakeet tokeni (SentencePiece, nova reč počinje razmakom) -> reči sa vremenom."""
    words: list[dict] = []
    space = True  # token samo "▁" (npr. ispred broja) najavljuje novu reč
    for i, (tok, t) in enumerate(zip(tokens, stamps)):
        piece = tok.replace("▁", " ")
        if not piece.strip():
            space = space or bool(piece)
            continue
        nxt = stamps[i + 1] if i + 1 < len(stamps) else end
        tail = min(float(nxt), float(t) + 0.4)  # kraj tokena: do sledećeg, ali bez duge pauze
        if space or piece.startswith(" ") or not words:
            words.append({"w": piece.strip(), "s": float(t), "e": tail, "p": 1.0})
        else:
            words[-1]["w"] += piece.strip()
            words[-1]["e"] = tail
        space = piece.endswith(" ")
    for w in words:
        w["e"] = max(w["e"], w["s"] + 0.05)
    return words


def transcribe_parakeet(media: Path, *, language: str | None, models_dir: Path, progress: Progress,
                        cancel: threading.Event | None) -> dict:
    audio = load_audio(media)
    lang = language or detect_language(audio, models_dir, progress)
    if lang not in PARAKEET_LANGS:
        raise UnsupportedLanguage(lang)
    m = _parakeet(models_dir, progress)
    chunks = speech_chunks(audio, 20)
    words: list[dict] = []
    batch = 8
    for b in range(0, len(chunks), batch):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        part = chunks[b:b + batch]
        res = m.recognize([audio[s:e] for s, e in part], sample_rate=SR)
        for (s, e), r in zip(part, res):
            off = s / SR
            ws = _tokens_to_words(list(r.tokens or []), list(r.timestamps or []), (e - s) / SR)
            for w in ws:
                words.append({"w": w["w"], "s": round(w["s"] + off, 3), "e": round(w["e"] + off, 3), "p": 1.0})
        done = min(len(chunks), b + batch)
        progress(min(0.99, done / max(1, len(chunks))), f"Prepoznajem govor (Parakeet) — {done}/{len(chunks)}")
    return {"language": lang, "device": "cpu", "words": resegment(words)}


class UnsupportedLanguage(Exception):
    def __init__(self, lang: str) -> None:
        super().__init__(lang)
        self.lang = lang
