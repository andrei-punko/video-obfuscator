from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from .analyze import analyze_video, clip_name, load_plan, plan_path_for
from .audio import audio_mode, audio_ok, measure_output_audio
from .audit import audit_faces, save_audit_report
from .config import input_dir, load_config, output_dir, work_dir
from .probe import list_videos, probe_video
from .render import output_path_for, render_plan
from .review import make_review_sheets


def _apply_audio_override(cfg: dict[str, Any], args: argparse.Namespace) -> None:
    a = getattr(args, "audio", None)
    if a:
        cfg.setdefault("encoding", {})["audio"] = a


def _resolve_video(target: str, cfg: dict[str, Any]) -> Path:
    p = Path(target)
    if p.exists() and p.is_file():
        return p.resolve()
    cand = input_dir(cfg) / target
    if cand.exists():
        return cand
    # exact stem/name match in input dir
    for v in list_videos(input_dir(cfg)):
        if v.stem == target or v.name == target:
            return v
    # substring match if unambiguous
    matches = [v for v in list_videos(input_dir(cfg)) if target.lower() in v.name.lower()]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        names = ", ".join(v.name for v in matches[:6])
        raise SystemExit(f"Ambiguous target '{target}': {names}")
    raise SystemExit(f"Video not found: {target}")


def cmd_inventory(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    d = Path(args.input_dir) if args.input_dir else input_dir(cfg)
    vids = list_videos(d)
    rows = []
    total_dur = 0.0
    total_size = 0
    for v in vids:
        try:
            info = probe_video(v)
        except Exception as e:
            print(f"[inventory] ERROR {v.name}: {e}", file=sys.stderr)
            continue
        rows.append(info.to_dict())
        total_dur += info.duration
        total_size += info.size_bytes
        print(f"{info.name:36s} {int(info.duration//3600)}:{int(info.duration%3600//60):02d}:{int(info.duration%60):02d}  "
              f"{info.width}x{info.height} {info.fps:4.1f}fps  {info.video_bitrate/1e6:4.1f}M  {info.size_bytes/2**30:5.2f}GiB")
    print(f"TOTAL {len(rows)} videos, {total_dur/3600:.2f} h, {total_size/2**30:.2f} GiB")
    out = work_dir(cfg) / "inventory.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"input_dir": str(d), "videos": rows, "total_duration": total_dur, "total_size": total_size},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[inventory] -> {out}")
    return 0


def _common_analysis_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--start", type=float, default=0.0, help="clip start in source seconds")
    p.add_argument("--duration", type=float, default=None, help="clip duration in seconds")
    p.add_argument("--face-fps", type=float, default=None)
    p.add_argument("--ocr-fps", type=float, default=None)
    p.add_argument("--no-text", action="store_true", help="disable OCR/text masking")
    p.add_argument("--out-plan", default=None)


def cmd_analyze(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    targets = _batch_targets(args, cfg)
    if not targets:
        return 1
    for target in targets:
        v = _resolve_video(target, cfg)
        analyze_video(v, cfg, start=args.start, duration=args.duration, face_fps=args.face_fps,
                      ocr_fps=args.ocr_fps, enable_text=(False if args.no_text else None), plan_out=args.out_plan)
    return 0


def _batch_targets(args: argparse.Namespace, cfg: dict[str, Any]) -> list[str]:
    if getattr(args, "all", False) or getattr(args, "target", None) in (None, "all"):
        vids = list_videos(input_dir(cfg))
        only = getattr(args, "only", None)
        if only:
            keys = [k.strip().lower() for k in only.split(",") if k.strip()]
            vids = [v for v in vids if any(k in v.name.lower() for k in keys)]
        return [str(v) for v in vids]
    return [args.target]


def _trim_args(args: argparse.Namespace) -> tuple[float, float | None] | None:
    """Sub-range relative to the plan clip when --start/--duration were supplied."""
    s = float(getattr(args, "start", 0.0) or 0.0)
    d = getattr(args, "duration", None)
    if s == 0.0 and d is None:
        return None
    return max(0.0, s), (float(d) if d is not None else None)


def cmd_render(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    _apply_audio_override(cfg, args)
    target = Path(args.plan)
    from_plan_file = target.exists()
    if not from_plan_file:
        # allow video name + clip args to locate a plan
        v = _resolve_video(args.plan, cfg)
        target = plan_path_for(cfg, v.stem, args.start, args.duration)
    if not target.exists():
        raise SystemExit(f"Plan not found: {target}")
    plan = load_plan(target)
    info = plan["source"]
    stem = Path(info["name"]).stem
    c_start, c_dur = float(plan["clip"]["start"]), float(plan["clip"]["duration"])
    # --start/--duration trim inside a plan file, but only locate the plan when a
    # video name was given (the plan already represents that clip).
    trim = _trim_args(args) if from_plan_file else None
    if trim is not None:
        trim_start, trim_dur = trim
        avail = c_dur - trim_start
        if avail <= 0:
            raise SystemExit(f"--start {trim_start} is outside the plan clip ({c_dur}s)")
        if trim_dur is None or trim_dur > avail:
            trim_dur = avail
        out = args.out or output_path_for(cfg, stem, c_start + trim_start, trim_dur)
        render_plan(plan, cfg, out=out, encoder=args.encoder, start=trim_start, duration=trim_dur,
                    max_frames=args.max_frames)
    else:
        out = args.out or output_path_for(cfg, stem, c_start, c_dur)
        render_plan(plan, cfg, out=out, encoder=args.encoder, start=None, duration=None, max_frames=args.max_frames)
    if args.preview:
        t0, td = trim if trim is not None else (0.0, None)
        make_review_sheets(plan, cfg, interval=args.review_interval, sub_start=t0, sub_duration=td)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    _apply_audio_override(cfg, args)
    v = _resolve_video(args.target, cfg)
    ppath = Path(args.out_plan) if getattr(args, "out_plan", None) else plan_path_for(cfg, v.stem, args.start, args.duration)
    if args.reanalyze or not ppath.exists():
        analyze_video(v, cfg, start=args.start, duration=args.duration, face_fps=args.face_fps,
                      ocr_fps=args.ocr_fps, enable_text=(False if args.no_text else None), plan_out=ppath)
    else:
        print(f"[run] reusing plan {ppath} (use --reanalyze to rebuild)", flush=True)
    out = args.out or output_path_for(cfg, v.stem, args.start, args.duration)
    render_plan(ppath, cfg, out=out, encoder=args.encoder, max_frames=args.max_frames)
    if args.preview:
        make_review_sheets(load_plan(ppath), cfg, interval=args.review_interval)
    return 0


def cmd_preview(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    target = Path(args.plan)
    from_plan_file = target.exists()
    if not from_plan_file:
        v = _resolve_video(args.plan, cfg)
        target = plan_path_for(cfg, v.stem, args.start, args.duration)
    if not target.exists():
        raise SystemExit(f"Plan not found: {target}. Run analyze first.")
    plan = load_plan(target)
    trim = _trim_args(args) if from_plan_file else None
    t0, td = trim if trim is not None else (0.0, None)
    make_review_sheets(plan, cfg, interval=args.interval, cols=args.cols, max_sheets=args.max_sheets,
                       sub_start=t0, sub_duration=td)
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    _apply_audio_override(cfg, args)
    vids = list_videos(input_dir(cfg))
    if args.only:
        keys = [k.strip().lower() for k in args.only.split(",") if k.strip()]
        vids = [v for v in vids if any(k in v.name.lower() for k in keys)]
    if args.limit:
        vids = vids[:args.limit]
    results = []
    t0 = time.time()
    for i, v in enumerate(vids, 1):
        out = output_path_for(cfg, v.stem)
        ppath = plan_path_for(cfg, v.stem)
        try:
            if out.exists() and not args.force:
                print(f"[batch {i}/{len(vids)}] skip (exists): {out.name}", flush=True)
                results.append({"video": v.name, "status": "skipped", "output": str(out)})
                continue
            print(f"[batch {i}/{len(vids)}] {v.name}", flush=True)
            if args.force or not ppath.exists():
                analyze_video(v, cfg, plan_out=ppath, face_fps=args.face_fps, ocr_fps=args.ocr_fps)
            if args.analyze_only:
                results.append({"video": v.name, "status": "analyzed", "plan": str(ppath)})
                continue
            render_plan(ppath, cfg, out=out, encoder=args.encoder)
            if args.preview:
                make_review_sheets(load_plan(ppath), cfg)
            results.append({"video": v.name, "status": "done", "output": str(out)})
        except Exception as e:
            print(f"[batch {i}/{len(vids)}] FAILED {v.name}: {type(e).__name__}: {e}", flush=True)
            results.append({"video": v.name, "status": "failed", "error": f"{type(e).__name__}: {e}"})
    summary = work_dir(cfg) / "batch_last.json"
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text(json.dumps({"elapsed_sec": round(time.time() - t0, 1), "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    done = sum(1 for r in results if r["status"] == "done")
    failed = sum(1 for r in results if r["status"] == "failed")
    print(f"[batch] finished: {done} done, {failed} failed, {len(results)-done-failed} skipped/analyzed; summary -> {summary}")
    return 0 if failed == 0 else 2


def cmd_audit(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    _apply_audio_override(cfg, args)
    p = Path(args.output)
    if not p.exists():
        cand = output_dir(cfg) / args.output
        p = cand if cand.exists() else p
    if not p.exists():
        raise SystemExit(f"Output video not found: {args.output}")
    # Plan is optional: explicit --plan or auto-inferred from <stem>_anonymized.mp4.
    plan_arg = args.plan
    if plan_arg is None:
        stem = p.stem
        if stem.endswith("_anonymized"):
            cand = work_dir(cfg) / "plans" / f"{stem[:-len('_anonymized')]}.json"
            if cand.exists():
                plan_arg = str(cand)
    rep = audit_faces(p, cfg, sample_fps=args.fps, conf_threshold=args.conf, start=args.start, duration=args.duration,
                      plan=plan_arg, plan_offset=float(args.plan_offset or 0.0))
    if plan_arg:
        print(f"[audit] plan: {plan_arg} (offset {float(args.plan_offset or 0.0):.2f}s)")
    # Audio delivery check (integrated loudness + true peak), independent of the render log.
    amode = audio_mode(cfg)
    if amode != "skip":
        ast = measure_output_audio(p, cfg)
        if ast is not None:
            if amode == "yt":
                ok, issues = audio_ok(ast, cfg)
                verdict = "OK" if ok else "CHECK: " + "; ".join(issues)
            else:
                # Archive copy mode: loudness is reported for information only.
                ok, issues = True, []
                verdict = "measured (copy mode, normalization not required)"
            rep["audio"] = {"stats": ast.to_dict(), "passed": ok, "issues": issues, "mode_expected": amode}
            print(f"[audit] audio: {ast.input_i} LUFS, TP {ast.input_tp} dBTP, LRA {ast.input_lra} -> {verdict}")
            if not ok:
                rep["passed"] = False
    out = save_audit_report(rep, cfg)
    print(f"[audit] report -> {out}")
    if rep["findings"]:
        for f in rep["findings"][:10]:
            print(f"  t={f['t']:.1f}s: {[(round(d[0]), round(d[1]), round(d[2]), round(d[3]), round(d[4], 2)) for d in f['faces']]}")
    return 0 if rep["passed"] else 1


def _parse_box(text: str, w: int | None, h: int | None) -> list[int]:
    parts = [float(x) for x in text.split(",")]
    if len(parts) != 4:
        raise SystemExit("--box must be x0,y0,x1,y1")
    if max(parts) <= 1.0001 and min(parts) >= 0.0:
        if not w or not h:
            raise SystemExit("Relative box needs image size; use absolute pixels")
        parts = [parts[0] * w, parts[1] * h, parts[2] * w, parts[3] * h]
    return [int(round(v)) for v in parts]


def _open_plan_arg(name: str, cfg: dict[str, Any], start: float, duration: float | None) -> tuple[Path, dict[str, Any]]:
    p = Path(name)
    if not p.exists():
        v = _resolve_video(name, cfg)
        p = plan_path_for(cfg, v.stem, start, duration)
    if not p.exists():
        raise SystemExit(f"Plan not found: {p}")
    return p, load_plan(p)


def cmd_mask_region(args: argparse.Namespace) -> int:
    """Manually cover a whole region for a time interval (chat panel, personal doc...)."""
    cfg = load_config(args.config)
    p, plan = _open_plan_arg(args.plan, cfg, args.start, args.duration)
    info = plan["source"]
    w, h = int(info["width"]), int(info["height"])
    c_start = float(plan["clip"]["start"])
    c_dur = float(plan["clip"]["duration"])
    # Times are relative to the plan clip.
    t0 = max(0.0, float(args.from_time))
    t1 = float(args.to_time) if args.to_time is not None else c_dur
    t1 = min(c_dur, t1)
    if t1 <= t0:
        raise SystemExit(f"Empty interval: {t0}..{t1}")
    box = _parse_box(args.box, w, h)
    plan.setdefault("region_masks", []).append({
        "start": round(t0, 3), "end": round(t1, 3), "box": box,
        "kind": "manual", "label": args.label or "manual region", "sample_t": round(t0, 3),
    })
    p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[mask-region] {p.name}: + {box} on {t0:.2f}..{t1:.2f}s (clip-relative)")
    return 0


def cmd_allow_box(args: argparse.Namespace) -> int:
    """Remove auto text/region masks inside a rectangle (restore a useful document/chat)."""
    cfg = load_config(args.config)
    p, plan = _open_plan_arg(args.plan, cfg, args.start, args.duration)
    info = plan["source"]
    w, h = int(info["width"]), int(info["height"])
    c_dur = float(plan["clip"]["duration"])
    t0 = max(0.0, float(args.from_time))
    t1 = float(args.to_time) if args.to_time is not None else c_dur
    x0, y0, x1, y1 = _parse_box(args.box, w, h)

    def inside(m: dict) -> bool:
        bx0, by0, bx1, by1 = m["box"]
        cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
        overlaps_t = float(m.get("end", 0)) > t0 and float(m.get("start", 0)) < t1
        return overlaps_t and x0 <= cx <= x1 and y0 <= cy <= y1

    before = (len(plan.get("text_masks", [])), len(plan.get("region_masks", [])))
    plan["text_masks"] = [m for m in plan.get("text_masks", []) if not inside(m)]
    plan["region_masks"] = [m for m in plan.get("region_masks", []) if not inside(m)]
    after = (len(plan["text_masks"]), len(plan["region_masks"]))
    p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[allow-box] {p.name}: text masks {before[0]}->{after[0]}, region masks {before[1]}->{after[1]}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="video_obfuscator", description="Anonymize interview videos: faces and participant names masked, code and other text kept readable.")
    p.add_argument("--config", default=None, help="path to config.yaml (default: project config.yaml)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("inventory", help="list videos and probe metadata")
    sp.add_argument("--input-dir", default=None)
    sp.set_defaults(func=cmd_inventory)

    sp = sub.add_parser("analyze", help="detect faces, participant names and address-bar URLs, write plan.json")
    sp.add_argument("target", nargs="?", default="all", help="video file, name, or 'all'")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("--only", default=None, help="comma-separated substrings to filter when target=all")
    _common_analysis_args(sp)
    sp.set_defaults(func=cmd_analyze)

    sp = sub.add_parser("render", help="render a plan to output mp4")
    sp.add_argument("plan", help="plan json path or video target with an existing plan")
    sp.add_argument("--out", default=None)
    sp.add_argument("--encoder", choices=["nvenc", "qsv", "x264"], default=None)
    sp.add_argument("--audio", choices=["yt", "copy"], default=None, help="yt = normalize for YouTube (default from config), copy = keep original audio")
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=None)
    sp.add_argument("--max-frames", type=int, default=None)
    sp.add_argument("--preview", action="store_true")
    sp.add_argument("--review-interval", type=float, default=30.0)
    sp.set_defaults(func=cmd_render)

    sp = sub.add_parser("run", help="analyze (if needed) and render one video or clip")
    sp.add_argument("target")
    sp.add_argument("--out", default=None)
    sp.add_argument("--encoder", choices=["nvenc", "qsv", "x264"], default=None)
    sp.add_argument("--audio", choices=["yt", "copy"], default=None, help="yt = normalize for YouTube (default from config), copy = keep original audio")
    sp.add_argument("--reanalyze", action="store_true")
    sp.add_argument("--preview", action="store_true")
    sp.add_argument("--review-interval", type=float, default=30.0)
    sp.add_argument("--max-frames", type=int, default=None)
    _common_analysis_args(sp)
    sp.set_defaults(func=cmd_run)

    sp = sub.add_parser("preview", help="make original|masked review sheets from a plan")
    sp.add_argument("plan")
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=None)
    sp.add_argument("--interval", type=float, default=30.0)
    sp.add_argument("--cols", type=int, default=3)
    sp.add_argument("--max-sheets", type=int, default=None)
    sp.set_defaults(func=cmd_preview)

    sp = sub.add_parser("audit", help="scan a rendered file for still-visible faces")
    sp.add_argument("output", help="rendered mp4 (path or name in output dir)")
    sp.add_argument("--fps", type=float, default=1.0)
    sp.add_argument("--conf", type=float, default=0.20)
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=None)
    sp.add_argument("--audio", choices=["yt", "copy", "skip"], default=None,
                    help="expected audio mode: yt checks loudness targets, copy/skip only measure or skip audio")
    sp.add_argument("--plan", default=None, help="plan JSON; detections inside planned face masks are ignored as mask artefacts")
    sp.add_argument("--plan-offset", type=float, default=0.0,
                    help="time offset (seconds) from the start of the rendered file to plan-clip time (for trimmed renders)")
    sp.set_defaults(func=cmd_audit)

    sp = sub.add_parser("mask-region", help="manually cover a region for a clip-relative time interval")
    sp.add_argument("plan", help="plan json path or video target")
    sp.add_argument("--from", dest="from_time", type=float, default=0.0)
    sp.add_argument("--to", dest="to_time", type=float, default=None)
    sp.add_argument("--box", required=True, help="x0,y0,x1,y1 in pixels (or 0..1 fractions)")
    sp.add_argument("--label", default=None)
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=None)
    sp.set_defaults(func=cmd_mask_region)

    sp = sub.add_parser("allow-box", help="remove automatic text/region masks inside a region (restore useful content)")
    sp.add_argument("plan", help="plan json path or video target")
    sp.add_argument("--from", dest="from_time", type=float, default=0.0)
    sp.add_argument("--to", dest="to_time", type=float, default=None)
    sp.add_argument("--box", required=True, help="x0,y0,x1,y1 in pixels (or 0..1 fractions)")
    sp.add_argument("--start", type=float, default=0.0)
    sp.add_argument("--duration", type=float, default=None)
    sp.set_defaults(func=cmd_allow_box)

    sp = sub.add_parser("batch", help="process videos from input dir (resumable)")
    sp.add_argument("--only", default=None)
    sp.add_argument("--limit", type=int, default=None)
    sp.add_argument("--force", action="store_true", help="re-analyze/re-render even if outputs exist")
    sp.add_argument("--analyze-only", action="store_true")
    sp.add_argument("--preview", action="store_true")
    sp.add_argument("--encoder", choices=["nvenc", "qsv", "x264"], default=None)
    sp.add_argument("--audio", choices=["yt", "copy"], default=None, help="yt = normalize for YouTube (default from config), copy = keep original audio")
    sp.add_argument("--face-fps", type=float, default=None, help="override sampling.face_fps (e.g. 2 for a faster batch)")
    sp.add_argument("--ocr-fps", type=float, default=None, help="override sampling.ocr_fps (e.g. 0.5 for a faster batch)")
    sp.set_defaults(func=cmd_batch)
    return p


def main(argv: list[str] | None = None) -> int:
    p = build_parser()
    args = p.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    return int(args.func(args) or 0)
