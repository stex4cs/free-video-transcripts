"""Domenski sloj. Na Windows-u CTranslate2 (Whisper) traži CUDA 12 biblioteke
(cublas64_12.dll, cudnn64_9.dll). PyTorch sa CUDA podrškom ih već nosi u torch/lib, pa se
taj folder dodaje u putanju za DLL-ove. Bez ovoga Whisper tiho prelazi na procesor."""
from __future__ import annotations

import os


def _add_cuda_dlls() -> None:
    if os.name != "nt":
        return
    try:
        import importlib.util
        from pathlib import Path

        spec = importlib.util.find_spec("torch")
        if not spec or not spec.submodule_search_locations:
            return
        lib = Path(list(spec.submodule_search_locations)[0]) / "lib"
        if (lib / "cublas64_12.dll").exists():
            os.add_dll_directory(str(lib))
            os.environ["PATH"] = str(lib) + os.pathsep + os.environ.get("PATH", "")
    except Exception:  # noqa: BLE001
        pass


_add_cuda_dlls()
