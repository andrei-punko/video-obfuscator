"""Tests for face mask geometry: interpolation, hold windows and expansions."""
from __future__ import annotations

import numpy as np
import pytest

from video_obfuscator.faces import FaceGeometry

DEFAULT_FACES = {
    "expand_left": 0.55,
    "expand_right": 0.55,
    "expand_top": 0.65,
    "expand_bottom": 0.75,
    "min_pad_px": 6.0,
    "hold_sec": 0.35,
    "max_gap_sec": 1.5,
}


def make_cfg(**face_overrides: float) -> dict:
    faces = dict(DEFAULT_FACES)
    faces.update(face_overrides)
    return {"faces": faces}


def track(track_id: int, samples: list[list[float]]) -> dict:
    return {"id": track_id, "samples": samples}


def test_interpolation_between_two_samples() -> None:
    tr = track(
        1,
        [
            [0.0, 100.0, 100.0, 200.0, 200.0, 0.9],
            [1.0, 200.0, 100.0, 300.0, 200.0, 0.9],
        ],
    )
    geo = FaceGeometry([tr], make_cfg(), frame_height=1080)
    masks = geo.masks_at(0.5)

    assert len(masks) == 1
    # Raw box at t=0.5 is (150, 100, 250, 200), w=h=100.
    # extra = min(0.05, 0.015 * gap) = 0.015 -> 1.5 px on each side of the
    # configured expansion (left/right 55, top 65, bottom 75).
    assert masks[0] == pytest.approx((150 - 56.5, 100 - 66.5, 250 + 56.5, 200 + 76.5))


def test_masks_at_first_sample_uses_configured_expansion() -> None:
    tr = track(1, [[0.0, 100.0, 100.0, 200.0, 200.0, 0.9]])
    geo = FaceGeometry([tr], make_cfg(), frame_height=1080)

    assert geo.masks_at(0.0) == [pytest.approx((45.0, 35.0, 255.0, 275.0))]
    assert geo.raw_boxes_at(0.0) == [pytest.approx((100.0, 100.0, 200.0, 200.0))]


def test_hold_window_keeps_mask_shortly_before_and_after_detection() -> None:
    tr = track(1, [[1.0, 100.0, 100.0, 200.0, 200.0, 0.9]])
    geo = FaceGeometry([tr], make_cfg(hold_sec=0.35), frame_height=1080)

    assert geo.masks_at(0.64) == []
    assert len(geo.masks_at(0.66)) == 1
    assert len(geo.masks_at(1.0)) == 1
    assert len(geo.masks_at(1.34)) == 1
    assert geo.masks_at(1.36) == []


def test_long_gap_between_samples_is_not_bridged() -> None:
    tr = track(
        1,
        [
            [0.0, 100.0, 100.0, 200.0, 200.0, 0.9],
            [3.0, 300.0, 100.0, 400.0, 200.0, 0.9],
        ],
    )
    geo = FaceGeometry([tr], make_cfg(hold_sec=0.35, max_gap_sec=1.5), frame_height=1080)

    # Mid-gap: neither sample is inside its hold window.
    assert geo.masks_at(0.5) == []
    assert geo.masks_at(1.0) == []
    assert geo.masks_at(1.5) == []
    # Close to either sample the hold window still applies.
    assert len(geo.masks_at(0.2)) == 1
    assert len(geo.masks_at(2.9)) == 1


def test_short_gap_between_samples_is_interpolated() -> None:
    tr = track(
        1,
        [
            [0.0, 100.0, 100.0, 200.0, 200.0, 0.9],
            [1.4, 240.0, 100.0, 340.0, 200.0, 0.9],
        ],
    )
    geo = FaceGeometry([tr], make_cfg(max_gap_sec=1.5), frame_height=1080)

    masks = geo.masks_at(0.7)
    assert len(masks) == 1
    raw = geo.raw_boxes_at(0.7)[0]
    assert raw == pytest.approx((170.0, 100.0, 270.0, 200.0))
    # Interpolated raw box is expanded, so the mask is wider/taller than raw.
    x0, y0, x1, y1 = masks[0]
    assert x0 < raw[0] - 50.0 and x1 > raw[2] + 50.0
    assert y0 < raw[1] - 60.0 and y1 > raw[3] + 70.0


def test_static_small_portrait_gets_larger_square_disc() -> None:
    static_track = track(
        1,
        [
            [0.0, 100.0, 100.0, 150.0, 150.0, 0.9],
            [0.5, 100.0, 100.0, 150.0, 150.0, 0.9],
            [1.0, 100.0, 100.0, 150.0, 150.0, 0.9],
        ],
    )
    moving_track = track(
        2,
        [
            [0.0, 400.0, 100.0, 450.0, 150.0, 0.9],
            [0.5, 420.0, 100.0, 470.0, 150.0, 0.9],
            [1.0, 440.0, 100.0, 490.0, 150.0, 0.9],
        ],
    )
    geo = FaceGeometry([static_track, moving_track], make_cfg(), frame_height=1080)
    assert geo.static_ids == {1}

    masks = geo.masks_at(0.0)
    assert len(masks) == 2
    static_box, moving_box = masks

    sw, sh = static_box[2] - static_box[0], static_box[3] - static_box[1]
    mw, mh = moving_box[2] - moving_box[0], moving_box[3] - moving_box[1]

    # Static avatar: square disc (radius = 15% of 1080p frame height = 162 px)
    # centred on the expanded face box, much larger than a normal capsule.
    assert sw == pytest.approx(sh)
    assert sw == pytest.approx(324.0)
    assert (static_box[0] + static_box[2]) / 2 == pytest.approx(125.0)
    assert (static_box[1] + static_box[3]) / 2 == pytest.approx(127.5)
    assert sw > mw
    assert mh == pytest.approx(120.0) and mw == pytest.approx(105.0)


def test_face_box_expansion_values_come_from_cfg() -> None:
    tr = track(1, [[0.0, 100.0, 100.0, 300.0, 200.0, 0.9]])
    cfg = make_cfg(
        expand_left=0.10,
        expand_right=0.20,
        expand_top=0.30,
        expand_bottom=0.40,
        min_pad_px=6.0,
    )
    geo = FaceGeometry([tr], cfg, frame_height=1080)

    # w=200, h=100 -> left 20, right 40, top 30, bottom 40.
    assert geo.masks_at(0.0) == [pytest.approx((80.0, 70.0, 340.0, 240.0))]


def test_min_pad_px_applies_to_tiny_faces() -> None:
    tr = track(1, [[0.0, 100.0, 100.0, 110.0, 110.0, 0.9]])
    cfg = make_cfg()  # min_pad_px=6, expansions 0.55/0.55/0.65/0.75
    geo = FaceGeometry([tr], cfg, frame_height=1080)

    # w=h=10 -> fractional pads are 5.5/5.5/6.5/7.5; left/right raised to 6.
    assert geo.masks_at(0.0) == [pytest.approx((94.0, 93.5, 116.0, 117.5))]


def _jittery_track(n: int = 36) -> dict:
    rng = np.random.default_rng(7)
    samples = []
    for i in range(n):
        t = i / 3.0
        jitter = rng.normal(0.0, 3.0, 4)
        grow = rng.normal(0.0, 4.0)
        samples.append([
            t,
            1000.0 + jitter[0] - grow, 400.0 + jitter[1] - grow,
            1200.0 + jitter[2] + grow, 700.0 + jitter[3] + grow, 0.9,
        ])
    return track(1, samples)


def test_mask_smoothing_reduces_jitter_and_covers_raw_faces() -> None:
    tr = _jittery_track()
    smooth_cfg = make_cfg(
        hold_sec=0.8, smooth_sec=0.9, smooth_pad=0.02,
        smooth_max_samples=8, smooth_shrink_rate=0.35,
    )
    raw_geo = FaceGeometry([tr], make_cfg(hold_sec=0.8), frame_height=1080)
    smooth_geo = FaceGeometry([tr], smooth_cfg, frame_height=1080)

    times = [i / 3.0 for i in range(1, 35)]
    raw_boxes = [raw_geo.masks_at(t)[0] for t in times]
    smooth_boxes = [smooth_geo.masks_at(t)[0] for t in times]

    # Every raw face box (not just the expanded one) must stay inside the
    # stabilised mask; smoothing may only make the mask larger.
    for t, sbox in zip(times, smooth_boxes):
        for raw in raw_geo.raw_boxes_at(t):
            assert sbox[0] <= raw[0] and sbox[1] <= raw[1]
            assert sbox[2] >= raw[2] and sbox[3] >= raw[3]

    raw_widths = np.array([b[2] - b[0] for b in raw_boxes])
    smooth_widths = np.array([b[2] - b[0] for b in smooth_boxes])
    raw_centers = np.array([[(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] for b in raw_boxes])
    smooth_centers = np.array([[(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] for b in smooth_boxes])

    # Step-to-step size changes and centre jitter are both clearly smaller.
    assert np.abs(np.diff(smooth_widths)).mean() < 0.7 * np.abs(np.diff(raw_widths)).mean()
    raw_jitter = np.abs(np.diff(raw_centers, axis=0)).sum(axis=1).mean()
    smooth_jitter = np.abs(np.diff(smooth_centers, axis=0)).sum(axis=1).mean()
    assert smooth_jitter < 0.7 * raw_jitter


def test_masks_with_styles_marks_static_portrait() -> None:
    static_track = track(1, [
        [0.0, 100.0, 100.0, 150.0, 150.0, 0.9],
        [0.5, 100.0, 100.0, 150.0, 150.0, 0.9],
        [1.0, 100.0, 100.0, 150.0, 150.0, 0.9],
    ])
    moving_track = track(2, [
        [0.0, 400.0, 100.0, 450.0, 150.0, 0.9],
        [0.5, 420.0, 100.0, 470.0, 150.0, 0.9],
        [1.0, 440.0, 100.0, 490.0, 150.0, 0.9],
    ])
    geo = FaceGeometry([static_track, moving_track], make_cfg(), frame_height=1080)
    styles = geo.masks_with_styles_at(0.0)
    assert [style for _box, style in styles] == ["portrait", "face"]
    assert [box for box, _style in styles] == geo.masks_at(0.0)


def test_mask_smoothing_does_not_bridge_long_gap() -> None:
    tr = track(1, [
        [0.0, 100.0, 100.0, 200.0, 200.0, 0.9],
        [0.33, 104.0, 101.0, 204.0, 201.0, 0.9],
        [3.0, 300.0, 100.0, 400.0, 200.0, 0.9],
        [3.33, 302.0, 100.0, 402.0, 200.0, 0.9],
    ])
    geo = FaceGeometry([tr], make_cfg(hold_sec=0.35, smooth_sec=0.9), frame_height=1080)
    assert geo.masks_at(1.5) == []
    assert len(geo.masks_at(0.1)) == 1
    assert len(geo.masks_at(3.2)) == 1
