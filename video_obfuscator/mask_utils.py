from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np


def _rgb_to_bgr(rgb: list[int] | tuple[int, int, int]) -> tuple[int, int, int]:
    r, g, b = [int(max(0, min(255, v))) for v in rgb]
    return (b, g, r)


@lru_cache(maxsize=512)
def _rounded_alpha(w: int, h: int, radius: float, soft: float) -> np.ndarray:
    """Alpha template (h, w) float32: 1 inside a rounded rectangle, 0 outside."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = (w - 1) * 0.5, (h - 1) * 0.5
    hx, hy = (w - 1) * 0.5 - radius, (h - 1) * 0.5 - radius
    # Signed distance to a rounded rectangle (negative inside).
    qx = np.abs(xx - cx) - hx
    qy = np.abs(yy - cy) - hy
    outside = np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2)
    inside = np.minimum(np.maximum(qx, qy), 0.0)
    sdf = outside + inside - radius
    if soft <= 0:
        return (sdf <= -0.5).astype(np.float32)
    # Solid strictly inside, smooth edge at the boundary.
    return np.clip(-sdf / max(soft, 0.5), 0.0, 1.0).astype(np.float32)


def _clip_box(box: tuple[float, float, float, float], w: int, h: int) -> tuple[int, int, int, int]:
    x0 = int(max(0, np.floor(box[0])))
    y0 = int(max(0, np.floor(box[1])))
    x1 = int(min(w, np.ceil(box[2])))
    y1 = int(min(h, np.ceil(box[3])))
    return x0, y0, x1, y1


def fill_rect(
    frame: np.ndarray,
    box: tuple[float, float, float, float],
    *,
    rgb: tuple[int, int, int] = (43, 46, 54),
) -> None:
    """Opaque rectangle fill (fast path for text boxes and UI bands)."""
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = _clip_box(box, w, h)
    if x1 <= x0 or y1 <= y0:
        return
    frame[y0:y1, x0:x1] = _rgb_to_bgr(rgb)


def draw_rounded_mask(
    frame: np.ndarray,
    box: tuple[float, float, float, float],
    *,
    rgb: tuple[int, int, int] = (43, 46, 54),
    soft_px: float = 1.5,
    capsule: bool = False,
) -> None:
    """Fill a rounded rectangle (or full capsule) in-place, fully opaque inside.

    Capsules are drawn with OpenCV primitives (rectangle + two circles) instead
    of a NumPy float blend: at 1080p this is ~30-50x faster and the one-pixel
    outward rounding is harmless because mask boxes already include a margin.
    """
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = _clip_box(box, w, h)
    bw, bh = x1 - x0, y1 - y0
    if bw <= 0 or bh <= 0:
        return
    color = _rgb_to_bgr(rgb)
    if capsule:
        # Integer geometry, rounded outwards so no original pixel remains on
        # the boundary between rectangle and circles.
        short = min(bw, bh)
        r = int(np.ceil(short / 2.0))
        if bw >= bh:
            cy = int(round((y0 + y1 - 1) / 2.0))
            lx, rx = x0 + int(short // 2), x1 - int(short // 2)
            cv2.rectangle(frame, (min(lx, rx), y0), (max(lx, rx), y1 - 1), color, -1)
            cv2.circle(frame, (lx, cy), r, color, -1, lineType=cv2.LINE_AA)
            cv2.circle(frame, (rx, cy), r, color, -1, lineType=cv2.LINE_AA)
        else:
            cx = int(round((x0 + x1 - 1) / 2.0))
            ty, by = y0 + int(short // 2), y1 - int(short // 2)
            cv2.rectangle(frame, (x0, min(ty, by)), (x1 - 1, max(ty, by)), color, -1)
            cv2.circle(frame, (cx, ty), r, color, -1, lineType=cv2.LINE_AA)
            cv2.circle(frame, (cx, by), r, color, -1, lineType=cv2.LINE_AA)
        return
    # Rounded rectangle (rarely needed now that text uses fill_rect).
    radius = max(1.0, min(8.0, min(bw, bh) * 0.28) - soft_px)
    alpha = _rounded_alpha(bw, bh, round(radius, 2), round(float(soft_px), 2))
    c = np.array(color, dtype=np.float32)
    region = frame[y0:y1, x0:x1].astype(np.float32)
    a3 = alpha[..., None]
    blended = region * (1.0 - a3) + c[None, None, :] * a3
    frame[y0:y1, x0:x1] = np.clip(blended + 0.5, 0, 255).astype(np.uint8)


def pixelate_capsule(
    frame: np.ndarray,
    box: tuple[float, float, float, float],
    *,
    block_px: int = 32,
    soft_px: float = 1.5,
) -> None:
    """Replace the inside of a capsule with a coarse mosaic of the same region.

    Blocks are aligned to a frame-wide grid so the mosaic does not shimmer when
    the mask box moves by a pixel.  A square box (static portrait disc) turns
    into a circular mosaic patch.
    """
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = _clip_box(box, w, h)
    bw, bh = x1 - x0, y1 - y0
    if bw <= 0 or bh <= 0:
        return
    block = max(6, int(block_px))
    # Align the mosaic grid to the frame; include the whole blocks covering the mask.
    gx0 = (x0 // block) * block
    gy0 = (y0 // block) * block
    gx1 = min(w, ((x1 + block - 1) // block) * block)
    gy1 = min(h, ((y1 + block - 1) // block) * block)
    patch = frame[gy0:gy1, gx0:gx1]
    ph, pw = patch.shape[:2]
    small = cv2.resize(
        patch,
        (max(1, int(round(pw / block))), max(1, int(round(ph / block)))),
        interpolation=cv2.INTER_AREA,
    )
    mosaic = cv2.resize(small, (pw, ph), interpolation=cv2.INTER_NEAREST)
    alpha = rounded_alpha_for_box(bw, bh, capsule=True, soft_px=soft_px)
    orig = frame[y0:y1, x0:x1].astype(np.float32)
    pix = mosaic[y0 - gy0:y1 - gy0, x0 - gx0:x1 - gx0].astype(np.float32)
    a3 = alpha[..., None]
    blended = orig * (1.0 - a3) + pix * a3
    frame[y0:y1, x0:x1] = np.clip(blended + 0.5, 0, 255).astype(np.uint8)


def draw_circle_mask(
    frame: np.ndarray,
    center: tuple[float, float],
    radius: float,
    *,
    rgb: tuple[int, int, int] = (43, 46, 54),
    soft_px: float = 1.5,
) -> None:
    cx, cy = center
    box = (cx - radius, cy - radius, cx + radius, cy + radius)
    draw_rounded_mask(frame, box, rgb=rgb, soft_px=soft_px, capsule=True)


def rounded_alpha_for_box(
    bw: int, bh: int, *, capsule: bool = False, soft_px: float = 1.5
) -> np.ndarray:
    radius = min(bw, bh) * 0.5 if capsule else min(8.0, min(bw, bh) * 0.28)
    radius = max(1.0, radius - soft_px)
    return _rounded_alpha(bw, bh, round(radius, 2), round(float(soft_px), 2))


def draw_mask_preview(
    frame: np.ndarray,
    boxes: list[tuple[float, float, float, float]],
    *,
    color_bgr: tuple[int, int, int] = (0, 255, 255),
    thickness: int = 2,
) -> np.ndarray:
    out = frame.copy()
    for (x0, y0, x1, y1) in boxes:
        cv2.rectangle(out, (int(x0), int(y0)), (int(x1), int(y1)), color_bgr, thickness)
    return out
