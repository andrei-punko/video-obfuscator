"""Tests for the pixelated portrait overlay."""
from __future__ import annotations

import numpy as np

from video_obfuscator.mask_utils import pixelate_capsule


def test_pixelate_capsule_makes_blocky_center_and_keeps_outside() -> None:
    rng = np.random.default_rng(3)
    frame = rng.integers(0, 256, size=(240, 240, 3), dtype=np.uint8)
    original = frame.copy()

    pixelate_capsule(frame, (40.0, 60.0, 200.0, 220.0), block_px=32)

    # Outside the bounding box is untouched.
    assert np.array_equal(frame[:60, :], original[:60, :])
    assert np.array_equal(frame[:, :40], original[:, :40])

    # Interior of one aligned 32 px block is a single flat mosaic colour.
    block = frame[100:124, 100:124]
    assert (block.max(axis=(0, 1)) == block.min(axis=(0, 1))).all()
    # The mosaic is derived from the region, not a uniform fill, so at least
    # some pixels differ from the original.
    assert not np.array_equal(frame[100:180, 80:160], original[100:180, 80:160])


def test_pixelate_capsule_preserves_non_square_aspect() -> None:
    frame = np.full((120, 300, 3), 200, dtype=np.uint8)
    frame[40:80, 100:200] = 30
    original = frame.copy()

    pixelate_capsule(frame, (80.0, 20.0, 260.0, 100.0), block_px=24)

    # Corners of the bounding box stay outside the capsule shape.
    assert np.array_equal(frame[20:24, 80:84], original[20:24, 80:84])
    assert frame.shape == original.shape
