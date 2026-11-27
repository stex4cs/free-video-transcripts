"""FFmpeg/ffprobe: pronalaženje, analiza videa, pomoćne konverzije."""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BROWSER_CODECS = {"h264", "vp8", "vp9", "av1"}

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


@dataclass
class FFmpegInfo:
    ffmpeg: str = ""
    ffprobe: str = ""
    version: str = ""
    ok: bool = False
    error: str = ""


def _candidates() -> list[str]:
    exe = ".exe" if os.name == "nt" else ""
    c = [os.environ.get("TITLOVI_FFMPEG", "")]
    c.append(str(ROOT / "bin" / f"ffmpeg{exe}"))
    if platform.system() == "Darwin":
        # Homebrew "ffmpeg" je bez libass-a; "ffmpeg-full" ga ima.
        c += ["/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg", "/usr/local/opt/ffmpeg-full/bin/ffmpeg"]
    c.append(shutil.which("ffmpeg") or "")
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            links = Path(local) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
            c.append(str(links))
            pk = Path(local) / "Microsoft" / "WinGet" / "Packages"
            if pk.exists():
                c += [str(p) for p in pk.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe")]
        c += [r"C:\ffmpeg\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"]
    return [x for x in dict.fromkeys(c) if x and Path(x).exists()]


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW, **kw)


@lru_cache(maxsize=1)
def find_ffmpeg() -> FFmpegInfo:
    found_without_libass = ""
    for ff in _candidates():
        try:
            filters = run([ff, "-hide_banner", "-filters"], timeout=20).stdout
        except Exception:
            continue
        probe = str(Path(ff).with_name("ffprobe" + Path(ff).suffix))
        if not Path(probe).exists():
            probe = shutil.which("ffprobe") or ""
        if " subtitles " not in filters:
            found_without_libass = ff
            continue
        ver = run([ff, "-hide_banner", "-version"], timeout=20).stdout.splitlines()[0:1]
        return FFmpegInfo(ff, probe, ver[0] if ver else "", True)
    if found_without_libass:
        hint = "brew install ffmpeg-full" if platform.system() == "Darwin" else "winget install Gyan.FFmpeg"
        return FFmpegInfo(error=f"FFmpeg ({found_without_libass}) nema libass (subtitles filter). Instaliraj: {hint}")
    hint = "brew install ffmpeg-full" if platform.system() == "Darwin" else "winget install Gyan.FFmpeg"
    return FFmpegInfo(error=f"FFmpeg nije pronađen. Instaliraj: {hint}")


def probe(path: Path) -> dict:
    ff = find_ffmpeg()
    if not ff.ffprobe:
        raise RuntimeError(ff.error or "ffprobe nije pronađen")
    out = run([ff.ffprobe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)], timeout=60)
    if out.returncode != 0:
        raise RuntimeError("ffprobe ne može da pročita fajl: " + out.stderr.strip()[-300:])
    data = json.loads(out.stdout)
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v:
        raise RuntimeError("Fajl nema video zapis.")
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    w, h = int(v.get("width", 0)), int(v.get("height", 0))
    rotation = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rotation = int(float(sd["rotation"]))
    if not rotation and "rotate" in (v.get("tags") or {}):
        rotation = int(float(v["tags"]["rotate"]))
    if abs(rotation) % 180 == 90:  # telefon snima položeno + metadata rotacija
        w, h = h, w
    fps = 30.0
    try:
        num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
        fps = float(num) / float(den) if float(den) else 30.0
    except Exception:
        pass
    duration = float(data.get("format", {}).get("duration") or v.get("duration") or 0)
    return {
        "width": w,
        "height": h,
        "rotation": rotation,
        "duration": round(duration, 3),
        "fps": round(fps, 3),
        "vcodec": v.get("codec_name", ""),
        "has_audio": a is not None,
        "browser_playable": v.get("codec_name") in BROWSER_CODECS,
    }


def waveform(src: Path, rate: int = 50) -> list[float]:
    """Vršne vrednosti zvuka (0..1), `rate` vrednosti u sekundi — za crtanje na vremenskoj liniji."""
    import numpy as np

    ff = find_ffmpeg()
    sr = 8000
    r = subprocess.run([ff.ffmpeg, "-v", "error", "-i", str(src), "-map", "0:a:0?", "-ac", "1", "-ar", str(sr),
                        "-f", "s16le", "-"], capture_output=True, creationflags=CREATE_NO_WINDOW)
    data = np.frombuffer(r.stdout, dtype=np.int16)
    if data.size == 0:
        return []
    step = sr // rate
    n = data.size // step
    peaks = np.abs(data[: n * step].astype(np.int32)).reshape(n, step).max(axis=1).astype(np.float64)
    top = np.percentile(peaks, 99.5) or peaks.max() or 1.0
    return [round(float(v), 3) for v in np.clip(peaks / top, 0, 1)]


def make_proxy(src: Path, dst: Path, height: int = 720) -> None:
    """Lagana H.264 kopija samo za pregled u browseru (npr. kada je original HEVC/ProRes)."""
    ff = find_ffmpeg()
    cmd = [ff.ffmpeg, "-y", "-v", "error", "-i", str(src), "-vf", f"scale=-2:'min({height},ih)'",
           "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dst)]
    r = run(cmd)
    if r.returncode != 0:
        raise RuntimeError("Pravljenje pregleda nije uspelo: " + r.stderr[-300:])
