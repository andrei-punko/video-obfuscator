"""Post-render verification on the finished video file."""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from typing import Any

from .config import work_dir
from .faces import FaceGeometry, make_face_detector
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
    plan: dict[str, Any] | str | Path | None = None,
    plan_offset: float = 0.0,
) -> dict[str, Any]:
    """Run an independent dense face scan over the rendered file.

    Any detected face outside the planned face masks means the detector sees
    an open face in the output.  When a plan is supplied, detections whose
    centre lies inside a planned face mask are counted as mask artefacts (the
    detector occasionally fires on a dark capsule + toolbar edge) instead of
    as leaks.  Everything outside the planned masks is still reported.
    """
    path = Path(output_path)
    info = probe_video(path)
    det = make_face_detector(cfg)
    det.conf = float(cfg.get("audit", {}).get("conf", 0.20))
    w, h = info.width, info.height
    dur = float(duration) if duration else max(0.0, info.duration - start)
    findings: list[dict[str, Any]] = []
    n = 0
    ignored_artifacts = 0
    geo: FaceGeometry | None = None
    plan_label: str | None = None
    if plan is not None:
        if isinstance(plan, (str, Path)):
            with open(plan, "r", encoding="utf-8") as f:
                pdata = json.load(f)
            plan_label = str(plan)
        else:
            pdata = plan
            plan_label = "dict"
        pc = copy.deepcopy(cfg)
        for key in ("faces", "text"):
            if key in pdata.get("config", {}):
                pc[key] = copy.deepcopy(pdata["config"][key])
        geo = FaceGeometry(pdata.get("face_tracks", []), pc, frame_height=h)
    t0 = time.time()
    frames = iter_frames(path, w, h, fps=sample_fps, start=start, duration=dur)
    batch: list[tuple[float, Any]] = []
    BATCH = 4

    def _inside_planned_mask(t_plan: float, box: tuple[float, ...]) -> bool:
        if geo is None:
            return False
        cx = (box[0] + box[2]) * 0.5
        cy = (box[1] + box[3]) * 0.5
        for (mx0, my0, mx1, my1) in geo.masks_at(t_plan):
            if mx0 - 2 <= cx <= mx1 + 2 and my0 - 2 <= cy <= my1 + 2:
                return True
        return False

    def flush() -> None:
        nonlocal ignored_artifacts
        if not batch:
            return
        res = det.detect_batch([f for _, f in batch], tiled=True)
        for (t_rel, _), ds in zip(batch, res):
            hits = []
            for d in ds:
                if d[4] < conf_threshold:
                    continue
                if _inside_planned_mask(plan_offset + t_rel, d):
                    ignored_artifacts += 1
                else:
                    hits.append(d)
            if hits:
                findings.append({
                    "t": round(start + t_rel, 3),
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
        "plan": plan_label,
        "plan_offset": float(plan_offset),
        "ignored_mask_artifacts": ignored_artifacts,
        "finding_frames": len(findings),
        "findings": findings[:500],
        "elapsed_sec": round(time.time() - t0, 1),
        "passed": len(findings) == 0,
    }
    if progress:
        print(f"[audit] {info.name}: checked {n} frames at {sample_fps:g} fps, "
              f"findings={len(findings)} (ignored mask artifacts={ignored_artifacts}) -> "
              f"{'PASS' if report['passed'] else 'REVIEW'}", flush=True)
    return report


def save_audit_report(report: dict[str, Any], cfg: dict[str, Any], name: str | None = None) -> Path:
    d = work_dir(cfg) / "audits"
    d.mkdir(parents=True, exist_ok=True)
    stem = name or Path(report["output"]).stem
    p = d / f"{stem}.json"
    p.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return p
