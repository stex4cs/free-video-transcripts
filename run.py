"""Titlovi Studio — pokretanje lokalnog servera i otvaranje browsera."""
from __future__ import annotations

import socket
import sys
import threading
import webbrowser

from titlovi.app import create_app
from titlovi.config import AppConfig
from titlovi.core.media import find_ffmpeg


def port_free(host: str, port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex((host, port)) != 0


def main() -> None:
    cfg = AppConfig.from_env()
    url = f"http://{cfg.host}:{cfg.port}"
    if not port_free(cfg.host, cfg.port):
        print(f"Titlovi Studio već radi na {url} — otvaram browser.")
        webbrowser.open(url)
        return
    ff = find_ffmpeg()
    print("FFmpeg:", ff.ffmpeg if ff.ok else "NEDOSTAJE — " + ff.error)
    app = create_app(cfg)
    if "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"Titlovi Studio radi na {url}  (Ctrl+C za izlaz)")
    app.run(host=cfg.host, port=cfg.port, threaded=True, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
