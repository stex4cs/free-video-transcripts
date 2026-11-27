"""Transkripcija sa vremenom za svaku reč, lokalno.

Whisper (faster-whisper) je podrazumevan i jedini dobro radi srpski/hrvatski/bosanski.
Qwen3-ASR i NVIDIA Parakeet (asr_engines.py) su dodatni modeli za strane jezike; ako
jezik ne podržavaju, automatski se prelazi na Whisper large-v3-turbo.
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Callable

log = logging.getLogger("titlovi.transcribe")

WHISPER_MODELS = ["large-v3-turbo", "large-v3"]
EXTRA_MODELS = ["qwen3-asr-1.7b", "parakeet-v3"]
MODELS = WHISPER_MODELS + EXTRA_MODELS
_cache: dict[tuple, object] = {}
_lock = threading.Lock()

Progress = Callable[[float, str], None]


from .asr_engines import Cancelled  # noqa: E402  (isti izuzetak za sve modele)


def unload_all() -> None:
    """Oslobađa memoriju (i GPU) svih modela za govor — npr. pre lokalnog prevoda."""
    from . import asr_engines

    with _lock:
        _cache.clear()
    asr_engines.unload()


def _load(model: str, device: str, compute: str, root: Path):
    from faster_whisper import WhisperModel

    key = (model, device, compute)
    with _lock:
        if key not in _cache:
            _cache.clear()  # jedan model u memoriji
            from . import asr_engines

            asr_engines.unload()
            _cache[key] = WhisperModel(model, device=device, compute_type=compute,
                                       download_root=str(root), cpu_threads=max(1, (os.cpu_count() or 4) - 1))
        return _cache[key]


def _cuda_available() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _mps_available() -> bool:
    import platform

    return platform.system() == "Darwin" and platform.machine() == "arm64"


def transcribe(media: Path, *, language: str | None, model: str, device_pref: str, models_dir: Path,
               duration: float, progress: Progress, cancel: threading.Event | None = None) -> dict:
    """Vraća {"language", "device", "words": [{w,s,e,p,seg}]}.

    CUDA greške (fale cuBLAS/cuDNN) često izlaze tek tokom transcribe, pa se ceo
    prolaz hvata i ponavlja na sledećem uređaju (CUDA -> MPS -> CPU int8).
    """
    if model in EXTRA_MODELS:
        from . import asr_engines as X

        try:
            if model == "parakeet-v3":
                res = X.transcribe_parakeet(media, language=language, models_dir=models_dir.parent,
                                            progress=progress, cancel=cancel)
            else:
                res = X.transcribe_qwen(media, language=language, model=model, device_pref=device_pref,
                                        models_dir=models_dir.parent, progress=progress, cancel=cancel)
            return {**res, "model": model}
        except X.UnsupportedLanguage as e:
            from .languages import name

            progress(0.0, f"{model} ne podržava jezik {name(e.lang)} — koristim Whisper large-v3-turbo")
            language, model = e.lang, "large-v3-turbo"

    attempts = []
    if device_pref in ("auto", "cuda") and _cuda_available():
        attempts.append(("cuda", "float16"))
    if device_pref in ("auto", "mps") and _mps_available():
        attempts.append(("mps", "float16"))   # Apple Silicon GPU (eksperimentalno u ctranslate2, ~3x brže)
    attempts.append(("cpu", "int8"))

    last_err: Exception | None = None
    for device, compute in attempts:
        try:
            progress(0.0, f"Učitavam model {model} ({device}) — prvi put se preuzima")
            m = _load(model, device, compute, models_dir)
            return {**_run(m, media, language, duration, progress, cancel, device), "model": model}
        except Cancelled:
            raise
        except Exception as e:  # noqa: BLE001
            last_err = e
            log.warning("Transkripcija na %s nije uspela: %s", device, e)
            with _lock:
                _cache.clear()
            if device != "cpu":
                progress(0.0, f"{device.upper()} nije uspeo, prelazim na procesor (CPU)")
    raise RuntimeError(f"Transkripcija nije uspela: {last_err}")


def _run(m, media: Path, language, duration, progress: Progress, cancel, device) -> dict:
    segments, info = m.transcribe(
        str(media),
        language=language or None,
        word_timestamps=True,
        vad_filter=True,
        condition_on_previous_text=False,
        beam_size=5,
    )
    lang = info.language
    progress(0.02, f"Prepoznajem govor ({lang})")
    words = []
    total = duration or info.duration or 1
    for si, seg in enumerate(segments):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        for w in seg.words or []:
            text = w.word.strip()
            if not text:
                continue
            words.append({"w": text, "s": round(w.start, 3), "e": round(max(w.end, w.start + 0.05), 3),
                          "p": round(w.probability, 3), "seg": si})
        progress(min(0.99, seg.end / total), f"Prepoznajem govor — {int(seg.end)}s / {int(total)}s")
    return {"language": lang, "device": device, "words": words}
