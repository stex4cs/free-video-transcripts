"""End-to-end test: probni video -> API -> lažne reči -> render svih modova -> PNG frejmovi.

Pokretanje (server mora da radi):  .venv/bin/python tools/test_e2e.py
Rezultat: test_izlaz/*.png  (pogledaj da li su titlovi i č ć š ž đ ispravni)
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

from titlovi.config import AppConfig  # noqa: E402
from titlovi.core.media import find_ffmpeg  # noqa: E402
from titlovi.infra.storage import LocalStorage  # noqa: E402
from titlovi.services.projects import ProjectService  # noqa: E402

BASE = "http://127.0.0.1:7860/api/v1"
OUT = ROOT / "test_izlaz"
FF = find_ffmpeg()


def call(method: str, path: str, body=None, raw: bytes | None = None, headers=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = {"Content-Type": "application/json"} if raw is None else {"Content-Type": "application/octet-stream"}
    h.update(headers or {})
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=600) as r:
        b = r.read()
        return json.loads(b) if r.headers.get_content_type() == "application/json" else b.decode("utf-8")


def wait(job: dict) -> dict:
    while True:
        j = call("GET", f"/jobs/{job['id']}")
        if j["status"] in ("done", "error", "cancelled"):
            if j["status"] != "done":
                raise SystemExit(f"Posao {j['kind']} nije uspeo: {j['error'] or j['status']}")
            return j
        time.sleep(0.4)


def make_video(path: Path, w: int, h: int, seconds: int, rotate: int = 0) -> None:
    src = path.with_suffix(".src.mp4") if rotate else path
    subprocess.run([FF.ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={w}x{h}:r=30:d={seconds}",
                    "-f", "lavfi", "-i", f"sine=f=330:d={seconds}", "-vf", "eq=brightness=-0.25:saturation=0.5",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(src)],
                   check=True)
    if rotate:  # kao telefon: snimak položen, rotacija u metadata
        subprocess.run([FF.ffmpeg, "-y", "-v", "error", "-display_rotation:v:0", str(rotate), "-i", str(src),
                        "-c", "copy", str(path)], check=True)
        src.unlink()


TEXT_LAT = ("Dobro jutro, ljudi! Đorđe i Šćepan žure na čas, a Ćirko žvaće džem. "
            "Ovo je proba titlova: č ć š ž đ, Č Ć Š Ž Đ. Hvala što gledate!")
TEXT_CYR = "Добро јутро, људи! Ђорђе и Шћепан журе на час, а Ћирко жваће џем. Хвала што гледате!"


def fake_words(text: str, start: float = 0.4, per: float = 0.36) -> list[dict]:
    out, t = [], start
    for i, w in enumerate(text.split()):
        d = per * (0.6 + len(w) / 8)
        out.append({"w": w, "s": round(t, 3), "e": round(t + d, 3), "p": 0.95, "seg": i // 9})
        t += d + (0.9 if w.endswith(("!", ".")) else 0.06)
    return out


# --- Python kopija buildGroups() iz index.html (samo za test) ---
import re  # noqa: E402

END = re.compile(r"[.!?…][\"'»”)\]]*$")
COMMA = re.compile(r"[,;:–—][\"'»”)\]]*$")


def disp(w: str, st: dict) -> str:
    if st.get("noPunct"):
        w = re.sub(r"[.,!?;:…\"“”„«»()\[\]¿¡]", "", w).strip("-–—")
    if st.get("uppercase"):
        w = w.upper()
    return w.strip()


def groups_of(words: list[dict], st: dict) -> list[dict]:
    gs, cur, ln = [], None, 0
    for w in words:
        d = disp(w["w"], st)
        if not d:
            continue
        if cur:
            prev = cur["words"][-1]
            if (len(cur["words"]) >= st["maxWords"] or ln + 1 + len(d) > st["maxChars"] or w["s"] - prev["e"] > 0.7
                    or END.search(prev["raw"]) or (COMMA.search(prev["raw"]) and len(cur["words"]) >= 2)):
                gs.append(cur)
                cur = None
        if not cur:
            cur, ln = {"s": w["s"], "e": w["e"], "words": []}, -1
        cur["words"].append({"w": d, "s": w["s"], "e": w["e"], "raw": w["w"]})
        ln += 1 + len(d)
        cur["e"] = w["e"]
    if cur:
        gs.append(cur)
    for i, g in enumerate(gs):
        n = gs[i + 1] if i + 1 < len(gs) else None
        g["e"] = n["s"] if n and n["s"] - g["e"] < 0.4 else (min(n["s"], g["e"] + 0.25) if n else g["e"] + 0.25)
        for w in g["words"]:
            w.pop("raw", None)
    return gs


PRESETS = {
    "reels": {"font": "anton", "mode": "karaoke", "size": 7.2, "posY": 68, "maxWords": 3, "maxChars": 18,
              "activeColor": "#FFD60A", "activeScale": 112, "outline": 11, "uppercase": True, "noPunct": True},
    "rec": {"font": "archivo-black", "mode": "word", "size": 9, "posY": 62, "maxWords": 1, "maxChars": 20,
            "outline": 11, "shadow": 7, "shadowOpacity": 0.5, "uppercase": True, "noPunct": True},
    "kutija": {"font": "onest", "mode": "karaoke", "size": 4.4, "posY": 80, "maxWords": 6, "maxChars": 30,
               "activeScale": 100, "outline": 0, "box": True, "boxOpacity": 0.72, "boxPad": 28, "uppercase": False},
    "dok": {"font": "schibsted", "mode": "static", "size": 4.2, "posY": 91, "maxWords": 12, "maxChars": 42,
            "outline": 5, "shadow": 7, "shadowOpacity": 0.55, "uppercase": False},
    "sport": {"font": "big-shoulders", "mode": "karaoke", "size": 8.2, "posY": 72, "maxWords": 3, "maxChars": 16,
              "activeColor": "#FF5A36", "activeScale": 108, "outline": 9, "uppercase": True, "noPunct": True, "spacing": 3},
}


def frame(video: Path, t: float, png: Path) -> None:
    subprocess.run([FF.ffmpeg, "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(png)],
                   check=True)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    meta = call("GET", "/meta")
    defaults = meta["default_style"]
    cfg = AppConfig.from_env()
    svc = ProjectService(LocalStorage(cfg.projects_dir), "local")

    cases = [
        ("vertikalni_9x16", 1920, 1080, 90, TEXT_LAT, ["reels", "rec", "kutija", "sport"]),
        ("horizontalni_16x9", 1920, 1080, 0, TEXT_LAT, ["dok", "kutija"]),
        ("cirilica_9x16", 1080, 1920, 0, TEXT_CYR, ["kutija_unbounded"]),
    ]
    PRESETS["kutija_unbounded"] = {**PRESETS["kutija"], "font": "unbounded", "mode": "karaoke", "activeScale": 106,
                                   "activeColor": "#7CF29A"}
    report = []
    for name, w, h, rot, text, presets in cases:
        vid = OUT / f"{name}.mp4"
        make_video(vid, w, h, 16, rot)
        p = call("POST", "/projects", {"name": f"TEST {name} čćšžđ"})
        p = call("PUT", f"/projects/{p['id']}/video", raw=vid.read_bytes(), headers={"X-Filename": vid.name})
        v = p["video"]
        print(f"[{name}] probe: {v['width']}x{v['height']} rot={v['rotation']} dur={v['duration']}")
        if rot:
            assert (v["width"], v["height"]) == (h, w), "rotacija nije uzeta u obzir!"
        words = fake_words(text)
        lang = "sr"
        svc.mutate(p["id"], lambda q: (q["tracks"].__setitem__("original", {"lang": lang, "words": words}),
                                       q.__setitem__("status", "ready")))
        for pr in presets:
            st = {**defaults, **PRESETS[pr]}
            gs = groups_of(words, st)
            job = call("POST", f"/projects/{p['id']}/render", {"groups": gs, "style": st, "quality": "standard"})["job"]
            res = wait(job)
            mp4 = cfg.projects_dir / p["id"] / "izvoz" / res["result"]["file"]
            # frejm usred 3. titla, i usred druge reči u njemu (aktivna reč)
            g = gs[min(2, len(gs) - 1)]
            wd = g["words"][min(1, len(g["words"]) - 1)]
            t = (wd["s"] + (g["words"][2]["s"] if len(g["words"]) > 2 else g["e"])) / 2 if len(g["words"]) > 1 else (g["s"] + g["e"]) / 2
            png = OUT / f"{name}__{pr}.png"
            frame(mp4, t, png)
            # i frejm sa dijakriticima (titl koji sadrži "č ć š ž đ")
            g2 = next((x for x in gs if any(c in "ČĆŠŽĐčćšžđЂђЋћЏџЉљЊњ" for ww in x["words"] for c in ww["w"])), gs[0])
            frame(mp4, (g2["s"] + g2["e"]) / 2, OUT / f"{name}__{pr}__dijakritici.png")
            report.append(f"{png.name}: {len(gs)} titlova, t={t:.2f}s")
            print("  render", pr, "->", png.name)
        srt = call("POST", f"/projects/{p['id']}/export/srt", {"groups": groups_of(words, {**defaults, **PRESETS[presets[0]]}),
                                                              "style": defaults})
        ass = call("POST", f"/projects/{p['id']}/export/ass", {"groups": groups_of(words, {**defaults, **PRESETS[presets[0]]}),
                                                              "style": {**defaults, **PRESETS[presets[0]]}})
        assert "-->" in srt and "Dialogue:" in ass and "PlayResX: %d" % v["width"] in ass
        (OUT / f"{name}.srt").write_text(srt, encoding="utf-8")
        (OUT / f"{name}.ass").write_text(ass, encoding="utf-8")
        call("DELETE", f"/projects/{p['id']}")
    print("\n".join(report))
    print("OK — pogledaj PNG fajlove u", OUT)


if __name__ == "__main__":
    main()
