"""Render MP4 sa "zapečenim" titlovima (FFmpeg + libass).

FFmpeg se pokreće sa cwd = folder projekta i RELATIVNIM putanjama, jer Windows
putanje sa "C:" lome sintaksu subtitles filtera.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable

from .media import CREATE_NO_WINDOW, find_ffmpeg

Progress = Callable[[float, str], None]


class Cancelled(Exception):
    pass


def _fonts_rel(project_dir: Path, fonts_dir: Path) -> str:
    try:
        rel = os.path.relpath(fonts_dir.resolve(), project_dir.resolve())
    except ValueError:
        # drugi disk na Windows-u: kopiraj fontove u projekat
        local = project_dir / "_fonts"
        if not local.exists():
            shutil.copytree(fonts_dir, local, ignore=shutil.ignore_patterns("izvor", "licence", "*.json"))
        rel = "_fonts"
    return rel.replace("\\", "/")


def render(project_dir: Path, video_name: str, ass_text: str, out_rel: str, *, fonts_dir: Path,
           quality: str, duration: float, progress: Progress, cancel: threading.Event | None = None) -> Path:
    ff = find_ffmpeg()
    if not ff.ok:
        raise RuntimeError(ff.error)
    (project_dir / "titlovi.ass").write_text(ass_text, encoding="utf-8")
    out_path = project_dir / out_rel
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_rel = out_rel + ".part.mp4"
    preset = "slow" if quality == "best" else "veryfast"
    vf = f"subtitles=titlovi.ass:fontsdir={_fonts_rel(project_dir, fonts_dir)}"
    cmd = [ff.ffmpeg, "-y", "-hide_banner", "-nostats", "-loglevel", "error",
           "-i", video_name, "-vf", vf,
           "-map", "0:v:0", "-map", "0:a:0?",
           "-c:v", "libx264", "-preset", preset, "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
           "-progress", "pipe:1", tmp_rel]
    proc = subprocess.Popen(cmd, cwd=project_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, creationflags=CREATE_NO_WINDOW)
    err_lines: list[str] = []
    t = threading.Thread(target=lambda: err_lines.extend(proc.stderr), daemon=True)
    t.start()
    total = max(duration, 0.1)
    speed = ""
    for line in proc.stdout:
        if cancel is not None and cancel.is_set():
            proc.kill()
            proc.wait()
            (project_dir / tmp_rel).unlink(missing_ok=True)
            raise Cancelled()
        k, _, v = line.strip().partition("=")
        if k == "speed":
            speed = v
        elif k in ("out_time_us", "out_time_ms") and v.isdigit():
            done = int(v) / 1_000_000
            progress(min(0.995, done / total), f"Renderujem {int(done)}s / {int(total)}s  {speed}".strip())
    proc.wait()
    t.join(timeout=2)
    if proc.returncode != 0:
        (project_dir / tmp_rel).unlink(missing_ok=True)
        raise RuntimeError("FFmpeg greška: " + "".join(err_lines)[-600:])
    os.replace(project_dir / tmp_rel, out_path)
    progress(1.0, "Gotovo")
    return out_path
