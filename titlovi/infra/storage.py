"""Skladište projekata.

Interfejs Storage odvaja servis od mesta gde fajlovi žive. Lokalno: folder
projekti/. Za SaaS se dodaje npr. S3Storage (isti interfejs), a obrada (FFmpeg,
Whisper) radi na workeru koji preko `workdir()` dobije lokalnu kopiju.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from abc import ABC, abstractmethod
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator

_SAFE = re.compile(r"^[A-Za-z0-9._-]+$")


def safe_name(name: str) -> str:
    if not name or not _SAFE.match(name) or name in (".", "..") or name.startswith("."):
        raise ValueError(f"Nevažeće ime: {name!r}")
    return name


class Storage(ABC):
    """Jedan workspace (korisnik/tim) = jedan Storage."""

    @abstractmethod
    def list_projects(self) -> list[str]: ...

    @abstractmethod
    def read_json(self, pid: str, name: str) -> dict | None: ...

    @abstractmethod
    def write_json(self, pid: str, name: str, data: dict) -> None: ...

    @abstractmethod
    def write_stream(self, pid: str, name: str, stream: BinaryIO, max_bytes: int,
                     chunk: int = 4 * 1024 * 1024) -> int: ...

    @abstractmethod
    def exists(self, pid: str, name: str) -> bool: ...

    @abstractmethod
    def delete_file(self, pid: str, name: str) -> None: ...

    @abstractmethod
    def delete_project(self, pid: str) -> None: ...

    @abstractmethod
    def local_path(self, pid: str, name: str) -> Path:
        """Lokalna putanja za čitanje/slanje fajla (S3 bi ovde vratio keširanu kopiju)."""

    @abstractmethod
    @contextmanager
    def workdir(self, pid: str) -> Iterator[Path]:
        """Folder projekta na lokalnom disku za FFmpeg/Whisper; posle se rezultati sinhronizuju."""


class LocalStorage(Storage):
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _dir(self, pid: str) -> Path:
        return self.root / safe_name(pid)

    def _file(self, pid: str, name: str) -> Path:
        parts = [safe_name(p) for p in name.split("/")]
        return self._dir(pid).joinpath(*parts)

    def list_projects(self) -> list[str]:
        return [p.name for p in self.root.iterdir() if p.is_dir() and (p / "projekat.json").exists()]

    def read_json(self, pid: str, name: str) -> dict | None:
        f = self._file(pid, name)
        if not f.exists():
            return None
        return json.loads(f.read_text(encoding="utf-8"))

    def write_json(self, pid: str, name: str, data: dict) -> None:
        f = self._file(pid, name)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, f)

    def write_stream(self, pid: str, name: str, stream: BinaryIO, max_bytes: int,
                     chunk: int = 4 * 1024 * 1024) -> int:
        f = self._file(pid, name)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f.suffix + ".upload")
        n = 0
        try:
            with open(tmp, "wb") as out:
                while True:
                    buf = stream.read(chunk)
                    if not buf:
                        break
                    n += len(buf)
                    if n > max_bytes:
                        raise ValueError("Fajl je prevelik.")
                    out.write(buf)
            os.replace(tmp, f)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        return n

    def exists(self, pid: str, name: str) -> bool:
        return self._file(pid, name).exists()

    def delete_file(self, pid: str, name: str) -> None:
        self._file(pid, name).unlink(missing_ok=True)

    def delete_project(self, pid: str) -> None:
        d = self._dir(pid)
        if d.exists():
            shutil.rmtree(d)

    def local_path(self, pid: str, name: str) -> Path:
        return self._file(pid, name)

    @contextmanager
    def workdir(self, pid: str) -> Iterator[Path]:
        d = self._dir(pid)
        d.mkdir(parents=True, exist_ok=True)
        yield d
