"""Face detection, tracking and per-frame mask geometry."""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .config import models_dir
from .runtime import configure_runtime, cuda_available
from .mask_utils import draw_rounded_mask, pixelate_capsule


def make_tiles(w: int, h: int, nx: int = 3, ny: int = 3, overlap: float = 0.06) -> list[tuple[int, int, int, int]]:
    """Overlapping 3x3 tile rectangles covering the frame.

    Upscaling each tile for the detector is what catches small faces in
    webcam overlays and 6-way galleries, including faces looking down or
    turned away that the full-frame pass misses.  A 3x3 grid (rather than 2x2)
    sees a small top-right webcam overlay at 0.8 confidence instead of missing
    it or producing 0.1-confidence partial boxes.
    """
    tw = int(math.ceil(w / nx * (1.0 + overlap)))
    th = int(math.ceil(h / ny * (1.0 + overlap)))
    tw, th = min(w, tw), min(h, th)
    xs = sorted({int(round(i * (w - tw) / max(1, nx - 1))) for i in range(nx)})
    ys = sorted({int(round(j * (h - th) / max(1, ny - 1))) for j in range(ny)})
    return [(x, y, x + tw, y + th) for y in ys for x in xs]


def _nms(
    dets: list[tuple[float, float, float, float, float]],
    iou_thr: float = 0.30,
    contain_thr: float = 0.50,
    top_k: int = 100,
) -> list[tuple[float, float, float, float, float]]:
    """Greedy NMS that also merges "same face, tighter/looser box" duplicates.

    Full-frame and tiled passes (or two YOLO anchors) sometimes return a tight
    face box and a taller face+neck box for the same person.  Their IoU can be
    only ~0.35, while the intersection covers >60% of the smaller box.
    """
    if not dets:
        return []

    def _same_face(a, b) -> bool:
        ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
        ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
        if inter <= 0:
            return False
        aa = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
        ba = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
        # Never union boxes of very different scale.  Otherwise a low-confidence
        # tile false positive spanning half a window can swallow a real face and
        # produce a giant mask.
        if max(aa, ba) / min(aa, ba) > 2.2:
            return False
        iou = inter / max(1e-9, aa + ba - inter)
        contain = inter / min(aa, ba)
        return iou >= iou_thr or contain >= contain_thr

    # Cluster duplicate detections and replace each cluster by the union box.
    # Taking the union is important: if one anchor found only the lower face
    # and another found the whole head, the mask must cover the whole head,
    # not just the highest-scoring tight box.
    clusters: list[list[tuple[float, float, float, float, float]]] = []
    for d in dets:
        hits = [i for i, cl in enumerate(clusters) if any(_same_face(d, m) for m in cl)]
        if not hits:
            clusters.append([d])
        else:
            first = hits[0]
            clusters[first].append(d)
            for i in reversed(hits[1:]):
                clusters[first].extend(clusters.pop(i))
    merged: list[tuple[float, float, float, float, float]] = []
    for cl in clusters:
        merged.append((
            min(m[0] for m in cl), min(m[1] for m in cl),
            max(m[2] for m in cl), max(m[3] for m in cl),
            max(m[4] for m in cl),
        ))
    merged.sort(key=lambda d: d[4], reverse=True)
    return merged[:top_k]


@dataclass
class FaceDetector:
    model_path: Path
    img_size: int = 960
    conf: float = 0.20
    iou: float = 0.50
    device: str = "cuda:0"
    tiled: bool = True
    tile_conf: float = 0.08

    def __post_init__(self) -> None:
        configure_runtime()
        from ultralytics import YOLO

        self.model = YOLO(str(self.model_path))
        use_cuda = cuda_available() and self.device.startswith("cuda")
        self.device = "cuda:0" if use_cuda else "cpu"
        try:
            self.model.to(self.device)
        except Exception:
            self.device = "cpu"
        import contextlib
        import io

        with contextlib.redirect_stdout(io.StringIO()):
            self.model.fuse()

    def _predict(self, frames: list[np.ndarray], conf: float):
        kwargs: dict[str, Any] = dict(
            imgsz=self.img_size, conf=conf, iou=self.iou, verbose=False,
            device=0 if self.device.startswith("cuda") else "cpu", max_det=100,
            quantize="fp16" if self.device.startswith("cuda") else None,
        )
        try:
            return self.model.predict(frames, **kwargs)
        except (TypeError, ValueError):
            kwargs.pop("quantize", None)
            kwargs["half"] = self.device.startswith("cuda")
            return self.model.predict(frames, **kwargs)

    @staticmethod
    def _extract(results, offsets: list[tuple[float, float]] | None = None) -> list[list[tuple[float, float, float, float, float]]]:
        out: list[list[tuple[float, float, float, float, float]]] = []
        for idx, r in enumerate(results):
            ox, oy = offsets[idx] if offsets else (0.0, 0.0)
            b = r.boxes
            if b is None or len(b) == 0:
                out.append([])
                continue
            xyxy = b.xyxy.detach().float().cpu().numpy()
            confs = b.conf.detach().float().cpu().numpy()
            out.append([
                (float(x[0]) + ox, float(x[1]) + oy, float(x[2]) + ox, float(x[3]) + oy, float(c))
                for x, c in zip(xyxy, confs)
            ])
        return out

    def detect_batch(self, frames: list[np.ndarray], *, tiled: bool | None = None) -> list[list[tuple[float, float, float, float, float]]]:
        if not frames:
            return []
        use_tiles = self.tiled if tiled is None else tiled
        full = self._extract(self._predict(frames, self.conf))
        if not use_tiles:
            return full
        # All tiles of one frame go through the detector in batches of up to 9.
        merged: list[list[tuple[float, float, float, float, float]]] = []
        for fi, frame in enumerate(frames):
            h, w = frame.shape[:2]
            rects = make_tiles(w, h)
            tiles = [frame[y0:y1, x0:x1].copy() for (x0, y0, x1, y1) in rects]
            tile_res: list[tuple[float, float, float, float, float]] = []
            for j in range(0, len(tiles), 9):
                chunk = tiles[j:j + 9]
                offs = [(float(rects[j + k][0]), float(rects[j + k][1])) for k in range(len(chunk))]
                res = self._extract(self._predict(chunk, self.tile_conf), offs)
                for k, rr in enumerate(res):
                    rect = rects[j + k]
                    tx0, ty0, tx1, ty1 = rect
                    tile_area = max(1.0, float((tx1 - tx0) * (ty1 - ty0)))
                    for d in rr:
                        bx0, by0, bx1, by1, conf = d
                        if bx1 - bx0 < 12 or by1 - by0 < 12:
                            continue
                        margin = 2.0
                        # A face cut by an internal tile border is seen whole in
                        # the overlapping neighbour tile.  Partial boxes are the
                        # main source of duplicate tracks and bad unions.
                        touches_internal = (
                            (tx0 > 0 and bx0 <= tx0 + margin)
                            or (tx1 < w and bx1 >= tx1 - margin)
                            or (ty0 > 0 and by0 <= ty0 + margin)
                            or (ty1 < h and by1 >= ty1 - margin)
                        )
                        if touches_internal:
                            continue
                        # Low-confidence boxes covering a huge part of a tile are
                        # window/UI false positives, not faces.
                        area_frac = (bx1 - bx0) * (by1 - by0) / tile_area
                        if conf < 0.5 and area_frac > 0.25:
                            continue
                        tile_res.append(d)
            all_dets = full[fi] + tile_res
            all_dets = [d for d in all_dets if (d[2] - d[0]) >= 12 and (d[3] - d[1]) >= 12]
            merged.append(_nms(all_dets))
        return merged

    def detect(self, frame: np.ndarray, *, tiled: bool | None = None) -> list[tuple[float, float, float, float, float]]:
        return self.detect_batch([frame], tiled=tiled)[0]


def _iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    ax0, ay0, ax1, ay1 = a[:4]
    bx0, by0, bx1, by1 = b[:4]
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(0.0, ax1 - ax0) * max(0.0, ay1 - ay0)
    area_b = max(0.0, bx1 - bx0) * max(0.0, by1 - by0)
    return inter / max(1e-9, area_a + area_b - inter)


@dataclass
class FaceTrack:
    track_id: int
    samples: list[list[float]] = field(default_factory=list)  # [t, x0, y0, x1, y1, score]

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.track_id, "samples": [[round(v, 4) for v in s] for s in self.samples]}


def build_tracks(
    sampled: list[tuple[float, list[tuple[float, float, float, float, float]]]],
    cfg: dict[str, Any],
) -> list[FaceTrack]:
    """Associate detections across sampled frames into simple greedy-IoU tracks."""
    fcfg = cfg["faces"]
    max_gap = float(fcfg.get("max_gap_sec", 1.5))
    min_box = float(fcfg.get("min_box_px", 14))
    tracks: list[FaceTrack] = []
    active: list[FaceTrack] = []
    next_id = 1

    for t, dets in sampled:
        dets = [d for d in dets if (d[2] - d[0]) >= min_box and (d[3] - d[1]) >= min_box]
        active = [tr for tr in active if t - tr.samples[-1][0] <= max_gap + 0.25]
        pairs: list[tuple[float, int, int]] = []
        for ti, tr in enumerate(active):
            last = tr.samples[-1]
            lb = (last[1], last[2], last[3], last[4])
            for di, d in enumerate(dets):
                iou = _iou(lb, d)
                if iou >= 0.15:
                    pairs.append((iou, ti, di))
        pairs.sort(reverse=True)
        used_t: set[int] = set()
        used_d: set[int] = set()
        for iou, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            d = dets[di]
            active[ti].samples.append([t, d[0], d[1], d[2], d[3], d[4]])
        for di, d in enumerate(dets):
            if di in used_d:
                continue
            tr = FaceTrack(track_id=next_id, samples=[[t, d[0], d[1], d[2], d[3], d[4]]])
            next_id += 1
            tracks.append(tr)
            active.append(tr)

    # A single low-confidence blip is usually texture/icon noise.  Keep single
    # sample tracks only if the detector was reasonably confident.
    kept: list[FaceTrack] = []
    for tr in tracks:
        if len(tr.samples) >= 2 or max(s[5] for s in tr.samples) >= 0.30:
            kept.append(tr)
    for new_id, tr in enumerate(kept, 1):
        tr.track_id = new_id
    return kept


class FaceGeometry:
    """Evaluate tracked faces and produce mask boxes at arbitrary frame times."""

    def __init__(
        self,
        tracks: list[dict[str, Any]] | list[FaceTrack],
        cfg: dict[str, Any],
        frame_height: int = 1080,
    ) -> None:
        self.frame_height = float(frame_height or 1080)
        self.tracks = []
        self.static_ids: set[int] = set()
        for tr in tracks:
            if isinstance(tr, FaceTrack):
                d = tr.to_dict()
            else:
                d = tr
            samples = sorted(d.get("samples", []), key=lambda s: s[0])
            if samples:
                self.tracks.append({"id": d.get("id", 0), "samples": samples, "ts": [float(s[0]) for s in samples]})
                # Static profiles: circular split-screen portraits and profile photos
                # (photo avatars in call galleries) do not move at all.  For
                # those, cover the whole avatar disc instead of only the face.
                if len(samples) >= 3:
                    ws = [(s[3] - s[1]) for s in samples]
                    hs = [(s[4] - s[2]) for s in samples]
                    cxs = [(s[1] + s[3]) * 0.5 for s in samples]
                    cys = [(s[2] + s[4]) * 0.5 for s in samples]
                    mw = sorted(ws)[len(ws) // 2]
                    mh = sorted(hs)[len(hs) // 2]
                    dx = max(cxs) - min(cxs)
                    dy = max(cys) - min(cys)
                    static = dx <= max(3.0, 0.04 * mw) and dy <= max(3.0, 0.04 * mh) and mw <= 145.0
                    if static:
                        self.static_ids.add(int(d.get("id", 0)))
        f = cfg["faces"]
        self.expand_l = float(f.get("expand_left", 0.38))
        self.expand_r = float(f.get("expand_right", 0.38))
        self.expand_t = float(f.get("expand_top", 0.50))
        self.expand_b = float(f.get("expand_bottom", 0.65))
        self.min_pad = float(f.get("min_pad_px", 6))
        self.hold = float(f.get("hold_sec", 0.35))
        self.max_gap = float(f.get("max_gap_sec", 1.5))
        # Optional offline stabilisation of live face masks.  Disabled when
        # smooth_sec is absent/0 (unit tests and old plans keep the old path).
        self.smooth_sec = float(f.get("smooth_sec", 0.0) or 0.0)
        self.smooth_pad = float(f.get("smooth_pad", 0.02) or 0.0)
        self.smooth_max_samples = max(1, int(f.get("smooth_max_samples", 8) or 8))
        # Maximum relative shrink of a mask radius per second.  Growth is
        # immediate (new pose must be covered); shrinking is relaxed so the
        # mask does not pulse after every brief head movement.
        self.smooth_shrink_rate = float(f.get("smooth_shrink_rate", 0.35) or 0.0)
        self._prepare_smoothing()

    def _prepare_smoothing(self) -> None:
        """Turn jittery per-sample face boxes into steady, covering capsules.

        For every sample we take a centred time window and build one box that:
        * is centred on the window-averaged face centre (smooth motion);
        * is large enough to contain every expanded face box in the window
          (union coverage, so smoothing can never expose a face);
        * changes size only when a larger/smaller extreme enters/leaves the
          window, which removes the per-sample "breathing".
        """
        if self.smooth_sec <= 0:
            return
        half = self.smooth_sec * 0.5
        for tr in self.tracks:
            tr["smooth"] = None
            if tr["id"] in self.static_ids or len(tr["samples"]) < 2:
                continue
            ts: list[float] = tr["ts"]
            boxes = [self.expand(tuple(s[1:5])) for s in tr["samples"]]
            n = len(boxes)
            smooth_boxes: list[tuple[float, float, float, float]] = []
            for i in range(n):
                lo = i
                while (
                    lo - 1 >= 0
                    and i - (lo - 1) <= self.smooth_max_samples
                    and ts[i] - ts[lo - 1] <= half + 1e-6
                    and (ts[lo] - ts[lo - 1]) <= self.max_gap
                ):
                    lo -= 1
                hi = i
                while (
                    hi + 1 < n
                    and (hi + 1) - i <= self.smooth_max_samples
                    and ts[hi + 1] - ts[i] <= half + 1e-6
                    and (ts[hi + 1] - ts[hi]) <= self.max_gap
                ):
                    hi += 1
                cxs = [(boxes[j][0] + boxes[j][2]) * 0.5 for j in range(lo, hi + 1)]
                cys = [(boxes[j][1] + boxes[j][3]) * 0.5 for j in range(lo, hi + 1)]
                cx = sum(cxs) / len(cxs)
                cy = sum(cys) / len(cys)
                hw = max(
                    abs(cxs[k] - cx) + (boxes[j][2] - boxes[j][0]) * 0.5
                    for k, j in enumerate(range(lo, hi + 1))
                )
                hh = max(
                    abs(cys[k] - cy) + (boxes[j][3] - boxes[j][1]) * 0.5
                    for k, j in enumerate(range(lo, hi + 1))
                )
                hw *= 1.0 + self.smooth_pad
                hh *= 1.0 + self.smooth_pad
                smooth_boxes.append((cx, cy, hw, hh))

            # Relax contraction: forward and backward passes let a peak radius
            # decay by at most smooth_shrink_rate per second, so brief pose
            # changes do not make the capsule pulse.
            if self.smooth_shrink_rate > 0 and n >= 2:
                for dim in (2, 3):
                    vals = [b[dim] for b in smooth_boxes]
                    for i in range(1, n):
                        dt = max(0.0, ts[i] - ts[i - 1])
                        vals[i] = max(vals[i], vals[i - 1] * (1.0 - self.smooth_shrink_rate * dt))
                    for i in range(n - 2, -1, -1):
                        dt = max(0.0, ts[i + 1] - ts[i])
                        vals[i] = max(vals[i], vals[i + 1] * (1.0 - self.smooth_shrink_rate * dt))
                    smooth_boxes = [
                        (b[0], b[1], vals[k] if dim == 2 else b[2], vals[k] if dim == 3 else b[3])
                        for k, b in enumerate(smooth_boxes)
                    ]
            tr["smooth"] = [
                (cx - hw, cy - hh, cx + hw, cy + hh) for (cx, cy, hw, hh) in smooth_boxes
            ]

    def expand(self, raw: tuple[float, float, float, float], *, extra: float = 0.0) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = raw
        w, h = max(1.0, x1 - x0), max(1.0, y1 - y0)
        el = max(self.min_pad, self.expand_l * w) + extra * w
        er = max(self.min_pad, self.expand_r * w) + extra * w
        et = max(self.min_pad, self.expand_t * h) + extra * h
        eb = max(self.min_pad, self.expand_b * h) + extra * h
        return (x0 - el, y0 - et, x1 + er, y1 + eb)

    def masks_at(self, t: float) -> list[tuple[float, float, float, float]]:
        """Expanded mask boxes at time t (seconds)."""
        return [box for box, _style in self.masks_with_styles_at(t)]

    def masks_with_styles_at(self, t: float) -> list[tuple[tuple[float, float, float, float], str]]:
        """Mask boxes at time t with style: ``portrait`` (static avatar disc) or ``face``."""
        out: list[tuple[tuple[float, float, float, float], str]] = []
        for tr in self.tracks:
            ts: list[float] = tr["ts"]
            ss: list[list[float]] = tr["samples"]
            if t < ts[0] - self.hold or t > ts[-1] + self.hold:
                continue
            style = "portrait" if tr["id"] in self.static_ids else "face"
            sm = tr.get("smooth")
            if sm is not None:
                # Stabilised boxes already cover every raw face box in their
                # time window; interpolate/hold them without the old gap-based
                # size wobble.
                if t <= ts[0]:
                    out.append((sm[0], style))
                elif t >= ts[-1]:
                    out.append((sm[-1], style))
                else:
                    i = bisect.bisect_right(ts, t) - 1
                    i = max(0, min(i, len(ts) - 2))
                    t0, t1 = ts[i], ts[i + 1]
                    gap = t1 - t0
                    if gap > self.max_gap:
                        if t - t0 <= self.hold:
                            out.append((sm[i], style))
                        elif t1 - t <= self.hold:
                            out.append((sm[i + 1], style))
                        continue
                    a = (t - t0) / max(gap, 1e-9)
                    out.append((tuple(sm[i][k] * (1.0 - a) + sm[i + 1][k] * a for k in range(4)), style))
                continue
            extra = 0.0
            if t <= ts[0]:
                raw = tuple(ss[0][1:5])
                dist = ts[0] - t
                extra = 0.06 * (dist / max(self.hold, 1e-6))
            elif t >= ts[-1]:
                raw = tuple(ss[-1][1:5])
                dist = t - ts[-1]
                extra = 0.06 * (dist / max(self.hold, 1e-6))
            else:
                i = bisect.bisect_right(ts, t) - 1
                i = max(0, min(i, len(ts) - 2))
                t0, t1 = ts[i], ts[i + 1]
                gap = t1 - t0
                if gap > self.max_gap:
                    # Do not bridge long disappearances.
                    if t - t0 <= self.hold:
                        raw = tuple(ss[i][1:5])
                        extra = 0.05
                    elif t1 - t <= self.hold:
                        raw = tuple(ss[i + 1][1:5])
                        extra = 0.05
                    else:
                        continue
                else:
                    a = (t - t0) / max(gap, 1e-9)
                    raw = tuple(ss[i][k] * (1 - a) + ss[i + 1][k] * a for k in range(1, 5))
                    # Small safety margin proportional to gap length.
                    extra = min(0.05, 0.015 * gap)
            eb = self.expand(raw, extra=extra)
            if tr["id"] in self.static_ids and (raw[2] - raw[0]) <= 145.0:
                # Static portrait/profile photo: replace the capsule by a disc
                # that covers the whole circular avatar (head, hair and edges).
                cx, cy = (eb[0] + eb[2]) * 0.5, (eb[1] + eb[3]) * 0.5
                # Minimum disc radius ~15% of frame height covers a full
                # avatar circle at 1080p even when only the tiny face inside a
                # profile photo was detected.
                half = max(
                    max(eb[2] - eb[0], eb[3] - eb[1]) * 0.58,
                    0.15 * self.frame_height,
                )
                eb = (cx - half, cy - half, cx + half, cy + half)
                style = "portrait"
            out.append((eb, style))
        return out

    def raw_boxes_at(self, t: float) -> list[tuple[float, float, float, float]]:
        """Un-expanded boxes (for audits/review overlays)."""
        out: list[tuple[float, float, float, float]] = []
        for tr in self.tracks:
            ts: list[float] = tr["ts"]
            ss: list[list[float]] = tr["samples"]
            if t < ts[0] - self.hold or t > ts[-1] + self.hold:
                continue
            if t <= ts[0]:
                out.append(tuple(ss[0][1:5]))
            elif t >= ts[-1]:
                out.append(tuple(ss[-1][1:5]))
            else:
                i = max(0, min(bisect.bisect_right(ts, t) - 1, len(ts) - 2))
                t0, t1 = ts[i], ts[i + 1]
                a = (t - t0) / max(t1 - t0, 1e-9)
                out.append(tuple(ss[i][k] * (1 - a) + ss[i + 1][k] * a for k in range(1, 5)))
        return out


def draw_face_masks(
    frame: np.ndarray,
    masks: list[tuple[tuple[float, float, float, float], str]],
    cfg: dict[str, Any],
) -> None:
    f = cfg["faces"]
    rgb = tuple(f.get("fill_color_rgb", [43, 46, 54]))
    # mask_style applies to EVERY face (live capsules and static portraits).
    # portrait_mask_style is accepted as a legacy alias for old plans.
    mask_style = str(f.get("mask_style", f.get("portrait_mask_style", "pixelate"))).lower()
    block_px = int(round(float(f.get("pixelate_block_px", 32)) * frame.shape[0] / 1080.0))
    for box, _style in masks:
        if mask_style == "pixelate":
            pixelate_capsule(frame, box, block_px=block_px, soft_px=1.5)
        else:
            draw_rounded_mask(frame, box, rgb=rgb, soft_px=1.5, capsule=True)


def make_face_detector(cfg: dict[str, Any]) -> FaceDetector:
    m = cfg["models"]
    path = models_dir(cfg) / m["face"]
    if not path.exists():
        raise FileNotFoundError(f"Face model not found: {path}")
    return FaceDetector(
        model_path=path,
        img_size=int(m.get("face_img_size", 960)),
        conf=float(m.get("face_conf", 0.20)),
        iou=float(m.get("face_iou", 0.50)),
        tiled=bool(m.get("face_tiled", True)),
        tile_conf=float(m.get("face_tile_conf", 0.08)),
    )
