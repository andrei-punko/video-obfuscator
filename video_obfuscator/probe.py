from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, asdict
from fractions import Fraction
from pathlib import Path
from typing import Any


@dataclass
class VideoInfo:
    path: str
    name: str
    size_bytes: int
    duration: float
    width: int
    height: int
    fps: float
    fps_text: str
    video_codec: str
    audio_codec: str | None
    audio_channels: int | None
    video_bitrate: int
    format_bitrate: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _fps(value: str | None) -> tuple[float, str]:
    if not value:
        return 0.0, "0"
    try:
        f = Fraction(value)
        return float(f), f"{f.numerator}/{f.denominator}"
    except Exception:
        return 0.0, str(value)


def ffprobe_json(path: str | Path) -> dict[str, Any]:
    cmd = [
        "ffprobe", "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {r.stderr.strip()[:500]}")
    return json.loads(r.stdout)


def probe_video(path: str | Path) -> VideoInfo:
    p = Path(path)
    data = ffprobe_json(p)
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        raise RuntimeError(f"No video stream in {p}")
    fps, fps_text = _fps(v.get("avg_frame_rate") or v.get("r_frame_rate"))
    if fps <= 0:
        fps, fps_text = _fps(v.get("r_frame_rate"))
    duration = float(fmt.get("duration") or v.get("duration") or 0.0)
    return VideoInfo(
        path=str(p),
        name=p.name,
        size_bytes=int(fmt.get("size") or p.stat().st_size),
        duration=duration,
        width=int(v.get("width", 0)),
        height=int(v.get("height", 0)),
        fps=fps,
        fps_text=fps_text,
        video_codec=str(v.get("codec_name", "")),
        audio_codec=str(a.get("codec_name")) if a else None,
        audio_channels=int(a.get("channels")) if a and a.get("channels") is not None else None,
        video_bitrate=int(v.get("bit_rate") or 0),
        format_bitrate=int(fmt.get("bit_rate") or 0),
    )


def list_videos(directory: str | Path) -> list[Path]:
    d = Path(directory)
    if not d.exists():
        return []
    exts = {".mp4", ".mkv", ".mov", ".m4v", ".avi", ".webm"}
    return sorted(
        (p for p in d.iterdir() if p.is_file() and p.suffix.lower() in exts and not p.name.startswith(".")),
        key=lambda x: x.name.lower(),
    )
