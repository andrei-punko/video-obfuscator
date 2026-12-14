#!/usr/bin/env python3
"""Fetch the face-detection model and warm up the RapidOCR models.

Usage (from the project root, with the project venv):

    .venv\\Scripts\\python.exe scripts\\download_models.py
    .venv\\Scripts\\python.exe scripts\\download_models.py --face-model s

The script is idempotent: an existing valid model file is kept and only its
size and SHA-256 are printed.  Model weights are not stored in git; the
``models/`` directory is ignored by ``.gitignore``.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"

RELEASE_BASE = "https://github.com/lindevs/yolov8-face/releases/latest/download"
FACE_MODELS = {
    "s": "yolov8s-face-lindevs.pt",
    "m": "yolov8m-face-lindevs.pt",
}
# The smallest real face checkpoint is >20 MB; anything below this is an error
# page, an LFS pointer or a truncated download.
MIN_MODEL_BYTES = 1_000_000
CHUNK_SIZE = 1024 * 1024
ZIP_MAGIC = b"PK\x03\x04"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _looks_like_html(head: bytes) -> bool:
    prefix = head.lstrip()[:64].lower()
    return prefix.startswith((b"<!doctype", b"<html", b"<head", b"<?xml", b"<"))


def validate_model_file(path: Path) -> tuple[bool, str]:
    """Check that ``path`` is a plausible non-empty PyTorch checkpoint."""
    if not path.is_file():
        return False, "file does not exist"
    size = path.stat().st_size
    if size < MIN_MODEL_BYTES:
        return False, f"file is too small ({size} bytes; expected at least {MIN_MODEL_BYTES})"
    with open(path, "rb") as f:
        head = f.read(64)
    if _looks_like_html(head):
        return False, "file looks like an HTML page, not a model checkpoint"
    if not head.startswith(ZIP_MAGIC):
        return False, "file is not a PyTorch zip checkpoint (missing PK zip header)"
    return True, "ok"


def _remove_quietly(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def download_face_model(models_dir: Path, face_model: str) -> bool:
    """Download one face checkpoint into ``models_dir``. Returns success."""
    filename = FACE_MODELS[face_model]
    url = f"{RELEASE_BASE}/{filename}"
    dest = models_dir / filename

    if dest.exists():
        ok, reason = validate_model_file(dest)
        if ok:
            print(f"[face] already present: {dest}")
            print(f"[face]   size:   {dest.stat().st_size} bytes ({dest.stat().st_size / 2**20:.1f} MiB)")
            print(f"[face]   sha256: {sha256_of(dest)}")
            return True
        print(f"[face] existing file is invalid ({reason}); re-downloading")

    try:
        import requests
    except Exception as exc:  # pragma: no cover - dependency missing
        print(f"[face] ERROR: cannot import requests: {exc}")
        return False

    models_dir.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    _remove_quietly(part)
    print(f"[face] downloading {filename}")
    print(f"[face]   from: {url}")

    total = 0
    head = b""
    try:
        with requests.get(
            url,
            stream=True,
            timeout=(20, 120),
            headers={"User-Agent": "video-obfuscator-model-downloader"},
        ) as resp:
            resp.raise_for_status()
            content_type = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in content_type:
                print(f"[face] ERROR: server returned HTML (Content-Type: {content_type})")
                return False
            declared = resp.headers.get("Content-Length")
            if declared and declared.isdigit() and int(declared) < MIN_MODEL_BYTES:
                print(f"[face] ERROR: server reported suspiciously small file ({declared} bytes)")
                return False

            with open(part, "wb") as f:
                for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                    if not chunk:
                        continue
                    if len(head) < 64:
                        head += chunk[: 64 - len(head)]
                    f.write(chunk)
                    total += len(chunk)

        if total < MIN_MODEL_BYTES:
            print(f"[face] ERROR: downloaded file is too small ({total} bytes); refusing to keep it")
            _remove_quietly(part)
            return False
        if _looks_like_html(head):
            print("[face] ERROR: downloaded content looks like an HTML page; refusing to keep it")
            _remove_quietly(part)
            return False
        if not head.startswith(ZIP_MAGIC):
            print("[face] ERROR: downloaded content is not a PyTorch zip checkpoint; refusing to keep it")
            _remove_quietly(part)
            return False

        part.replace(dest)
    except Exception as exc:
        _remove_quietly(part)
        print(f"[face] ERROR: download failed: {type(exc).__name__}: {exc}")
        return False

    print(f"[face] saved: {dest}")
    print(f"[face]   size:   {total} bytes ({total / 2**20:.1f} MiB)")
    print(f"[face]   sha256: {sha256_of(dest)}")
    return True


def warmup_ocr() -> bool:
    """Initialize RapidOCR so its PP-OCRv5 det/rec models are downloaded.

    Never raises: OCR is optional for the downloader and any failure is
    reported with a clear message.
    """
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        from video_obfuscator.ocr import OcrEngine

        print("[ocr] initializing RapidOCR (downloads PP-OCRv5 det + cyrillic rec models on first use)...")
        engine = OcrEngine(cuda=True)
        engine.warmup()
        backend = "CUDA" if engine.cuda_used else "CPU"
        print(f"[ocr] ready (ONNX Runtime backend: {backend})")
        return True
    except Exception as exc:
        print(f"[ocr] WARNING: RapidOCR warmup failed: {type(exc).__name__}: {exc}")
        print("[ocr] The face model is ready. OCR models will be downloaded automatically on the first analyze/run.")
        return False


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description="Download model weights used by video_obfuscator (face detector + RapidOCR warmup)."
    )
    parser.add_argument(
        "--face-model",
        choices=sorted(FACE_MODELS),
        default="m",
        help="YOLOv8-face checkpoint size to download: m (default, yolov8m-face-lindevs.pt) or s",
    )
    parser.add_argument(
        "--skip-ocr",
        action="store_true",
        help="do not initialize RapidOCR / skip PP-OCRv5 model warmup",
    )
    args = parser.parse_args(argv)

    print(f"[models] project root: {PROJECT_ROOT}")
    print(f"[models] models dir:   {MODELS_DIR}")

    face_ok = download_face_model(MODELS_DIR, args.face_model)
    ocr_ok = True
    if args.skip_ocr:
        print("[ocr] skipped (--skip-ocr)")
    else:
        ocr_ok = warmup_ocr()

    if not face_ok:
        print("[models] FAILED: face model is unavailable. Check your network connection and re-run.")
        return 1
    if not ocr_ok:
        print("[models] DONE with warnings: face model OK, OCR warmup failed (see message above).")
        return 0
    if args.skip_ocr:
        print("[models] DONE: face model is ready (OCR warmup skipped).")
        return 0
    print("[models] DONE: face model and OCR models are ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
