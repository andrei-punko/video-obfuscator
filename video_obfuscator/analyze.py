from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .code_guard import analyze_code
from .config import work_dir
from .faces import FaceGeometry, build_tracks, make_face_detector
from .media import iter_frames
from .ocr import OcrEngine, TextBox
from .probe import VideoInfo, probe_video
from .textmask import TextPolicy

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


def _rescale_boxes(boxes: list[TextBox], scale: float) -> list[TextBox]:
    return [TextBox(b.x0 / scale, b.y0 / scale, b.x1 / scale, b.y1 / scale, b.text, b.score) for b in boxes]


def _needs_second_scale(
    candidates: list[Any], w: int, h: int, policy: TextPolicy
) -> bool:
    """Decide whether a 1.5x full-frame OCR pass is worth its cost.

    The second pass is for dense non-code text (documents, chats, large name
    cards), where the 1x detector occasionally misses a whole line.  Plain
    code-share frames do not pay for it: only a few UI captions lie outside
    protected code there.
    """
    content = 0
    for c in candidates:
        x0, y0, x1, y1 = c.box
        cy = (y0 + y1) * 0.5
        if cy < 0.10 * h or cy > 0.965 * h:
            continue
        if len(c.text.strip()) < 4:
            continue
        if (x1 - x0) >= 0.20 * w:
            return True
        content += 1
    return content >= 6


_CHAT_HEADER_RE = re.compile(r"\bto\s+(?:everyone|all)\b|\u2192", re.I)


def _chat_avatar_probe_boxes(
    engine: OcrEngine,
    frame: np.ndarray,
    candidates: list[Any],
) -> list[TextBox]:
    """Catch small initials avatars next to chat headers.

    Video-call chat headers ("Name to Everyone") have a 28 px avatar to the
    left with 1-2 white initials; the full-frame OCR pass regularly misses
    those tiny glyphs.  A 2x crop around the header reads them reliably.
    """
    H, W = frame.shape[:2]
    out: list[TextBox] = []
    seen: list[tuple[float, float, float, float]] = []
    for c in candidates:
        if not _CHAT_HEADER_RE.search(c.text or ""):
            continue
        x0, y0, x1, y1 = [float(v) for v in c.box]
        if any(abs(x0 - sx) < 30 and abs(y0 - sy) < 20 for sx, sy, _, _ in seen):
            continue
        seen.append((x0, y0, x1, y1))
        h = max(12.0, y1 - y0)
        rx0 = int(max(0, x0 - max(80.0, 3.2 * h)))
        ry0 = int(max(0, y0 - 0.8 * h))
        rx1 = int(min(W, x1 + 10))
        ry1 = int(min(H, y1 + 2.6 * h))
        rw, rh = rx1 - rx0, ry1 - ry0
        if rw < 20 or rh < 20:
            continue
        scale = 2.0
        up = cv2.resize(frame[ry0:ry1, rx0:rx1], (int(rw * scale), int(rh * scale)), interpolation=cv2.INTER_CUBIC)
        for b in engine.read(up):
            out.append(TextBox(b.x0 / scale + rx0, b.y0 / scale + ry0,
                               b.x1 / scale + rx0, b.y1 / scale + ry0, b.text, b.score))
    return out


def _caption_probe_boxes(
    engine: OcrEngine,
    frame: np.ndarray,
    faces: list[tuple[float, float, float, float, float]],
) -> list[TextBox]:
    """Second OCR pass on 2x-upscaled regions around detected faces.

    Platform name captions are ~10 px high in 1080p and sit at the edge of a
    participant tile, often over low-contrast video.  The full-frame pass
    regularly misses them; an enlarged crop around each face catches them.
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
    protected_code_boxes: list[dict[str, Any]] = []
    _time_re = re.compile(r"^\d{1,2}:\d{2}(?:\s*[APap][Mm])?$")
    _date_re = re.compile(r"^\d{1,2}[./]\d{1,2}[./]\d{2,4}$")

    def auto_regions(boxes: list[TextBox], ws: float, we: float, sample_t: float) -> list[dict[str, Any]]:
        """Whole-band masks for browser chrome and the Windows taskbar.

        Public mode should not rely on OCR catching every tiny profile icon or
        tab favicon.  When a desktop browser share or taskbar is detected, the
        whole chrome/taskbar band is covered for this OCR window.  Code lives
        below the browser chrome and above the taskbar, so it stays readable.
        """
        regs: list[dict[str, Any]] = []
        top_urls = [b for b in boxes if b.x0 < 0.55 * w and b.cy < 0.105 * h and policy.is_url(b.text)]
        if top_urls:
            relevant = [b for b in boxes if b.cy < 0.105 * h]
            bottom = int(np.ceil(max(b.y1 for b in relevant + top_urls))) + 8
            bottom = max(bottom, int(np.ceil(max(b.y1 for b in top_urls))) + 8)
            bottom = int(min(bottom, 0.125 * h))
            if bottom >= 24:
                regs.append({"start": ws, "end": we, "box": [0, 0, int(w), bottom], "kind": "browser_chrome", "sample_t": sample_t})
        taskbar_hits = []
        for b in boxes:
            if b.cy < 0.93 * h:
                continue
            t = b.text.strip()
            if _time_re.match(t) or _date_re.match(t) or t.lower() in {"search", "поиск", "eng", "рус", "рус"}:
                taskbar_hits.append(b)
        if taskbar_hits:
            top = int(round(0.957 * h))
            regs.append({"start": ws, "end": we, "box": [0, top, int(w), int(h)], "kind": "taskbar", "sample_t": sample_t})
        return regs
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
            boxes = ocr_engine.read(frame)
            probe_boxes = _caption_probe_boxes(ocr_engine, frame, ocr_faces) if ocr_faces else []
            all_boxes = _dedupe_boxes(boxes + probe_boxes) if probe_boxes else boxes
            protection = analyze_code(all_boxes)
            cands = policy.candidates(all_boxes, protection, w, h)
            if _needs_second_scale(cands, w, h, policy):
                # 1.5x pass catches low-contrast/long document lines that the 1x
                # detector drops.  Merge and re-evaluate code protection on the union.
                up = cv2.resize(frame, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
                boxes_hi = _rescale_boxes(ocr_engine.read(up), 1.5)
                all_boxes = _dedupe_boxes(all_boxes + boxes_hi)
                protection = analyze_code(all_boxes)
                cands = policy.candidates(all_boxes, protection, w, h)
            # Chat headers can have tiny initials avatars beside them that no
            # full-frame scale catches; probe those headers specifically.
            if any(_CHAT_HEADER_RE.search(c.text or "") for c in cands):
                extra = _chat_avatar_probe_boxes(ocr_engine, frame, cands)
                if extra:
                    all_boxes = _dedupe_boxes(all_boxes + extra)
                    protection = analyze_code(all_boxes)
                    cands = policy.candidates(all_boxes, protection, w, h)
            boxes = all_boxes
            cands = policy.candidates(boxes, protection, w, h)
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
            for reg in auto_regions(boxes, round(ws, 3), round(we, 3), round(t, 3)):
                region_masks.append(reg)
            for i in protection.protected:
                b = boxes[i]
                protected_code_boxes.append({"t": round(t, 3), "box": [round(b.x0), round(b.y0), round(b.x1), round(b.y1)]})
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
        "protected_code_samples": protected_code_boxes[:2000],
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
