"""Process-wide runtime setup (must run before onnxruntime is imported).

The CUDA build of PyTorch ships cuBLAS/cuDNN DLLs in ``torch/lib``.  ONNX Runtime
GPU does not look there by default on Windows, so we register that directory
for DLL lookup.  This lets RapidOCR use the RTX 3060 without installing a
second copy of the CUDA runtime.
"""
from __future__ import annotations

import os
import sys
import warnings
from pathlib import Path

_configured = False


def _site_packages_dir() -> Path:
    return Path(sys.prefix) / "Lib" / "site-packages"


def configure_runtime() -> None:
    global _configured
    if _configured:
        return
    _configured = True

    torch_lib = _site_packages_dir() / "torch" / "lib"
    if torch_lib.is_dir():
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(str(torch_lib))
            except OSError:
                pass
        os.environ["PATH"] = str(torch_lib) + os.pathsep + os.environ.get("PATH", "")

    # RapidOCR logs at INFO level by default and breaks stdout formatting.
    os.environ.setdefault("RAPIDOCR_LOG_LEVEL", "ERROR")
    warnings.filterwarnings("ignore", category=FutureWarning)

    # PyTorch's cu130 wheel ships cuBLAS 13; ONNX Runtime 1.32 expects it.
    try:
        import onnxruntime as ort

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
