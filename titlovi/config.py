"""Konfiguracija aplikacije i korisnička podešavanja.

AppConfig = kako je aplikacija postavljena (putanje, režim rada) — iz env promenljivih.
SettingsStore = korisnička podešavanja (model, prevodilac, pismo, kvalitet).
Lokalno su u podesavanja.json; u SaaS režimu bi bila po workspace-u u bazi.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class AppConfig:
    mode: str = "local"                      # "local" | "server" (SaaS)
    host: str = "127.0.0.1"
    port: int = 7860
    root: Path = ROOT
    projects_dir: Path = ROOT / "projekti"
    fonts_dir: Path = ROOT / "fonts"
    models_dir: Path = ROOT / "modeli"
    static_dir: Path = ROOT / "static"
    settings_file: Path = ROOT / "podesavanja.json"
    max_upload_gb: float = 20.0
    job_workers: int = 1                     # jedan težak posao u isto vreme (RAM/GPU)
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "AppConfig":
        c = cls()
        c.mode = os.environ.get("TITLOVI_MODE", c.mode)
        c.host = os.environ.get("TITLOVI_HOST", c.host)
        c.port = int(os.environ.get("TITLOVI_PORT", c.port))
        for attr, env in (("projects_dir", "TITLOVI_PROJECTS_DIR"), ("models_dir", "TITLOVI_MODELS_DIR"),
                          ("settings_file", "TITLOVI_SETTINGS")):
            if os.environ.get(env):
                setattr(c, attr, Path(os.environ[env]))
        c.job_workers = int(os.environ.get("TITLOVI_JOB_WORKERS", c.job_workers))
        return c


DEFAULT_SETTINGS = {
    "whisper_model": "large-v3-turbo",   # large-v3-turbo | large-v3 | qwen3-asr-1.7b | parakeet-v3
    "device": "auto",                    # auto | cpu | cuda | mps
    "translator": "google",              # google | gemma (TranslateGemma 12B, offline preko Ollame)
    "auto_fallback": True,               # Google ne radi -> TranslateGemma
    "script": "latin",                   # latin | cyrillic (za srpski)
    "quality": "standard",               # standard (veryfast) | best (slow)
    "custom_presets": [],                # [{"id", "name", "style"}] — "Moji stilovi"
}
CHOICES = {
    "whisper_model": {"large-v3-turbo", "large-v3", "qwen3-asr-1.7b", "parakeet-v3"},
    "device": {"auto", "cpu", "cuda", "mps"},
    "translator": {"google", "gemma"},
    "script": {"latin", "cyrillic"},
    "quality": {"standard", "best"},
}


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def get(self) -> dict:
        with self._lock:
            data = {}
            if self.path.exists():
                try:
                    data = json.loads(self.path.read_text(encoding="utf-8"))
                except Exception:
                    data = {}
            return {**DEFAULT_SETTINGS, **{k: v for k, v in data.items()
                                           if k in DEFAULT_SETTINGS and (k not in CHOICES or v in CHOICES[k])}}

    def update(self, patch: dict) -> dict:
        cur = self.get()
        for k, v in (patch or {}).items():
            if k not in DEFAULT_SETTINGS:
                continue
            if k in CHOICES and v not in CHOICES[k]:
                raise ValueError(f"Nevažeća vrednost za {k}: {v}")
            if k == "auto_fallback":
                v = bool(v)
            if k == "custom_presets":
                if not isinstance(v, list) or len(v) > 60:
                    raise ValueError("Neispravna lista stilova.")
                v = [{"id": str(x["id"])[:40], "name": str(x["name"])[:40], "style": dict(x["style"])}
                     for x in v if isinstance(x, dict) and "id" in x and "name" in x and isinstance(x.get("style"), dict)]
            cur[k] = v
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        return cur
