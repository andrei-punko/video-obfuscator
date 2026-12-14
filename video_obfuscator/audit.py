"""Post-render verification on the finished video file."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .config import work_dir
from .faces import make_face_detector
from .media import iter_frames
from .probe import probe_video


def audit_faces(
    output_path: str | Path,
    cfg: dict[str, Any],
    *,
    sample_fps: float = 1.0,
    conf_threshold: float = 0.20,
    start: float = 0.0,
    duration: float | None = None,
    progress: bool = True,
) -> dict[str, Any]:
    """Run an independent dense face scan over the rendered file.

    Any detected face means the detector sees an open face in the output.
    The masks themselves are flat capsules and should not trigger the detector.
    """
    path = Path(output_path)
    info = probe_video(path)
    det = make_face_detector(cfg)
    det.conf = float(cfg.get("audit", {}).get("conf", 0.20))
    w, h = info.width, info.height
    dur = float(duration) if duration else max(0.0, info.duration - start)
    findings: list[dict[str, Any]] = []
    n = 0
    t0 = time.time()
    frames = iter_frames(path, w, h, fps=sample_fps, start=start, duration=dur)
    batch: list[tuple[float, Any]] = []
    BATCH = 4

    def flush() -> None:
        if not batch:
            return
        res = det.detect_batch([f for _, f in batch], tiled=True)
        for (t, _), ds in zip(batch, res):
            hits = [d for d in ds if d[4] >= conf_threshold]
            if hits:
                findings.append({
                    "t": round(start + t, 3),
                    "faces": [[round(float(v), 1) for v in d] for d in hits],
                })
        batch.clear()

    for idx, frame in enumerate(frames):
        t = idx / sample_fps
        if t > dur + 1e-6:
            break
        n += 1
        batch.append((t, frame))
        if len(batch) >= BATCH:
            flush()
    flush()
    report = {
        "output": str(path),
        "duration": info.duration,
        "sample_fps": sample_fps,
        "frames_checked": n,
        "threshold": conf_threshold,
        "finding_frames": len(findings),
        "findings": findings[:500],
        "elapsed_sec": round(time.time() - t0, 1),
        "passed": len(findings) == 0,
    }
    if progress:
        print(f"[audit] {info.name}: checked {n} frames at {sample_fps:g} fps, "
              f"findings={len(findings)} -> {'PASS' if report['passed'] else 'REVIEW'}", flush=True)
    return report


def save_audit_report(report: dict[str, Any], cfg: dict[str, Any], name: str | None = None) -> Path:
    d = work_dir(cfg) / "audits"
    d.mkdir(parents=True, exist_ok=True)
    stem = name or Path(report["output"]).stem
    p = d / f"{stem}.json"
    p.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return p
