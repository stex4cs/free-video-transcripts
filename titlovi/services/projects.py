"""Projekti: kreiranje, čitanje, izmene, video upload. Ne zna ništa o HTTP-u."""
from __future__ import annotations

import re
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import BinaryIO, Callable

from ..core import media
from ..core.subtitles import DEFAULT_STYLE
from ..infra.storage import Storage

SCHEMA = 1
PROJECT_FILE = "projekat.json"
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}

_locks: dict[str, threading.RLock] = defaultdict(threading.RLock)


class NotFound(Exception):
    pass


def _now() -> float:
    return round(time.time(), 3)


class ProjectService:
    def __init__(self, storage: Storage, workspace: str) -> None:
        self.storage = storage
        self.ws = workspace

    def _lock(self, pid: str) -> threading.RLock:
        return _locks[f"{self.ws}/{pid}"]

    # ------------------------------------------------------------ čitanje
    def get(self, pid: str) -> dict:
        try:
            data = self.storage.read_json(pid, PROJECT_FILE)
        except ValueError as e:
            raise NotFound(pid) from e
        if data is None:
            raise NotFound(pid)
        return data

    def list(self) -> list[dict]:
        out = []
        for pid in self.storage.list_projects():
            try:
                p = self.get(pid)
            except Exception:
                continue
            out.append({
                "id": p["id"], "name": p["name"], "updated": p.get("updated", 0), "created": p.get("created", 0),
                "status": p.get("status"), "duration": (p.get("video") or {}).get("duration"),
                "width": (p.get("video") or {}).get("width"), "height": (p.get("video") or {}).get("height"),
                "lang": (p.get("tracks", {}).get("original") or {}).get("lang"),
                "target": p.get("target_lang"),
            })
        return sorted(out, key=lambda x: x["updated"], reverse=True)

    # ------------------------------------------------------------ pisanje
    def create(self, name: str, source_lang: str = "auto", target_lang: str | None = None,
               style: dict | None = None) -> dict:
        pid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        p = {
            "schema": SCHEMA, "id": pid, "name": (name or "Novi projekat").strip()[:120],
            "created": _now(), "updated": _now(), "status": "new",
            "video": None, "source_lang": source_lang or "auto", "target_lang": target_lang or None,
            "tracks": {"original": None, "translation": None}, "active_track": "original",
            "style": {**DEFAULT_STYLE, **(style or {})}, "exports": [],
        }
        self.storage.write_json(pid, PROJECT_FILE, p)
        return p

    def mutate(self, pid: str, fn: Callable[[dict], None]) -> dict:
        with self._lock(pid):
            p = self.get(pid)
            fn(p)
            p["updated"] = _now()
            self.storage.write_json(pid, PROJECT_FILE, p)
            return p

    def patch(self, pid: str, data: dict) -> dict:
        def apply(p: dict) -> None:
            if "name" in data:
                p["name"] = str(data["name"]).strip()[:120] or p["name"]
            if isinstance(data.get("style"), dict):
                p["style"] = {**DEFAULT_STYLE, **p.get("style", {}), **data["style"]}
            if data.get("active_track") in ("original", "translation"):
                p["active_track"] = data["active_track"]
            if "target_lang" in data:
                p["target_lang"] = data["target_lang"] or None
            for key in ("original", "translation"):
                tw = (data.get("tracks") or {}).get(key)
                if isinstance(tw, dict) and isinstance(tw.get("words"), list) and p["tracks"].get(key):
                    p["tracks"][key]["words"] = [cw for cw in (_clean_word(w) for w in tw["words"]) if cw]
                    p["tracks"][key]["edited"] = True
                if isinstance(tw, dict) and "manual" in tw and p["tracks"].get(key):
                    p["tracks"][key]["manual"] = bool(tw["manual"])

        return self.mutate(pid, apply)

    def delete(self, pid: str) -> None:
        self.get(pid)
        self.storage.delete_project(pid)

    def save_video(self, pid: str, stream: BinaryIO, filename: str, max_bytes: int) -> dict:
        ext = Path(filename or "video.mp4").suffix.lower()
        if ext not in VIDEO_EXT:
            raise ValueError("Podržani formati: " + ", ".join(sorted(VIDEO_EXT)))
        self.get(pid)
        name = "video" + ext
        self.storage.write_stream(pid, name, stream, max_bytes)
        info = media.probe(self.storage.local_path(pid, name))

        def apply(p: dict) -> None:
            p["video"] = {"file": name, "preview": None, "original_name": Path(filename).name[:200], **info}
            p["status"] = "uploaded"

        return self.mutate(pid, apply)

    def add_export(self, pid: str, file: str, kind: str) -> dict:
        def apply(p: dict) -> None:
            p["exports"] = [e for e in p.get("exports", []) if e["file"] != file]
            p["exports"].insert(0, {"file": file, "kind": kind, "created": _now()})
            p["exports"] = p["exports"][:20]

        return self.mutate(pid, apply)


def _clean_word(w) -> dict | None:
    try:
        text = str(w["w"]).strip()
        s, e = float(w["s"]), float(w["e"])
    except Exception:
        return None
    if not text:
        return None
    out = {"w": text[:80], "s": round(s, 3), "e": round(max(e, s + 0.02), 3)}
    if "seg" in w:
        try:
            out["seg"] = int(w["seg"])
        except (TypeError, ValueError):
            pass
    if "p" in w:
        out["p"] = w["p"]
    if w.get("br"):
        out["br"] = True  # ručno: ovde počinje novi titl
    return out


_ASCII = str.maketrans({"č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "dj", "Č": "C", "Ć": "C", "Š": "S",
                        "Ž": "Z", "Đ": "Dj"})


def export_filename(name: str, ext: str) -> str:
    from ..core.translit import cyr_to_lat

    base = cyr_to_lat(name).translate(_ASCII)
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", base.encode("ascii", "ignore").decode()).strip("_") or "titlovi"
    return f"{base[:40]}_{time.strftime('%Y%m%d-%H%M%S')}.{ext}"
