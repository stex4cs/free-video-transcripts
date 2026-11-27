"""Pravi test sa govorom: Whisper transkripcija + Google i offline (TranslateGemma) prevod.
Pokretanje (server radi):  .venv/bin/python tools/test_govor.py test_izlaz/govor_9x16.mp4 sr
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_e2e import call, wait  # noqa: E402


def text(p, track):
    return " ".join(w["w"] for w in p["tracks"][track]["words"])


def main():
    video, target = Path(sys.argv[1]), sys.argv[2]
    p = call("POST", "/projects", {"name": "TEST govor " + video.stem})
    call("PUT", f"/projects/{p['id']}/video", raw=video.read_bytes(), headers={"X-Filename": video.name})
    t0 = time.time()
    j = wait(call("POST", f"/projects/{p['id']}/process", {"language": "auto", "target": target})["job"])
    p = call("GET", f"/projects/{p['id']}")
    o = p["tracks"]["original"]
    print(f"Transkripcija ({o['lang']}, {o['device']}, {time.time()-t0:.0f}s): {text(p, 'original')}")
    print("  prve reči:", [(w["w"], w["s"], w["e"]) for w in o["words"][:4]])
    tr = p["tracks"]["translation"]
    print(f"Prevod Google→{tr['lang']} ({tr['provider']}): {text(p, 'translation')}")
    j = wait(call("POST", f"/projects/{p['id']}/translate", {"target": "de", "provider": "gemma"})["job"])
    p = call("GET", f"/projects/{p['id']}")
    print(f"Prevod TranslateGemma→de ({p['tracks']['translation']['provider']}): {text(p, 'translation')}")
    j = wait(call("POST", f"/projects/{p['id']}/translate", {"target": "sr", "provider": "gemma"})["job"])
    p = call("GET", f"/projects/{p['id']}")
    print(f"Prevod TranslateGemma→sr ({p['tracks']['translation']['provider']}): {text(p, 'translation')}")
    call("DELETE", f"/projects/{p['id']}")


if __name__ == "__main__":
    main()
