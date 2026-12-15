from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .analyze import clip_name, load_plan
from .config import work_dir
from .faces import FaceGeometry, draw_face_masks
from .mask_utils import draw_rounded_mask, fill_rect
from .media import grab_frame


def apply_plan_to_frame(
    frame: np.ndarray,
    t: float,
    plan: dict[str, Any],
    cfg: dict[str, Any],
    *,
    geo: FaceGeometry | None = None,
    draw_text: bool = True,
    draw_faces: bool = True,
    draw_boxes: bool = False,
) -> tuple[np.ndarray, int, int]:
    out = frame.copy()
    h, w = out.shape[:2]
    pc = copy.deepcopy(cfg)
    for key in ("faces", "text"):
        if key in plan.get("config", {}):
            pc[key] = copy.deepcopy(plan["config"][key])
    geo = geo or FaceGeometry(plan.get("face_tracks", []), pc, frame_height=h)
    tf = tuple(pc["text"].get("fill_color_rgb", [43, 46, 54]))
    n_text = 0
    if draw_text:
        for m in list(plan.get("text_masks", [])) + list(plan.get("region_masks", [])):
            if float(m.get("start", 0.0)) <= t < float(m.get("end", 0.0)):
                x0, y0, x1, y1 = m["box"]
                fill_rect(out, (x0, y0, x1, y1), rgb=tf)
                if draw_boxes:
                    cv2.rectangle(out, (int(x0), int(y0)), (int(x1), int(y1)), (0, 220, 255), 1)
                n_text += 1
    n_faces = 0
    if draw_faces:
        masks = geo.masks_with_styles_at(t)
        if masks:
            draw_face_masks(out, masks, pc)
            if draw_boxes:
                for (x0, y0, x1, y1), _style in masks:
                    cv2.rectangle(out, (int(x0), int(y0)), (int(x1), int(y1)), (0, 255, 0), 2)
            n_faces = len(masks)
    return out, n_faces, n_text


def _label(img: np.ndarray, text: str, scale: float = 0.62) -> np.ndarray:
    pad = 6
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    bar = np.zeros((th + pad * 2 + 4, img.shape[1], 3), dtype=np.uint8)
    bar[:] = (24, 24, 24)
    cv2.putText(bar, text, (8, th + pad), cv2.FONT_HERSHEY_SIMPLEX, scale, (120, 235, 255), 1, cv2.LINE_AA)
    return np.vstack([img, bar])


def make_review_sheets(
    plan_or_path: dict[str, Any] | str | Path,
    cfg: dict[str, Any],
    *,
    interval: float = 30.0,
    cols: int = 3,
    thumb_width: int = 640,
    out_dir: str | Path | None = None,
    max_sheets: int | None = None,
    progress: bool = True,
    sub_start: float = 0.0,
    sub_duration: float | None = None,
) -> list[Path]:
    plan = load_plan(plan_or_path) if isinstance(plan_or_path, (str, Path)) else plan_or_path
    info = plan["source"]
    clip = plan.get("clip", {"start": 0.0, "duration": info["duration"]})
    c_start, c_dur = float(clip["start"]), float(clip["duration"])
    w, h = int(info["width"]), int(info["height"])
    pc = copy.deepcopy(cfg)
    for key in ("faces", "text"):
        if key in plan.get("config", {}):
            pc[key] = copy.deepcopy(plan["config"][key])
    geo = FaceGeometry(plan.get("face_tracks", []), pc, frame_height=h)

    # Optional sub-range inside the plan, in plan-clip-relative seconds.  The
    # displayed timestamps stay relative to the plan clip so they match plan
    # times used by mask-region/allow-box.
    s0 = max(0.0, min(c_dur, float(sub_start or 0.0)))
    s1 = c_dur if sub_duration is None else min(c_dur, s0 + max(0.0, float(sub_duration)))
    if s1 <= s0:
        raise ValueError("Empty review range")

    stem = Path(info["name"]).stem
    rdir = Path(out_dir) if out_dir else work_dir(cfg) / "reviews" / clip_name(stem, c_start + s0, s1 - s0)
    rdir.mkdir(parents=True, exist_ok=True)

    times: list[float] = []
    t = s0
    while t < s1:
        times.append(round(t, 3))
        t += interval
    if s1 > s0 and (not times or times[-1] < s1 - 1.0):
        times.append(round(max(s0, s1 - 0.5), 3))
    # Add times around layout/activity changes: whenever active face count or text mask count changes.
    events: list[float] = []
    prev_sig = None
    step = max(0.25, min(2.0, interval / 10.0))
    n_steps = int((s1 - s0) / step) + 1
    grid = [s0 + i * step for i in range(n_steps)]
    # O(n log n + grid) sweep instead of scanning all masks for every grid step
    # (a full-length plan can contain >100k text mask intervals).
    all_masks = list(plan.get("text_masks", [])) + list(plan.get("region_masks", []))
    starts = sorted(float(m.get("start", 0.0)) for m in all_masks)
    ends = sorted(float(m.get("end", 0.0)) for m in all_masks)
    si = ei = 0
    for t in grid:
        nf = len(geo.masks_at(t))
        while si < len(starts) and starts[si] <= t:
            si += 1
        while ei < len(ends) and ends[ei] <= t:
            ei += 1
        nt = si - ei
        sig = (nf, nt)
        if prev_sig is not None and sig != prev_sig:
            events.append(round(t + 0.15, 3))
        prev_sig = sig
    # Keep event list manageable: sample evenly if there are many.
    if len(events) > 24:
        idxs = np.linspace(0, len(events) - 1, 24).round().astype(int)
        events = sorted({events[i] for i in idxs})
    for et in events:
        if s0 <= et < s1 and all(abs(et - x) > 1.0 for x in times):
            times.append(et)
    times = sorted({min(max(x, s0), max(s0, s1 - 0.01)) for x in times if s0 <= x < s1} or {s0})

    th = int(round(thumb_width * h / w / 2)) * 2
    pairs: list[np.ndarray] = []
    for tt in times:
        orig = grab_frame(info["path"], tt, w, h, start_offset=c_start)
        if orig is None:
            continue
        masked, nf, nt = apply_plan_to_frame(orig, tt, plan, pc, geo=geo)
        o = cv2.resize(orig, (thumb_width, th), interpolation=cv2.INTER_AREA)
        m = cv2.resize(masked, (thumb_width, th), interpolation=cv2.INTER_AREA)
        row = np.hstack([o, m])
        row = _label(row, f"t={tt:7.1f}s   faces masked={nf}   text boxes={nt}", scale=0.55)
        pairs.append(row)

    sheet_paths: list[Path] = []
    per_sheet = cols
    for si in range(0, len(pairs), per_sheet):
        chunk = pairs[si:si + per_sheet]
        # One pair per row (original | masked); cols rows per sheet.
        sheet = np.vstack(chunk)
        p = rdir / f"sheet_{si//per_sheet + 1:02d}.jpg"
        # cv2.imwrite does not accept non-ASCII paths on Windows; encode in memory instead.
        ok, enc = cv2.imencode(".jpg", sheet, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        if ok:
            p.write_bytes(enc.tobytes())
        sheet_paths.append(p)
        if max_sheets is not None and len(sheet_paths) >= max_sheets:
            break
    if progress:
        print(f"[review] {len(times)} timestamps -> {len(sheet_paths)} sheets in {rdir}", flush=True)
    return sheet_paths
