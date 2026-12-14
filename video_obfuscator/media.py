from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterator

import numpy as np


def _read_exact(stream, n: int) -> bytes:
    chunks: list[bytes] = []
    remaining = n
    while remaining > 0:
        b = stream.read(remaining)
        if not b:
            break
        chunks.append(b)
        remaining -= len(b)
    return b"".join(chunks)


def _seek_args(start: float, duration: float | None) -> list[str]:
    args: list[str] = []
    if start and start > 0:
        args += ["-ss", f"{start:.3f}"]
    if duration is not None and duration > 0:
        args += ["-t", f"{duration:.3f}"]
    return args


def iter_frames(
    path: str | Path,
    width: int,
    height: int,
    *,
    fps: float | None = None,
    start: float = 0.0,
    duration: float | None = None,
    scale: tuple[int, int] | None = None,
) -> Iterator[np.ndarray]:
    """Yield BGR frames from a video.

    If ``fps`` is given, ffmpeg resamples the stream with its ``fps`` filter
    (used for analysis).  If ``scale`` is given, frames are resized before
    being piped out (used for thumbnails/previews); otherwise full resolution
    is returned.
    """
    vf: list[str] = []
    if fps:
        vf.append(f"fps={fps}")
    if scale:
        vf.append(f"scale={scale[0]}:{scale[1]}")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin"]
    cmd += _seek_args(start, duration)
    cmd += ["-i", str(path)]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    cmd += ["-map", "0:v:0", "-an", "-sn", "-dn", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    frame_bytes = width * height * 3
    # A large positive bufsize gives us a BufferedReader: read(n) then blocks
    # until n bytes arrive and does the loop in C.  With bufsize=0 every 64 KB
    # pipe chunk becomes a separate Python call and decoding appears 4x slower.
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=frame_bytes * 2)
    try:
        assert proc.stdout is not None
        while True:
            buf = proc.stdout.read(frame_bytes)
            if buf is None or len(buf) < frame_bytes:
                break
            yield np.frombuffer(buf, dtype=np.uint8).reshape(height, width, 3).copy()
    finally:
        if proc.stdout is not None:
            proc.stdout.close()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def grab_frame(
    path: str | Path,
    t: float,
    width: int,
    height: int,
    *,
    scale: tuple[int, int] | None = None,
    start_offset: float = 0.0,
) -> np.ndarray | None:
    """Read a single frame at time ``t`` (relative to start_offset)."""
    abs_t = start_offset + max(0.0, t)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-ss", f"{abs_t:.3f}", "-i", str(path)]
    if scale:
        cmd += ["-vf", f"scale={scale[0]}:{scale[1]}", "-frames:v", "1"]
    else:
        cmd += ["-frames:v", "1"]
    cmd += ["-an", "-sn", "-dn", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    sw, sh = scale if scale else (width, height)
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or len(r.stdout) < sw * sh * 3:
        return None
    return np.frombuffer(r.stdout[: sw * sh * 3], dtype=np.uint8).reshape(sh, sw, 3).copy()


def build_encoder_args(cfg: dict[str, Any], encoder: str | None = None) -> tuple[list[str], str]:
    enc = (encoder or cfg["encoding"].get("encoder") or "nvenc").lower()
    ceiling = int(float(cfg["encoding"].get("video_bitrate_ceiling_mbps", 8)) * 1_000_000)
    common = [
        "-pix_fmt", "yuv420p",
        "-maxrate", str(ceiling), "-bufsize", str(ceiling * 2),
    ]
    if enc == "nvenc":
        c = cfg["encoding"]["nvenc"]
        args = [
            "-c:v", "h264_nvenc", "-preset", str(c.get("preset", "p6")),
            "-rc", "vbr", "-cq", str(c.get("cq", 19)), "-b:v", "0",
            "-multipass", str(c.get("multipass", "qres")),
            "-tune", "hq", "-profile:v", "high",
        ] + common
        return args, "h264_nvenc"
    if enc == "qsv":
        c = cfg["encoding"]["qsv"]
        args = [
            "-c:v", "h264_qsv", "-preset", str(c.get("preset", "slow")),
            "-global_quality", str(c.get("global_quality", 19)),
            "-look_ahead", str(int(c.get("look_ahead", 1))),
            "-profile:v", "high",
        ] + common
        return args, "h264_qsv"
    if enc == "x264":
        c = cfg["encoding"]["x264"]
        args = [
            "-c:v", "libx264", "-preset", str(c.get("preset", "medium")),
            "-crf", str(c.get("crf", 17)), "-pix_fmt", "yuv420p", "-profile:v", "high",
        ]
        return args, "libx264"
    raise ValueError(f"Unknown encoder: {enc}")


class FrameWriter:
    """Pipe raw BGR frames into ffmpeg and mux with original audio."""

    def __init__(
        self,
        out_path: str | Path,
        source_path: str | Path,
        width: int,
        height: int,
        fps: float,
        cfg: dict[str, Any],
        *,
        encoder: str | None = None,
        start: float = 0.0,
        duration: float | None = None,
        audio: bool = True,
        has_audio: bool = True,
        audio_mode: str | None = None,
        audio_filter: str | None = None,
    ) -> None:
        from .audio import audio_mode as resolve_audio_mode
        from .audio import audio_settings

        self.out_path = Path(out_path)
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self.width, self.height = width, height
        self.audio_mode = resolve_audio_mode(cfg, audio_mode) if (audio and has_audio) else "copy"
        self.audio_filter = audio_filter if (self.audio_mode == "yt" and audio_filter and audio and has_audio) else None
        vargs, vcodec = build_encoder_args(cfg, encoder)
        fps_s = f"{fps:.6f}".rstrip("0").rstrip(".")
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", fps_s, "-i", "-",
        ]
        if audio and has_audio:
            cmd += _seek_args(start, duration) + ["-i", str(source_path)]
        cmd += ["-map", "0:v:0"]
        if audio and has_audio:
            cmd += ["-map", "1:a:0?"]
            if self.audio_filter:
                cmd += ["-af", self.audio_filter]
        # Keep CFR at the source frame rate even when audio copy/muxing is in play.
        cmd += ["-r", fps_s]
        cmd += vargs
        if audio and has_audio:
            if self.audio_filter:
                a = audio_settings(cfg)
                cmd += [
                    "-c:a", a["codec"], "-b:a", a["bitrate"],
                    "-ar", str(a["sample_rate"]), "-ac", str(a["channels"]),
                ]
            else:
                cmd += ["-c:a", "copy"]
        else:
            cmd += ["-an"]
        cmd += [
            "-map_metadata", "-1", "-map_chapters", "-1", "-sn", "-dn",
            "-video_track_timescale", "90000",
            "-movflags", "+faststart", "-f", "mp4", str(self.out_path),
        ]
        self.cmd = cmd
        self.vcodec = vcodec
        self._errfile = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self._errfile, bufsize=0)
        self._closed = False

    def write(self, frame: np.ndarray) -> None:
        assert self.proc.stdin is not None
        if frame.shape[0] != self.height or frame.shape[1] != self.width:
            raise ValueError(f"Frame shape {frame.shape} does not match {self.width}x{self.height}")
        try:
            self.proc.stdin.write(frame.tobytes())
        except BrokenPipeError as e:
            raise RuntimeError(f"ffmpeg encoder stopped: {self.error_text()}") from e

    def error_text(self) -> str:
        try:
            self._errfile.seek(0)
            return self._errfile.read().decode("utf-8", "replace").strip()[-1500:]
        except Exception:
            return ""

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.proc.stdin is not None:
            try:
                self.proc.stdin.close()
            except Exception:
                pass
        rc = self.proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg encode failed ({rc}): {self.error_text()}")
        try:
            self._errfile.close()
        except Exception:
            pass

    def abort(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.proc.kill()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=5)
        except Exception:
            pass

    def __enter__(self) -> "FrameWriter":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is None:
            self.close()
        else:
            self.abort()
