"""Poređenje: pregled u browseru vs. libass render, na istom frejmu.

Zahteva Playwright (pip install playwright) i Chromium. Server mora da radi.
  python tools/test_preview.py [putanja/do/chromium]
Rezultat: test_izlaz/poredjenje_*.png  (levo pregled, sredina render, desno razlika)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playwright.sync_api import sync_playwright  # noqa: E402

from test_e2e import BASE, FF, TEXT_LAT, call, fake_words, make_video, wait  # noqa: E402
from titlovi.config import AppConfig  # noqa: E402
from titlovi.infra.storage import LocalStorage  # noqa: E402
from titlovi.services.projects import ProjectService  # noqa: E402

OUT = ROOT / "test_izlaz"
FPS = 30
CASES = ["reels", "marker", "rec", "senka", "masina", "neon", "pop", "klizanje", "nagib", "kutija", "bioskop", "dok"]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    exe = sys.argv[1] if len(sys.argv) > 1 else None
    cfg = AppConfig.from_env()
    svc = ProjectService(LocalStorage(cfg.projects_dir), "local")
    vid = OUT / "poredjenje_src.mp4"
    make_video(vid, 1080, 1920, 14)
    p = call("POST", "/projects", {"name": "TEST poređenje"})
    pid = p["id"]
    call("PUT", f"/projects/{pid}/video", raw=vid.read_bytes(), headers={"X-Filename": vid.name})
    words = fake_words(TEXT_LAT)
    svc.mutate(pid, lambda q: (q["tracks"].__setitem__("original", {"lang": "sr", "words": words}),
                               q.__setitem__("status", "ready")))
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=exe) if exe else pw.chromium.launch()
            page = br.new_page(viewport={"width": 1500, "height": 1250}, device_scale_factor=1)
            page.goto(f"http://127.0.0.1:7860/#p={pid}")
            page.wait_for_function("typeof S !== 'undefined' && S.project && S.groups.length > 0 && document.querySelector('#video').readyState >= 1",
                                   timeout=20000)
            page.evaluate("document.fonts.ready")
            for case in CASES:
                page.evaluate(f"applyPreset('{case}')")
                page.wait_for_timeout(300)
                info = page.evaluate("""() => {
                    const g = S.groups[Math.min(2, S.groups.length - 1)];
                    const k = Math.min(1, g.words.length - 1);
                    const end = k + 1 < g.words.length ? g.words[k + 1].s : g.e;
                    const t = g.words.length > 1 ? (g.words[k].s + end) / 2 : (g.s + g.e) / 2;
                    return {t, gs: g.s, groups: payloadGroups(), style: S.style};
                }""")
                job = call("POST", f"/projects/{pid}/render", {"groups": info["groups"], "style": info["style"]})["job"]
                res = wait(job)
                mp4 = cfg.projects_dir / pid / "izvoz" / res["result"]["file"]
                times = [("", info["t"])]
                if info["style"].get("entrance", "none") != "none" or info["style"]["mode"] == "word":
                    times.append(("_animacija", info["gs"] + 0.07))   # usred ulazne animacije
                for suffix, t in times:
                    n = round(t * FPS)          # tačan frejm: browser i libass gledaju isti trenutak
                    t = n / FPS
                    page.evaluate(f"video.pause(); video.currentTime = {t + 0.0005}")
                    page.wait_for_function(f"Math.abs(video.currentTime - {t + 0.0005}) < 0.002 && !video.seeking")
                    page.wait_for_timeout(350)
                    page.evaluate("lastKey = ''; renderOverlay(true)")
                    page.wait_for_timeout(100)
                    shot = OUT / f"poredjenje_{case}{suffix}_pregled.png"
                    page.locator("#vwrap").screenshot(path=str(shot))
                    box = page.locator("#vwrap").bounding_box()
                    w, h = round(box["width"]), round(box["height"])
                    out = OUT / f"poredjenje_{case}{suffix}.png"
                    subprocess.run([FF.ffmpeg, "-y", "-v", "error", "-i", str(shot), "-i", str(mp4),
                                    "-filter_complex",
                                    f"[1]select=eq(n\\,{n})[sel];"
                                    f"[0]scale={w}:{h},format=rgb24,split[a][a2];[sel]scale={w}:{h},format=rgb24,split[b][b2];"
                                    f"[a2][b2]blend=all_mode=difference,eq=brightness=0.05:contrast=2[d];[a][b][d]hstack=3",
                                    "-frames:v", "1", str(out)], check=True)
                    print("  ", case + suffix, "frejm", n, "->", out.name)
            br.close()
    finally:
        call("DELETE", f"/projects/{pid}")


if __name__ == "__main__":
    main()
