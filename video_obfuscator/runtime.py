"""Process-wide runtime setup (must run before onnxruntime is imported).

The CUDA build of PyTorch ships cuBLAS/cuDNN libraries in ``torch/lib``.
ONNX Runtime GPU does not look there by default, so we register that directory
for DLL/library lookup.  This lets RapidOCR use the RTX 3060 without installing
a second copy of the CUDA runtime.  The same logic works on Windows and Linux.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import warnings
from pathlib import Path

_configured = False


def _torch_lib_dir() -> Path | None:
    """Locate ``torch/lib`` without assuming a Windows site-packages layout."""
    try:
        spec = importlib.util.find_spec("torch")
        if spec is not None and spec.origin:
            lib = Path(spec.origin).resolve().parent / "lib"
            if lib.is_dir():
                return lib
    except Exception:
        pass
    return None


def _prepend_env(name: str, value: str) -> None:
    current = os.environ.get(name, "")
    os.environ[name] = value + (os.pathsep + current if current else "")


def configure_runtime() -> None:
    global _configured
    if _configured:
        return
    _configured = True

    torch_lib = _torch_lib_dir()
    if torch_lib is not None:
        if os.name == "nt":
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(str(torch_lib))
                except OSError:
                    pass
            _prepend_env("PATH", str(torch_lib))
        elif sys.platform == "darwin":
            _prepend_env("DYLD_LIBRARY_PATH", str(torch_lib))
        else:
            _prepend_env("LD_LIBRARY_PATH", str(torch_lib))

    # RapidOCR logs at INFO level by default and breaks stdout formatting.
    os.environ.setdefault("RAPIDOCR_LOG_LEVEL", "ERROR")
    warnings.filterwarnings("ignore", category=FutureWarning)

    # Importing torch first loads the CUDA/cuDNN libraries shipped in its wheel;
    # on Windows PyTorch's cu130 wheel also ships cuBLAS 13 expected by ORT 1.32.
    try:
        import torch  # noqa: F401
    except Exception:
        pass

    try:
        import onnxruntime as ort  # noqa: F401

        # On Windows ORT writes ANSI-coloured warnings as UTF-16LE, which makes
        # redirected logs look like binary files. Keep only errors from ORT.
        if hasattr(ort, "set_default_logger_severity"):
            ort.set_default_logger_severity(3)

        if hasattr(ort, "preload_dlls"):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ort.preload_dlls()
    except Exception:
        # OCR will fall back to the CPU provider if CUDA is unavailable.
        pass


def cuda_available() -> bool:
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def gpu_name() -> str:
    try:
        import torch

        if torch.cuda.is_available():
            return torch.cuda.get_device_name(0)
    except Exception:
        pass
    return "CPU"
