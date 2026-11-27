"""REST API v1. Tanki sloj: validacija ulaza -> servis/posao -> JSON."""
from __future__ import annotations

from flask import Blueprint, Response, current_app, jsonify, request, send_file

from ..core import languages as L
from ..core.fonts import load_fonts
from ..core.media import find_ffmpeg
from ..core.subtitles import DEFAULT_STYLE, build_ass, build_srt, build_txt, build_vtt
from ..core.transcribe import MODELS
from ..infra.auth import current_workspace
from ..services import pipeline
from ..services.projects import NotFound, ProjectService, export_filename

api = Blueprint("api", __name__, url_prefix="/api/v1")


# ------------------------------------------------------------ pomoćno
def ext():
    return current_app.extensions["titlovi"]


def svc() -> ProjectService:
    ws = current_workspace()
    return ProjectService(ext()["storage_for"](ws), ws)


def settings() -> dict:
    return ext()["settings"].get()


def body() -> dict:
    return request.get_json(silent=True) or {}


def err(msg: str, code: int = 400):
    return jsonify({"error": msg}), code


@api.errorhandler(NotFound)
def _nf(_e):
    return err("Projekat ne postoji.", 404)


@api.errorhandler(ValueError)
def _ve(e):
    return err(str(e), 400)


@api.errorhandler(PermissionError)
def _pe(e):
    return err(str(e), 401)


def submit(kind: str, pid: str | None, fn):
    q = ext()["jobs"]
    busy = q.active_for(current_workspace(), pid) if pid else []
    if busy:
        return jsonify({"error": "Projekat se već obrađuje.", "job": busy[0].public()}), 409
    job = q.submit(kind, current_workspace(), pid, fn)
    return jsonify({"job": job.public()}), 202


def _groups_style(data: dict) -> tuple[list, dict]:
    groups = data.get("groups")
    if not isinstance(groups, list):
        raise ValueError("Nedostaju grupe titlova.")
    clean = []
    for g in groups:
        try:
            words = [{"w": str(w["w"]), "s": float(w["s"]), "e": float(w["e"])} for w in g["words"]]
            clean.append({"s": float(g["s"]), "e": float(g["e"]), "words": words})
        except Exception as e:  # noqa: BLE001
            raise ValueError("Neispravna grupa titlova.") from e
    return clean, {**DEFAULT_STYLE, **(data.get("style") or {})}


# ------------------------------------------------------------ sistem
@api.get("/health")
def health():
    ff = find_ffmpeg()
    from ..core.translate import ollama_status

    return jsonify({"ok": True, "ffmpeg": {"ok": ff.ok, "version": ff.version, "error": ff.error},
                    "ollama": ollama_status(),
                    "mode": current_app.config["TITLOVI"].mode})


@api.get("/meta")
def meta():
    return jsonify({"languages": L.LANGUAGES, "models": MODELS, "fonts": load_fonts(current_app.config["TITLOVI"].fonts_dir),
                    "default_style": DEFAULT_STYLE})


@api.get("/settings")
def get_settings():
    return jsonify(settings())


@api.put("/settings")
def put_settings():
    return jsonify(ext()["settings"].update(body()))


# ------------------------------------------------------------ projekti
@api.get("/projects")
def list_projects():
    return jsonify({"projects": svc().list()})


@api.post("/projects")
def create_project():
    d = body()
    p = svc().create(d.get("name", ""), d.get("source_lang", "auto"), d.get("target_lang"), d.get("style"))
    return jsonify(p), 201


@api.get("/projects/<pid>")
def get_project(pid):
    p = svc().get(pid)
    jobs = ext()["jobs"].active_for(current_workspace(), pid)
    return jsonify({**p, "active_jobs": [j.public() for j in jobs]})


@api.patch("/projects/<pid>")
def patch_project(pid):
    p = svc().patch(pid, body())
    return jsonify({"ok": True, "updated": p["updated"]})


@api.delete("/projects/<pid>")
def delete_project(pid):
    if ext()["jobs"].active_for(current_workspace(), pid):
        return err("Projekat se trenutno obrađuje.", 409)
    svc().delete(pid)
    return jsonify({"ok": True})


@api.put("/projects/<pid>/video")
def upload_video(pid):
    cfg = current_app.config["TITLOVI"]
    name = request.headers.get("X-Filename", "video.mp4")
    from urllib.parse import unquote

    p = svc().save_video(pid, request.stream, unquote(name), int(cfg.max_upload_gb * 1024 ** 3))
    return jsonify(p)


@api.get("/projects/<pid>/media")
def project_media(pid):
    s = svc()
    p = s.get(pid)
    v = p.get("video") or {}
    name = v.get("preview") or v.get("file")
    if not name or not s.storage.exists(pid, name):
        return err("Nema videa.", 404)
    return send_file(s.storage.local_path(pid, name), conditional=True, max_age=0)


@api.get("/projects/<pid>/waveform")
def project_waveform(pid):
    from ..core.media import waveform

    s = svc()
    p = s.get(pid)
    v = p.get("video") or {}
    if not v.get("file"):
        return jsonify({"rate": 50, "peaks": []})
    cached = s.storage.read_json(pid, "waveform.json")
    if cached and cached.get("file") == v["file"]:
        return jsonify(cached)
    data = {"file": v["file"], "rate": 50, "peaks": waveform(s.storage.local_path(pid, v["file"]), 50)}
    s.storage.write_json(pid, "waveform.json", data)
    return jsonify(data)


@api.post("/projects/<pid>/process")
def process(pid):
    d = body()
    s = svc()
    s.get(pid)
    target = d.get("target") or None
    s.mutate(pid, lambda q: q.update(source_lang=d.get("language") or "auto",
                                     target_lang=None if target in (None, "same") else target))
    fn = pipeline.process_job(s, current_app.config["TITLOVI"], settings(), pid,
                              language=d.get("language"), target=target, model=d.get("model"))
    return submit("process", pid, fn)


@api.post("/projects/<pid>/translate")
def translate(pid):
    d = body()
    target = d.get("target")
    if target not in L.NAMES:
        raise ValueError("Izaberi jezik prevoda.")
    provider = d.get("provider")
    if provider not in (None, "google", "gemma"):
        raise ValueError("Nepoznat prevodilac.")
    fn = pipeline.translate_job(svc(), current_app.config["TITLOVI"], settings(), pid, target=target, provider=provider)
    return submit("translate", pid, fn)


@api.post("/projects/<pid>/render")
def render(pid):
    d = body()
    groups, style = _groups_style(d)
    s = svc()
    if not s.get(pid).get("video"):
        raise ValueError("Projekat nema video.")
    s.patch(pid, {"style": d.get("style") or {}})
    fn = pipeline.render_job(s, current_app.config["TITLOVI"], settings(), pid, groups=groups, style=style,
                             quality=d.get("quality"))
    return submit("render", pid, fn)


@api.post("/projects/<pid>/export/<fmt>")
def export_text(pid, fmt):
    if fmt not in ("srt", "ass", "vtt", "txt"):
        return err("Format mora biti srt, ass, vtt ili txt.", 404)
    s = svc()
    p = s.get(pid)
    groups, style = _groups_style(body())
    if fmt == "srt":
        text = build_srt(groups)
    elif fmt == "vtt":
        text = build_vtt(groups)
    elif fmt == "txt":
        text = build_txt(groups)
    else:
        v = p["video"]
        text = build_ass(groups, style, v["width"], v["height"], load_fonts(current_app.config["TITLOVI"].fonts_dir))
    fname = export_filename(p["name"], fmt)
    return Response(("﻿" if fmt in ("srt", "txt") else "") + text, mimetype="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@api.get("/projects/<pid>/exports/<name>")
def download_export(pid, name):
    s = svc()
    s.get(pid)
    rel = f"izvoz/{name}"
    if not s.storage.exists(pid, rel):
        return err("Fajl ne postoji.", 404)
    return send_file(s.storage.local_path(pid, rel), as_attachment=request.args.get("dl") == "1",
                     download_name=name, conditional=True)


# ------------------------------------------------------------ poslovi
@api.get("/jobs/<job_id>")
def get_job(job_id):
    j = ext()["jobs"].get(job_id)
    if not j or j.workspace != current_workspace():
        return err("Posao ne postoji.", 404)
    return jsonify(j.public())


@api.post("/jobs/<job_id>/cancel")
def cancel_job(job_id):
    j = ext()["jobs"].get(job_id)
    if not j or j.workspace != current_workspace():
        return err("Posao ne postoji.", 404)
    return jsonify({"ok": ext()["jobs"].cancel(job_id)})
