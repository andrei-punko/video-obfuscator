"""Two-pass EBU R128 loudness normalisation for publishing on YouTube.

YouTube's measured playback reference is about -14 LUFS integrated; louder
masters are turned down and quieter ones are not raised.  We therefore measure
the audio first, then apply ffmpeg ``loudnorm`` with the measured values
(linear gain when possible, dynamic limiting when peaks require it), encode
AAC-LC 48 kHz stereo at YouTube's recommended 384 kbps, and verify the final
file again.

For very dynamic recordings (LRA above a threshold) a gentle speech compressor
is inserted before loudnorm so that the dynamic normaliser does not pump.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.S)


def audio_settings(cfg: dict[str, Any]) -> dict[str, Any]:
    enc = cfg.get("encoding", {})
    s = dict(enc.get("audio_normalization", {}))
    return {
        "target_lufs": float(s.get("target_lufs", -14.0)),
        "true_peak_db": float(s.get("true_peak_db", -1.5)),
        "lra": float(s.get("lra", 11.0)),
        "lra_compress_above": float(s.get("lra_compress_above", 15.0)),
        "compressor": dict(s.get("compressor", {}) or {}),
        "sample_rate": int(s.get("sample_rate", 48000)),
        "channels": int(s.get("channels", 2)),
        "bitrate": str(s.get("bitrate", "384k")),
        "codec": str(s.get("codec", "aac")),
    }


def audio_mode(cfg: dict[str, Any], override: str | None = None) -> str:
    m = (override or cfg.get("encoding", {}).get("audio") or "yt").lower()
    if m in {"yt", "normalize", "normalize_yt", "loudnorm"}:
        return "yt"
    if m in {"copy", "passthrough"}:
        return "copy"
    if m == "skip":
        return "skip"
    raise ValueError(f"Unknown audio mode: {m}")


@dataclass
class LoudnessStats:
    input_i: str
    input_tp: str
    input_lra: str
    input_thresh: str
    target_offset: str
    output_i: str | None = None
    output_tp: str | None = None
    output_lra: str | None = None
    normalization_type: str | None = None

    def as_float(self, name: str) -> float | None:
        v = getattr(self, name, None)
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        return f if f == f else None  # NaN -> None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["integrated_lufs"] = self.as_float("output_i") if self.output_i is not None else self.as_float("input_i")
        d["true_peak_dbtp"] = self.as_float("output_tp") if self.output_tp is not None else self.as_float("input_tp")
        return d


def _parse_loudnorm_json(text: str) -> dict[str, str] | None:
    matches = _JSON_RE.findall(text or "")
    if not matches:
        return None
    try:
        return json.loads(matches[-1])
    except Exception:
        return None


def _run_loudnorm_measure(
    source: str | Path,
    *,
    start: float = 0.0,
    duration: float | None = None,
    af_prefix: str = "",
    target_i: float = -14.0,
    target_tp: float = -1.5,
    target_lra: float = 11.0,
) -> dict[str, str] | None:
    ln = f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json"
    af = f"{af_prefix},{ln}" if af_prefix else ln
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-loglevel", "info"]
    if start and start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if duration is not None and duration > 0:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-i", str(source), "-vn", "-sn", "-dn", "-map", "0:a:0?", "-af", af, "-f", "null", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except Exception:
        return None
    if r.returncode != 0:
        return None
    return _parse_loudnorm_json(r.stderr or "")


def build_compressor_filter(cfg: dict[str, Any]) -> str:
    s = audio_settings(cfg)
    c = s["compressor"]
    threshold_db = float(c.get("threshold_db", -18.0))
    ratio = float(c.get("ratio", 2.0))
    attack = float(c.get("attack_ms", 20.0))
    release = float(c.get("release_ms", 250.0))
    makeup_db = float(c.get("makeup_db", 0.0))
    threshold = 10.0 ** (threshold_db / 20.0)
    makeup_lin = 10.0 ** (makeup_db / 20.0)
    return (
        f"acompressor=threshold={threshold:.6f}:ratio={ratio}:"
        f"attack={attack}:release={release}:makeup={makeup_lin:.4f}:link=average:detection=rms"
    )


def build_normalize_filter(stats: dict[str, str], cfg: dict[str, Any], *, prefilter: str = "") -> str:
    s = audio_settings(cfg)
    ln = (
        f"loudnorm=I={s['target_lufs']}:TP={s['true_peak_db']}:LRA={s['lra']}"
        f":measured_I={stats.get('input_i')}:measured_TP={stats.get('input_tp')}"
        f":measured_LRA={stats.get('input_lra')}:measured_thresh={stats.get('input_thresh')}"
        f":offset={stats.get('target_offset', '0.0')}:linear=true:print_format=summary"
    )
    return f"{prefilter},{ln}" if prefilter else ln


def prepare_audio_normalization(
    source: str | Path,
    cfg: dict[str, Any],
    *,
    start: float = 0.0,
    duration: float | None = None,
    progress: bool = True,
) -> tuple[str, LoudnessStats | None]:
    """Return (ffmpeg audio filter, measured input stats).

    The returned filter performs the second pass.  Returns ("", None) when the
    source has no usable audio; the caller then falls back to no audio stream.
    """
    s = audio_settings(cfg)
    kw = dict(start=start, duration=duration, target_i=s["target_lufs"],
              target_tp=s["true_peak_db"], target_lra=s["lra"])
    raw = _run_loudnorm_measure(source, **kw)
    if raw is None:
        if progress:
            print("[audio] loudness measurement failed or no audio stream; audio will be copied if present", flush=True)
        return "", None

    lra = None
    try:
        lra = float(raw.get("input_lra", "nan"))
    except Exception:
        lra = None
    prefilter = ""
    stats = raw
    if lra is not None and lra > s["lra_compress_above"]:
        # Re-measure with the gentle compressor in front of loudnorm, so the
        # second pass gets statistics of the signal loudnorm will actually see.
        comp = build_compressor_filter(cfg)
        raw_comp = _run_loudnorm_measure(source, af_prefix=comp, **kw)
        if raw_comp is not None:
            prefilter = comp
            stats = raw_comp
    ln = LoudnessStats(
        input_i=str(stats.get("input_i", "nan")),
        input_tp=str(stats.get("input_tp", "nan")),
        input_lra=str(stats.get("input_lra", "nan")),
        input_thresh=str(stats.get("input_thresh", "nan")),
        target_offset=str(stats.get("target_offset", "0.0")),
        normalization_type="pending",
    )
    if progress:
        print(f"[audio] measured: {ln.input_i} LUFS, TP {ln.input_tp} dBTP, LRA {ln.input_lra}"
              f"{' (gentle compressor enabled)' if prefilter else ''}", flush=True)
    return build_normalize_filter(stats, cfg, prefilter=prefilter), ln


def remux_audio_normalized(
    video_path: str | Path,
    out_path: str | Path,
    cfg: dict[str, Any],
    *,
    progress: bool = True,
) -> LoudnessStats | None:
    """Re-normalise the audio of an existing rendered file, copying video as-is.

    Used as a cheap post-render correction: no video decode/encode, only the
    audio stream is re-encoded and muxed with the existing H.264 stream.
    """
    filt, ln = prepare_audio_normalization(video_path, cfg, progress=progress)
    if not filt:
        return None
    s = audio_settings(cfg)
    tmp = Path(out_path).with_suffix(".audiotmp.mp4")
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-i", str(video_path), "-i", str(video_path),
        "-map", "0:v:0", "-map", "1:a:0?",
        "-c:v", "copy", "-af", filt,
        "-c:a", s["codec"], "-b:a", s["bitrate"], "-ar", str(s["sample_rate"]), "-ac", str(s["channels"]),
        "-map_metadata", "-1", "-map_chapters", "-1", "-sn", "-dn",
        "-movflags", "+faststart", "-f", "mp4", str(tmp),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        try:
            tmp.unlink()
        except OSError:
            pass
        if progress:
            print(f"[audio] remux normalisation failed: {(r.stderr or '').strip()[-300:]}", flush=True)
        return None
    Path(tmp).replace(out_path)
    return ln


def measure_output_audio(path: str | Path, cfg: dict[str, Any]) -> LoudnessStats | None:
    """Measure integrated loudness and true peak of an existing file (no processing)."""
    s = audio_settings(cfg)
    raw = _run_loudnorm_measure(path, target_i=s["target_lufs"], target_tp=s["true_peak_db"], target_lra=s["lra"])
    if raw is None:
        return None
    return LoudnessStats(
        input_i=str(raw.get("input_i", "nan")),
        input_tp=str(raw.get("input_tp", "nan")),
        input_lra=str(raw.get("input_lra", "nan")),
        input_thresh=str(raw.get("input_thresh", "nan")),
        target_offset=str(raw.get("target_offset", "0.0")),
        normalization_type="measured",
    )


def audio_ok(stats: LoudnessStats, cfg: dict[str, Any]) -> tuple[bool, list[str]]:
    """Check the final file against the delivery bounds."""
    s = audio_settings(cfg)
    issues: list[str] = []
    i = stats.as_float("input_i")
    tp = stats.as_float("input_tp")
    if i is None:
        issues.append("integrated loudness unavailable")
    elif not (s["target_lufs"] - 1.5 <= i <= s["target_lufs"] + 1.0):
        issues.append(f"integrated loudness {i:.2f} LUFS outside [{s['target_lufs'] - 1.5:.1f}, {s['target_lufs'] + 1.0:.1f}]")
    if tp is None:
        issues.append("true peak unavailable")
    elif tp > -1.0 + 1e-6:
        issues.append(f"true peak {tp:.2f} dBTP above -1.0")
    return (len(issues) == 0), issues
