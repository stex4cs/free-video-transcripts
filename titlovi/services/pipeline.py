"""Poslovi obrade (pokreću se kroz JobQueue): obrada videa, prevod, render.

Svaka funkcija vraća JobFn koji dobija JobContext (napredak + otkazivanje).
Funkcije ne zavise od Flask-a, pa ih SaaS worker (RQ/Celery) može pozvati direktno.
"""
from __future__ import annotations

from ..config import AppConfig
from ..core import media, render as render_mod, transcribe as tr, translate as tl
from ..core.fonts import load_fonts
from ..core.subtitles import build_ass
from ..core.translit import apply_script
from ..infra.jobs import JobContext
from .projects import ProjectService, export_filename


def _srb(words: list[dict], lang: str, script: str) -> list[dict]:
    if lang not in ("sr",):
        return words
    for w in words:
        w["w"] = apply_script(w["w"], script)
    return words


def process_job(svc: ProjectService, cfg: AppConfig, settings: dict, pid: str, *,
                language: str | None, target: str | None, model: str | None):
    """Pregled (ako treba) -> transkripcija -> prevod (ako je jezik titlova drugačiji)."""

    def run(ctx: JobContext):
        p = svc.get(pid)
        video = p.get("video")
        if not video:
            raise RuntimeError("Projekat nema video.")
        with svc.storage.workdir(pid) as wd:
            src = wd / video["file"]
            if not video.get("browser_playable", True) and not video.get("preview"):
                ctx.progress(0.01, "Pravim pregled za browser (video kodek nije H.264)…")
                media.make_proxy(src, wd / "pregled.mp4")
                svc.mutate(pid, lambda q: q["video"].__setitem__("preview", "pregled.mp4"))

            has_target = bool(target) and target != "same"
            hi = 0.82 if has_target else 1.0
            res = tr.transcribe(src, language=None if language in (None, "", "auto") else language,
                                model=model or settings["whisper_model"], device_pref=settings["device"],
                                models_dir=cfg.models_dir / "whisper", duration=video.get("duration") or 0,
                                progress=ctx.stage(0.03, hi), cancel=ctx.cancel)
        lang = res["language"]
        words = _srb(res["words"], lang, settings["script"])

        def save_tr(q: dict) -> None:
            q["tracks"]["original"] = {"lang": lang, "words": words, "device": res["device"],
                                       "model": res.get("model") or model or settings["whisper_model"]}
            q["detected_lang"] = lang
            q["source_lang"] = language or "auto"
            q["status"] = "ready"
            q["active_track"] = "original"

        svc.mutate(pid, save_tr)
        if not words:
            ctx.progress(1.0, "U videu nije pronađen govor.")
            return {"words": 0}

        if has_target and target != lang:
            _do_translate(ctx, svc, cfg, settings, pid, words, lang, target, settings["translator"], 0.82, 1.0)
        return {"words": len(words), "language": lang}

    return run


def _do_translate(ctx, svc, cfg, settings, pid, words, src, target, provider, lo, hi):
    result = tl.translate_words(words, src, target, provider=provider, auto_fallback=settings["auto_fallback"],
                                script=settings["script"], progress=ctx.stage(lo, hi), free_gpu=tr.unload_all)

    def save(q: dict) -> None:
        q["tracks"]["translation"] = {**result, "source_lang": src}
        q["target_lang"] = target
        q["active_track"] = "translation"

    svc.mutate(pid, save)
    if result["provider"] != provider:
        ctx.progress(hi, "Prevedeno offline (TranslateGemma), Google nije bio dostupan")
    return result


def translate_job(svc: ProjectService, cfg: AppConfig, settings: dict, pid: str, *, target: str, provider: str | None):
    def run(ctx: JobContext):
        p = svc.get(pid)
        orig = p["tracks"].get("original")
        if not orig or not orig.get("words"):
            raise RuntimeError("Prvo je potrebna transkripcija.")
        if target == orig["lang"]:
            svc.mutate(pid, lambda q: q.update(active_track="original", target_lang=None))
            return {"same": True}
        r = _do_translate(ctx, svc, cfg, settings, pid, orig["words"], orig["lang"], target,
                          provider or settings["translator"], 0.0, 1.0)
        return {"provider": r["provider"], "words": len(r["words"])}

    return run


def render_job(svc: ProjectService, cfg: AppConfig, settings: dict, pid: str, *, groups: list, style: dict,
               quality: str | None):
    def run(ctx: JobContext):
        p = svc.get(pid)
        v = p["video"]
        ass = build_ass(groups, style, v["width"], v["height"], load_fonts(cfg.fonts_dir))
        out_name = export_filename(p["name"], "mp4")
        with svc.storage.workdir(pid) as wd:
            render_mod.render(wd, v["file"], ass, f"izvoz/{out_name}", fonts_dir=cfg.fonts_dir,
                              quality=quality or settings["quality"], duration=v.get("duration") or 0,
                              progress=ctx.progress, cancel=ctx.cancel)
        svc.add_export(pid, out_name, "mp4")
        return {"file": out_name}

    return run
