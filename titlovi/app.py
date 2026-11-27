"""Flask app factory. Ovde se sklapaju implementacije (storage, jobs, settings)."""
from __future__ import annotations

import logging

from flask import Flask, send_from_directory

from .api.routes import api
from .config import AppConfig, SettingsStore
from .infra.jobs import ThreadJobQueue
from .infra.storage import LocalStorage


def create_app(cfg: AppConfig | None = None) -> Flask:
    cfg = cfg or AppConfig.from_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg.projects_dir.mkdir(parents=True, exist_ok=True)
    cfg.models_dir.mkdir(parents=True, exist_ok=True)

    app = Flask(__name__, static_folder=None)
    app.config["TITLOVI"] = cfg
    app.config["MAX_CONTENT_LENGTH"] = None
    app.config["JSON_AS_ASCII"] = False
    app.json.ensure_ascii = False

    local = LocalStorage(cfg.projects_dir)
    # Lokalno: jedan workspace = folder projekti/. SaaS: storage po workspace-u (npr. S3 prefiks).
    storage_for = (lambda ws: local) if cfg.mode == "local" else (lambda ws: LocalStorage(cfg.projects_dir / ws))

    app.extensions["titlovi"] = {
        "storage_for": storage_for,
        "jobs": ThreadJobQueue(cfg.job_workers),
        "settings": SettingsStore(cfg.settings_file),
    }
    app.register_blueprint(api)

    @app.get("/")
    def index():
        resp = send_from_directory(cfg.static_dir, "index.html")
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/ui/<path:name>")
    def ui(name):
        return send_from_directory(cfg.static_dir / "ui", name, max_age=86400)

    @app.get("/fonts/<name>")
    def fonts(name):
        return send_from_directory(cfg.fonts_dir, name, max_age=86400)

    return app
