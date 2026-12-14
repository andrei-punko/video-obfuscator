"""Tests for face mask geometry: interpolation, hold windows and expansions."""
from __future__ import annotations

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
