"""Tests for audio delivery settings and helpers (no ffmpeg calls)."""
from __future__ import annotations

import pytest

from video_obfuscator.audio import (
    LoudnessStats,
    audio_mode,
    audio_ok,
    audio_settings,
    build_compressor_filter,
    build_normalize_filter,
)
from video_obfuscator.config import load_config


def stats(input_i: str = "-14.2", input_tp: str = "-1.6", input_lra: str = "5.0") -> LoudnessStats:
    return LoudnessStats(
        input_i=input_i,
        input_tp=input_tp,
        input_lra=input_lra,
        input_thresh="-24.5",
        target_offset="0.1",
    )


def test_default_settings_target_youtube_loudness() -> None:
    for cfg in ({}, {"encoding": {}}, load_config(use_local=False)):
        s = audio_settings(cfg)
        assert s["target_lufs"] == -14.0
        assert s["true_peak_db"] == -1.5
        assert s["lra"] == 11.0
        assert s["lra_compress_above"] == 15.0
        assert s["codec"] == "aac"
        assert s["sample_rate"] == 48000
        assert s["channels"] == 2
        assert s["bitrate"] == "384k"


def test_shipped_config_defaults_to_yt_mode() -> None:
    cfg = load_config(use_local=False)
    assert cfg["encoding"]["audio"] == "yt"
    assert audio_mode(cfg) == "yt"


def test_build_normalize_filter_embeds_measured_values() -> None:
    cfg = load_config(use_local=False)
    measured = {
        "input_i": "-20.50",
        "input_tp": "-3.20",
        "input_lra": "7.40",
        "input_thresh": "-30.10",
        "target_offset": "0.20",
    }
    filt = build_normalize_filter(measured, cfg)

    assert filt == (
        "loudnorm=I=-14.0:TP=-1.5:LRA=11.0"
        ":measured_I=-20.50:measured_TP=-3.20:measured_LRA=7.40"
        ":measured_thresh=-30.10:offset=0.20:linear=true:print_format=summary"
    )

    prefilter = build_compressor_filter(cfg)
    with_pre = build_normalize_filter(measured, cfg, prefilter=prefilter)
    assert with_pre == f"{prefilter},{filt}"


def test_build_compressor_filter_uses_configured_parameters() -> None:
    cfg = {
        "encoding": {
            "audio_normalization": {
                "compressor": {
                    "threshold_db": -18.0,
                    "ratio": 2.0,
                    "attack_ms": 20.0,
                    "release_ms": 250.0,
                    "makeup_db": 0.0,
                }
            }
        }
    }
    filt = build_compressor_filter(cfg)
    assert filt == (
        "acompressor=threshold=0.125893:ratio=2.0:attack=20.0:release=250.0"
        ":makeup=1.0000:link=average:detection=rms"
    )


def test_audio_ok_accepts_good_stats() -> None:
    cfg = load_config(use_local=False)
    ok, issues = audio_ok(stats(input_i="-14.2", input_tp="-1.6"), cfg)
    assert ok is True
    assert issues == []
    # Inclusive bounds: target - 1.5 .. target + 1.0.
    assert audio_ok(stats(input_i="-15.5", input_tp="-1.0"), cfg)[0] is True
    assert audio_ok(stats(input_i="-13.0", input_tp="-1.0"), cfg)[0] is True


@pytest.mark.parametrize(
    ("input_i", "input_tp", "fragment"),
    [
        ("-9.0", "-1.6", "integrated loudness"),
        ("-18.0", "-1.6", "integrated loudness"),
        ("-12.9", "-1.6", "integrated loudness"),
        ("-15.6", "-1.6", "integrated loudness"),
        ("-14.2", "-0.5", "true peak"),
        ("-14.2", "-0.9", "true peak"),
    ],
)
def test_audio_ok_rejects_out_of_range_stats(input_i: str, input_tp: str, fragment: str) -> None:
    cfg = load_config(use_local=False)
    ok, issues = audio_ok(stats(input_i=input_i, input_tp=input_tp), cfg)
    assert ok is False
    assert any(fragment in issue for issue in issues)


@pytest.mark.parametrize("bad", ["nan", "N/A", ""])
def test_audio_ok_rejects_unavailable_measurements(bad: str) -> None:
    cfg = load_config(use_local=False)
    ok, issues = audio_ok(stats(input_i=bad, input_tp=bad), cfg)
    assert ok is False
    assert "integrated loudness unavailable" in issues
    assert "true peak unavailable" in issues


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("yt", "yt"),
        ("YT", "yt"),
        ("normalize", "yt"),
        ("normalize_yt", "yt"),
        ("loudnorm", "yt"),
        ("copy", "copy"),
        ("COPY", "copy"),
        ("passthrough", "copy"),
        ("skip", "skip"),
    ],
)
def test_audio_mode_resolves_aliases(value: str, expected: str) -> None:
    cfg = {"encoding": {"audio": value}}
    assert audio_mode(cfg) == expected


def test_audio_mode_defaults_to_yt_override_and_unknown() -> None:
    assert audio_mode({}) == "yt"
    assert audio_mode({"encoding": {}}) == "yt"
    cfg = {"encoding": {"audio": "yt"}}
    assert audio_mode(cfg, override="copy") == "copy"
    assert audio_mode({"encoding": {"audio": "copy"}}, override="yt") == "yt"
    with pytest.raises(ValueError, match="Unknown audio mode"):
        audio_mode({"encoding": {"audio": "mp3"}})
