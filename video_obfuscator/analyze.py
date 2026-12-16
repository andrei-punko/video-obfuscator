from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .config import work_dir
from .faces import FaceGeometry, build_tracks, make_face_detector
from .media import iter_frames
from .ocr import OcrEngine, TextBox
from .probe import VideoInfo, probe_video
from .textmask import TextPolicy, bridge_mask_intervals

PLAN_VERSION = 1


def _box_iou(a: TextBox, b: TextBox) -> float:
    ix0, iy0 = max(a.x0, b.x0), max(a.y0, b.y0)
    ix1, iy1 = min(a.x1, b.x1), min(a.y1, b.y1)
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    return inter / max(1e-9, a.w * a.h + b.w * b.h - inter)


def _dedupe_boxes(boxes: list[TextBox], iou_thr: float = 0.40) -> list[TextBox]:
    # Prefer boxes with more text (the crop pass often reads a whole caption
    # where the full-frame pass saw only a fragment) and then higher score.
    order = sorted(boxes, key=lambda b: (len(b.text.strip()), b.score), reverse=True)
    kept: list[TextBox] = []
    for b in order:
        if any(_box_iou(b, k) >= iou_thr for k in kept):
            continue
        kept.append(b)
    return kept


def _caption_probe_boxes(
    engine: OcrEngine,
    frame: np.ndarray,
    faces: list[tuple[float, float, float, float, float]],
) -> list[TextBox]:
    """OCR on 2x-upscaled regions around detected faces.

    Platform name captions are ~10 px high in 1080p and sit at the edge of a
    participant tile, often over low-contrast video.  These crops catch the
    small labels that a full-frame pass misses.
    """
    H, W = frame.shape[:2]
    out: list[TextBox] = []
    for (fx0, fy0, fx1, fy1, _score) in faces:
        fw, fh = max(1.0, fx1 - fx0), max(1.0, fy1 - fy0)
        left = min(2.4 * fw, 560.0)
        right = min(1.2 * fw, 260.0)
        top = min(0.4 * fh, 80.0)
        bottom = min(2.4 * fh, 280.0)
        rx0 = int(max(0, np.floor(fx0 - left)))
        ry0 = int(max(0, np.floor(fy0 - top)))
        rx1 = int(min(W, np.ceil(fx1 + right)))
        ry1 = int(min(H, np.ceil(fy1 + bottom)))
        rw, rh = rx1 - rx0, ry1 - ry0
        if rw < 24 or rh < 24:
            continue
        scale = 2.0 if max(rw, rh) <= 1100 else 1.25
        scale = min(scale, 2400.0 / max(rw, rh))
        if scale <= 1.01:
            continue
        roi = frame[ry0:ry1, rx0:rx1]
        up = cv2.resize(roi, (int(round(rw * scale)), int(round(rh * scale))), interpolation=cv2.INTER_CUBIC)
        for b in engine.read(up):
            out.append(TextBox(
                b.x0 / scale + rx0, b.y0 / scale + ry0,
                b.x1 / scale + rx0, b.y1 / scale + ry0,
                b.text, b.score,
            ))
    return out


def _dedupe_candidates(cands: list[Any]) -> list[Any]:
    seen: set[tuple[int, int, int, int]] = set()
    out: list[Any] = []
    for c in cands:
        key = tuple(int(round(float(v))) for v in c.box)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def _fmt_sec(value: float) -> str:
    """Compact seconds label that keeps sub-second precision when present."""
    if abs(value - round(value)) < 1e-6:
        return f"{int(round(value))}s"
    return f"{value:.2f}".rstrip("0").rstrip(".") + "s"


def clip_name(stem: str, start: float, duration: float | None) -> str:
    if not start and duration is None:
        return stem
    a = _fmt_sec(float(start))
    if duration is not None:
        b = _fmt_sec(float(duration))
        return f"{stem}__{a}_{b}"
    return f"{stem}__from_{a}"


def plan_path_for(cfg: dict[str, Any], stem: str, start: float = 0.0, duration: float | None = None) -> Path:
    return work_dir(cfg) / "plans" / f"{clip_name(stem, start, duration)}.json"


def analyze_video(
    path: str | Path,
    cfg: dict[str, Any],
    *,
    start: float = 0.0,
    duration: float | None = None,
    face_fps: float | None = None,
    ocr_fps: float | None = None,
    enable_text: bool | None = None,
    plan_out: str | Path | None = None,
    progress: bool = True,
) -> dict[str, Any]:
    configure_face = make_face_detector
    t_start = time.time()
    video_path = Path(path)
    info: VideoInfo = probe_video(video_path)
    clip_duration = float(duration) if duration else max(0.0, info.duration - start)
    end_abs = start + clip_duration

    s = cfg["sampling"]
    face_fps = float(face_fps or s.get("face_fps", 3.0))
    ocr_fps = float(ocr_fps or s.get("ocr_fps", 1.0))
    text_on = bool(cfg["text"].get("enabled", True)) if enable_text is None else bool(enable_text)
    if not text_on:
        ocr_fps = 0.0
    sample_fps = max(face_fps, ocr_fps)
    if sample_fps <= 0:
        raise ValueError("At least one analysis stream must be enabled")
    face_stride = max(1, int(round(sample_fps / face_fps))) if face_fps > 0 else 0
    ocr_stride = max(1, int(round(sample_fps / ocr_fps))) if ocr_fps > 0 else 0
    tiled_every = max(1, int(s.get("tiled_every", 3)))

    face_detector = configure_face(cfg)
    ocr_engine: OcrEngine | None = None
    policy = TextPolicy(cfg)
    # Safe overlap window: a mask observed in sample k stays active until
    # sample k+1 has been analysed, and the next sample's masks are already
    # active one full sampling step earlier.  For OCR at 1 fps every interval
    # therefore uses the UNION of the masks from both neighbouring samples.
    # Switching at midpoints leaks content that disappears between samples.
    ocr_step = (1.0 / ocr_fps) if ocr_fps > 0 else 0.0
    half_window = ocr_step if (text_on and cfg["text"].get("add_half_window", True)) else 0.0
    text_hold_after = 0.75 * ocr_step if not cfg["text"].get("add_half_window", True) else 0.0

    face_samples: list[tuple[float, list[tuple[float, float, float, float, float]]]] = []
    text_masks: list[dict[str, Any]] = []
    region_masks: list[dict[str, Any]] = []
    known_names: set[str] = set()
    url_tokens: set[str] = set()
    n_frames = 0
    n_face_dets = 0
    batch: list[tuple[float, Any, bool]] = []
    BATCH = 4
    last_log = time.time()
    w, h = info.width, info.height

    def flush_faces() -> None:
        nonlocal n_face_dets
        if not batch:
            return
        # Split the pending batch into tiled and non-tiled groups.
        for flag in (False, True):
            group = [(t, f) for (t, f, tf) in batch if tf == flag]
            if not group:
                continue
            results = face_detector.detect_batch([f for _, f in group], tiled=flag)
            for (t, _), dets in zip(group, results):
                face_samples.append((t, dets))
                n_face_dets += len(dets)
        batch.clear()

    if text_on and ocr_engine is None:
        ocr_engine = OcrEngine(cuda=True)
        ocr_engine.warmup()

    if progress:
        print(f"[analyze] {info.name}: {clip_duration/60:.1f} min, {w}x{h}@{info.fps:.2f}, "
              f"sample {sample_fps:g} fps (faces {face_fps:g}, ocr {ocr_fps:g}), text={text_on}", flush=True)

    for idx, frame in enumerate(iter_frames(video_path, w, h, fps=sample_fps, start=start, duration=clip_duration)):
        t = idx / sample_fps
        if t > clip_duration + 1e-6:
            break
        n_frames += 1
        is_ocr_frame = bool(ocr_stride and idx % ocr_stride == 0 and ocr_engine is not None)
        ocr_faces: list[tuple[float, float, float, float, float]] = []
        is_face_frame = bool(face_stride and idx % face_stride == 0)
        face_idx = idx // face_stride if is_face_frame else 0
        use_tiles = bool(is_face_frame and face_idx % tiled_every == 0)
        if is_ocr_frame:
            # Keep face samples in time order: finish the pending batch, then
            # detect faces on this frame (also needed for caption probes).
            flush_faces()
            if is_face_frame:
                ocr_faces = face_detector.detect(frame, tiled=use_tiles)
                face_samples.append((t, ocr_faces))
                n_face_dets += len(ocr_faces)
        elif is_face_frame:
            batch.append((t, frame.copy(), use_tiles))
            if len(batch) >= BATCH:
                flush_faces()

        if is_ocr_frame and ocr_engine is not None:
            raw_boxes = ocr_engine.read(frame)
            top_limit = 0.12 * h
            cands: list[Any] = []
            cands.extend(policy.url_candidates([b for b in raw_boxes if b.cy < top_limit], w, h))
            url_tokens |= policy.extract_url_tokens(raw_boxes)
            cands.extend(policy.token_candidates(raw_boxes, w, h, url_tokens))
            cands.extend(policy.contact_candidates(raw_boxes, w, h))
            if ocr_faces:
                # Full-frame OCR finds captions on camera-off tiles; zoomed
                # probes around faces catch small labels at tile edges.  A
                # full-frame caption must sit below some face so page headers
                # above the participant grid are not treated as captions.
                face_centres_y = [(fy0 + fy1) * 0.5 for (_fx0, fy0, _fx1, fy1, _s) in ocr_faces]
                boxes = [b for b in raw_boxes if any(b.cy > fcy for fcy in face_centres_y)]
                probe_boxes = _caption_probe_boxes(ocr_engine, frame, ocr_faces)
                all_boxes = _dedupe_boxes(boxes + probe_boxes) if probe_boxes else boxes
                name_cands = policy.candidates(all_boxes, w, h)
                cands.extend(name_cands)
                for c in name_cands:
                    known_names.add(" ".join((c.text or "").split()).lower())
            # Names seen on earlier frames stay masked if faces briefly vanish
            # (e.g. a dialog covers the participant tiles and OCR still reads
            # the captions at the edges).
            if known_names:
                cands.extend(policy.known_name_candidates(raw_boxes, w, h, known_names))
            cands = _dedupe_candidates(cands)
            if cfg["text"].get("add_half_window", True):
                ws = max(0.0, t - half_window)
                we = min(clip_duration, t + half_window)
            else:
                ws = t
                we = min(clip_duration, t + text_hold_after)
            if we <= ws:
                we = min(clip_duration, ws + max(0.05, half_window * 2))
            for c in cands:
                d = c.to_dict()
                d.update({"start": round(ws, 3), "end": round(we, 3), "sample_t": round(t, 3)})
                text_masks.append(d)
        if progress and time.time() - last_log > 5.0:
            done = (t / max(clip_duration, 1e-6)) * 100
            print(f"[analyze] {done:5.1f}%  t={t:7.1f}s  faces={n_face_dets}  text_masks={len(text_masks)}", flush=True)
            last_log = time.time()
    flush_faces()
    face_samples.sort(key=lambda x: x[0])

    tracks = build_tracks(face_samples, cfg)
    # Geometry is evaluated here once to validate the plan and count mask boxes.
    geo = FaceGeometry(tracks, cfg, frame_height=h)
    face_tracks = [tr.to_dict() for tr in tracks]

    # The last OCR sample only covers the window around itself.  Extend it to
    # the end of the clip so the tail (up to one sampling step) is not bare.
    if text_masks:
        last_t = max(m.get("sample_t", -1.0) for m in text_masks)
        for m in text_masks:
            if abs(m.get("sample_t", -2.0) - last_t) < 1e-6:
                m["end"] = clip_duration
    if region_masks:
        last_rt = max(r.get("sample_t", -1.0) for r in region_masks)
        for r in region_masks:
            if abs(r.get("sample_t", -2.0) - last_rt) < 1e-6:
                r["end"] = clip_duration

    # Bridge short gaps when OCR misses a repeated label (dialog opened,
    # face occluded, a single low-confidence sample, etc.).
    text_masks = bridge_mask_intervals(text_masks, float(cfg["text"].get("gap_bridge_sec", 3.0)))

    # Clip text masks to [0, clip_duration].
    clipped: list[dict[str, Any]] = []
    for m in text_masks:
        if m["end"] <= 0 or m["start"] >= clip_duration:
            continue
        m["start"] = max(0.0, m["start"])
        m["end"] = min(clip_duration, m["end"])
        if m["end"] > m["start"]:
            clipped.append(m)
    r_clipped: list[dict[str, Any]] = []
    for r in region_masks:
        if r["end"] <= 0 or r["start"] >= clip_duration:
            continue
        r["start"] = max(0.0, r["start"])
        r["end"] = min(clip_duration, r["end"])
        if r["end"] > r["start"]:
            r_clipped.append(r)

    plan: dict[str, Any] = {
        "version": PLAN_VERSION,
        "source": info.to_dict(),
        "clip": {"start": float(start), "duration": float(clip_duration), "end": float(end_abs)},
        "config": {
            "faces": cfg["faces"],
            "text": cfg["text"],
            "sampling": {"face_fps": face_fps, "ocr_fps": ocr_fps, "sample_fps": sample_fps},
        },
        "face_tracks": face_tracks,
        "text_masks": clipped,
        "region_masks": r_clipped,
        "protected_code_samples": [],
        "stats": {
            "frames_sampled": n_frames,
            "face_detections": n_face_dets,
            "face_tracks": len(tracks),
            "text_masks": len(clipped),
            "analysis_sec": round(time.time() - t_start, 2),
            "gpu": _gpu_name_safe(),
        },
    }
    out_path = Path(plan_out) if plan_out else plan_path_for(cfg, video_path.stem, start, duration)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    if progress:
        print(f"[analyze] done in {plan['stats']['analysis_sec']}s -> {out_path} "
              f"(tracks={len(tracks)}, text_masks={len(clipped)})", flush=True)
    return plan


def _gpu_name_safe() -> str:
    try:
        from .runtime import gpu_name

        return gpu_name()
    except Exception:
        return "unknown"


def load_plan(path: str | Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
