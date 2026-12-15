from __future__ import annotations

import copy
import heapq
import time
from pathlib import Path
from typing import Any

import numpy as np

import json

from .analyze import clip_name, load_plan, plan_path_for
from .audio import (
    audio_ok,
    audio_mode,
    audio_settings,
    measure_output_audio,
    prepare_audio_normalization,
    remux_audio_normalized,
)
from .config import output_dir, work_dir
from .faces import FaceGeometry, draw_face_masks
from .mask_utils import draw_rounded_mask, fill_rect
from .media import FrameWriter, iter_frames

MASK_KIND_COLORS = {
    "face": (43, 46, 54),
    "text": (43, 46, 54),
    "url": (43, 46, 54),
    "region": (43, 46, 54),
}


def output_path_for(
    cfg: dict[str, Any],
    stem: str,
    start: float = 0.0,
    duration: float | None = None,
    out: str | Path | None = None,
    suffix: str = "_anonymized",
) -> Path:
    if out:
        return Path(out)
    name = f"{clip_name(stem, start, duration)}{suffix}.mp4"
    return output_dir(cfg) / name


def _compact_masks(masks: list[dict[str, Any]], quantum: int = 4) -> list[dict[str, Any]]:
    """Merge repeated masks of the same box across neighbouring OCR samples.

    Safe text windows overlap by design, so a static label observed at t=1 s
    and t=2 s is otherwise drawn twice at every frame.  Quantising the padded
    box outwards to a few pixels lets identical captions collapse into one
    long interval; moving captions keep separate intervals.
    """
    groups: dict[tuple, list[tuple[float, float, dict[str, Any]]]] = {}
    for m in masks:
        box = tuple(float(v) for v in m["box"])
        qbox = (
            int(np.floor(box[0] / quantum) * quantum),
            int(np.floor(box[1] / quantum) * quantum),
            int(np.ceil(box[2] / quantum) * quantum),
            int(np.ceil(box[3] / quantum) * quantum),
        )
        key = (str(m.get("kind", "text")), qbox)
        groups.setdefault(key, []).append((float(m.get("start", 0.0)), float(m.get("end", 0.0)), m))
    out: list[dict[str, Any]] = []
    for (kind, qbox), items in groups.items():
        items.sort(key=lambda x: x[0])
        cur_s, cur_e, cur_m = items[0]
        cur_box = [float(v) for v in cur_m["box"]]
        for s, e, m in items[1:]:
            if s <= cur_e + 0.06:
                cur_e = max(cur_e, e)
                b = m["box"]
                cur_box = [min(cur_box[0], b[0]), min(cur_box[1], b[1]), max(cur_box[2], b[2]), max(cur_box[3], b[3])]
            else:
                out.append({**cur_m, "start": cur_s, "end": cur_e, "box": cur_box})
                cur_s, cur_e, cur_m = s, e, m
                cur_box = [float(v) for v in m["box"]]
        out.append({**cur_m, "start": cur_s, "end": cur_e, "box": cur_box})
    out.sort(key=lambda m: m["start"])
    return out


class _IntervalIndex:
    """Keeps active interval payloads for monotonically increasing frame times."""

    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = sorted(items, key=lambda m: m.get("start", 0.0))
        self._ptr = 0
        self._heap: list[tuple[float, int]] = []
        self._active: set[int] = set()
        self._last_t = -1e18

    def update(self, t: float) -> set[int]:
        if t < self._last_t:
            # Time went backwards (should not happen); rebuild.
            self._ptr = 0
            self._heap.clear()
            self._active.clear()
        self._last_t = t
        while self._ptr < len(self.items) and self.items[self._ptr].get("start", 0.0) <= t:
            idx = self._ptr
            end = float(self.items[idx].get("end", 0.0))
            if end > t:
                self._active.add(idx)
                heapq.heappush(self._heap, (end, idx))
            self._ptr += 1
        while self._heap and self._heap[0][0] <= t:
            end, idx = heapq.heappop(self._heap)
            if end <= t:
                self._active.discard(idx)
        return self._active


def render_plan(
    plan_or_path: dict[str, Any] | str | Path,
    cfg: dict[str, Any],
    *,
    out: str | Path | None = None,
    encoder: str | None = None,
    start: float | None = None,
    duration: float | None = None,
    progress: bool = True,
    max_frames: int | None = None,
) -> Path:
    plan = load_plan(plan_or_path) if isinstance(plan_or_path, (str, Path)) else plan_or_path
    info = plan["source"]
    clip = plan.get("clip", {"start": 0.0, "duration": info["duration"]})
    clip_start = float(clip.get("start", 0.0))
    clip_duration = float(clip.get("duration", info["duration"]))
    mask_offset = 0.0
    if start is not None or duration is not None:
        sub_start = max(0.0, float(start or 0.0))
        avail = max(0.0, clip_duration - sub_start)
        sub_dur = float(duration) if duration is not None else avail
        sub_dur = min(sub_dur, avail)
        if sub_dur <= 0:
            raise ValueError("Empty render range")
        mask_offset = sub_start
        clip_start += sub_start
        clip_duration = sub_dur

    pc = copy.deepcopy(cfg)
    for key in ("faces", "text"):
        if key in plan.get("config", {}):
            pc[key] = copy.deepcopy(plan["config"][key])
    fcfg = pc["faces"]
    tcfg = pc["text"]
    tf = tuple(tcfg.get("fill_color_rgb", [43, 46, 54]))

    w, h = int(info["width"]), int(info["height"])
    fps = float(info["fps"])
    geo = FaceGeometry(plan.get("face_tracks", []), pc, frame_height=h)
    text_index = _IntervalIndex(_compact_masks(plan.get("text_masks", [])))
    region_index = _IntervalIndex(_compact_masks(plan.get("region_masks", []), quantum=2))

    out_path = Path(out) if out else output_path_for(
        pc, Path(info["name"]).stem, clip_start, clip_duration
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".part")
    if tmp_path.exists():
        try:
            tmp_path.unlink()
        except OSError:
            pass

    t0 = time.time()
    last_log = t0
    frame_count = 0
    n_face_masks = 0
    n_text_masks = 0
    # ffmpeg may emit one or two frames past the requested clip boundary
    # (7202 instead of 7200 for a 240 s clip).  Those frames lie after every
    # mask interval has ended, so the last frame would be published without
    # any masks.  Cap the loop at the exact clip duration.
    expected_frames = int(round(clip_duration * fps)) if clip_duration > 0 and fps > 0 else 0
    frame_limit = expected_frames
    if max_frames is not None:
        frame_limit = min(expected_frames, max_frames) if expected_frames > 0 else max_frames
    if progress:
        print(f"[render] {info['name']} [{clip_start:.1f}s +{clip_duration:.1f}s] {w}x{h}@{fps:.2f} "
              f"encoder={encoder or pc['encoding'].get('encoder')} -> {out_path}", flush=True)

    has_audio = bool(info.get("audio_codec"))
    amode = audio_mode(pc) if has_audio else "copy"
    audio_filter: str | None = None
    audio_before = None
    if has_audio and amode == "yt":
        if progress:
            print(f"[audio] mode=yt target={audio_settings(pc)['target_lufs']} LUFS, "
                  f"TP {audio_settings(pc)['true_peak_db']} dBTP, AAC {audio_settings(pc)['bitrate']} @ {audio_settings(pc)['sample_rate']} Hz", flush=True)
        audio_filter, audio_before = prepare_audio_normalization(
            info["path"], pc, start=clip_start, duration=clip_duration, progress=progress,
        )
        if not audio_filter:
            # No measurable audio: fall back to stream copy.
            amode = "copy"
    writer = FrameWriter(
        tmp_path, info["path"], w, h, fps, pc,
        encoder=encoder, start=clip_start, duration=clip_duration,
        audio=True, has_audio=has_audio,
        audio_mode=("yt" if audio_filter else "copy"), audio_filter=audio_filter,
    )
    try:
        for frame in iter_frames(info["path"], w, h, start=clip_start, duration=clip_duration):
            if frame_limit > 0 and frame_count >= frame_limit:
                break
            t = frame_count / fps
            t_mask = mask_offset + t
            # 1) text and region masks (never inside protected code rows)
            active = text_index.update(t_mask)
            for idx in active:
                m = text_index.items[idx]
                fill_rect(frame, tuple(m["box"]), rgb=tf)
                n_text_masks += 1
            if region_index.items:
                for idx in region_index.update(t_mask):
                    m = region_index.items[idx]
                    fill_rect(frame, tuple(m["box"]), rgb=tf)
            # 2) faces: opaque capsules; static portraits are pixelated by default
            masks = geo.masks_with_styles_at(t_mask)
            if masks:
                draw_face_masks(frame, masks, pc)
                n_face_masks += len(masks)
            boxes = [b for b, _ in masks]
            writer.write(frame)
            frame_count += 1
            now = time.time()
            if progress and now - last_log >= 5.0:
                elapsed = max(now - t0, 1e-6)
                spd = frame_count / elapsed
                eta = max(0.0, (clip_duration - frame_count / fps)) / max(spd, 1e-6)
                print(f"[render] t={frame_count/fps:7.1f}s  {spd:5.1f} fps  ETA {eta/60:5.1f} min  "
                      f"faces={len(boxes)}  text={len(active)}", flush=True)
                last_log = now
        writer.close()
    except BaseException:
        writer.abort()
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise

    if tmp_path.exists() and tmp_path.stat().st_size > 0:
        if out_path.exists():
            out_path.unlink()
        tmp_path.replace(out_path)
    elapsed = time.time() - t0
    if progress:
        print(f"[render] done {frame_count} frames in {elapsed:.1f}s ({frame_count/max(elapsed,1e-6):.1f} fps) -> {out_path}", flush=True)

    if has_audio and audio_filter:
        after = measure_output_audio(out_path, pc)
        retried = False
        if after is not None:
            ok, issues = audio_ok(after, pc)
            if not ok:
                # Cheap correction: normalise only the audio stream of the
                # finished file and remux, leaving the H.264 video untouched.
                if progress:
                    print(f"[audio] post-check: {'; '.join(issues)} -> remuxing audio only", flush=True)
                retry_cfg = copy.deepcopy(pc)
                tp = float(audio_settings(pc)["true_peak_db"]) - 0.5
                retry_cfg["encoding"].setdefault("audio_normalization", {})["true_peak_db"] = tp
                remux_audio_normalized(out_path, out_path, retry_cfg, progress=progress)
                after2 = measure_output_audio(out_path, pc)
                if after2 is not None:
                    after = after2
                retried = True
            ok, issues = audio_ok(after, pc)
            report = {
                "output": str(out_path),
                "mode": "yt",
                "retried_audio_remux": retried,
                "before": audio_before.to_dict() if audio_before is not None else None,
                "after": after.to_dict(),
                "passed": ok,
                "issues": issues,
            }
            adir = work_dir(pc) / "audits"
            adir.mkdir(parents=True, exist_ok=True)
            (adir / f"{out_path.stem}_audio.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
            if progress:
                ai = after.as_float("input_i")
                atp = after.as_float("input_tp")
                alra = after.as_float("input_lra")
                print(f"[audio] final: {ai if ai is not None else '?'} LUFS, TP {atp if atp is not None else '?'} dBTP, "
                      f"LRA {alra if alra is not None else '?'} -> {'OK' if ok else 'CHECK: ' + '; '.join(issues)}", flush=True)
    return out_path
