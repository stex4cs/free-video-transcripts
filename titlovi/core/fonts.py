"""Registar fontova (fonts/fonts.json, pravi ga tools/build_fonts.py)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=4)
def load_fonts(fonts_dir: Path) -> dict:
    path = fonts_dir / "fonts.json"
    if not path.exists():
        raise RuntimeError("Nema fonts/fonts.json — pokreni: python tools/build_fonts.py")
    return json.loads(path.read_text(encoding="utf-8"))
