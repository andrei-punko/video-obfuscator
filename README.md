# video-obfuscator

[![CI](https://github.com/andrei-punko/video-obfuscator/actions/workflows/ci.yml/badge.svg)](https://github.com/andrei-punko/video-obfuscator/actions/workflows/ci.yml)

English | [Русский](README.ru.md)

A local video anonymizer for interview recordings. It covers faces with a coarse pixel mosaic inside opaque capsules (live faces) and discs (static portraits) and masks participant captions that contain a first name or surname. All other screen text — task statements, code, documents, chats — is left untouched. The result is rendered in a single H.264 pass and verified by automated auditing.

> This is not a guarantee of anonymity. Always review the finished video manually before publishing.

## What the project does

- **Participant labels:** full-frame OCR plus zoomed face-crop OCR find captions; only captions that look like a person's name or surname (including camera-off tiles) are masked. Names already seen in earlier frames stay masked through short face-loss/occlusion gaps. Contacts (phone/e-mail) are masked anywhere, and URL/domain text in the top browser strip plus URL-derived identifiers (e.g. a room slug in the page header) are also masked. Initials-only labels (`И. П.`, `IP`) and UI captions stay visible.
- **Faces:** **all** detected faces — both live webcam faces and static portraits/profile photos — are covered by default with a coarse **pixel mosaic** (`faces.mask_style: pixelate`) rather than a solid fill. Live faces use a capsule; static portraits use a disc covering the whole avatar; the mosaic is built from the underlying image and clipped to the mask shape. Faces are tracked and stabilised between samples, and each mask is expanded according to the `faces` settings.
- **Other screen text untouched:** task statements, code, documents, and chats are not masked.
- **Review and manual edits:** `preview` builds "original | mask" contact sheets, and `mask-region` / `allow-box` add or remove masks in the plan by hand.
- **YouTube audio:** `encoding.audio: yt` (default) performs two-pass loudness normalisation (`loudnorm` to −14 LUFS / −1.5 dBTP) and encodes AAC-LC 48 kHz stereo at a 384k target bitrate; `--audio copy` leaves the original track untouched.
- **Encoding:** a single ffmpeg transcode pass: `nvenc` (NVIDIA), `qsv` (Intel Quick Sync), or `x264` (CPU).
- **Audit:** a separate `audit` command (not run automatically by `render`/`run`/`batch`) independently scans the finished file for remaining faces and checks loudness; the report is saved in `work/audits/`. The final loudness check itself runs automatically inside `render`.

## Example

![Synthetic example: original interview frame and the obfuscated result](docs/example.png)

A synthetic example (not a real interview frame): on the left is the original mock screen, on the right is the result after processing — faces are pixelated, participant names (including the chat sender) and the address-bar URL are masked, while code and chat messages stay readable.

## Requirements

- Windows 10/11 x64 or Linux x64. Commands below are shown for PowerShell on Windows and bash on Linux.
- **Python 3.12** (installed into the `.venv` virtual environment).
- **ffmpeg and ffprobe in `PATH`** — a build with `libx264` and, for hardware encoding, NVENC (NVIDIA) and/or QSV (Intel, mainly Windows).
- **NVIDIA GPU and current NVIDIA driver** for PyTorch CUDA and ONNX Runtime GPU (tested on an RTX 3060 12 GB). As a rough reference, expect about 6 GB of VRAM, but that is not a measured benchmark and not a guarantee for every resolution or setting. Without NVIDIA the project can technically run on CPU (`--encoder x264`, OCR/detectors on CPU), but it will be very slow.
- **Optional:** an Intel GPU with a driver supporting Quick Sync (Intel Arc A310 in our tests) for the `qsv` encoder. **An Intel GPU is not required:** the project does not depend on it; by default video is encoded via NVENC on NVIDIA, and everything works the same without Intel — only `--encoder qsv` (and parallel rendering on a second encoder; on Linux QSV depends on the ffmpeg build and driver) becomes unavailable. On Linux without NVIDIA use `--encoder x264`.
- **Optional:** Git, if the project is cloned or updated via git. The test suite runs on Linux in CI, and the full pipeline supports both Windows and Linux.
- Model weights are **not included in the repository** and are downloaded by `scripts/download_models.py`.
- Tests use `pytest` (included in `requirements.txt`); tests do not require network, GPU, ffmpeg, or model files.

## Installation

### 1. System components

**Windows:** open PowerShell and install Python 3.12 and ffmpeg (the Gyan.FFmpeg full build includes NVENC, QSV, and libx264):

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Gyan.FFmpeg
# optional, if you need git
winget install -e --id Git.Git
```

If `winget` is unavailable: download Python 3.12 from [python.org](https://www.python.org/downloads/windows/) and ffmpeg from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) (full build) or [BtbN](https://github.com/BtbN/FFmpeg-Builds/releases), unpack it, for example, to `C:\ffmpeg`, and add `C:\ffmpeg\bin` to the `PATH` environment variable. After installation, **close and reopen the terminal** so `PATH` is refreshed.

**Linux (Debian/Ubuntu example):**

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv ffmpeg
# headless/server only (OpenCV runtime libraries):
sudo apt install -y libgl1 libglib2.0-0
```

The ffmpeg package must provide `libx264`; for NVIDIA encoding it must also include `h264_nvenc`. On other distributions install the equivalent packages with your package manager.

Verify the tools:

```powershell
py -3.12 --version
ffmpeg -version
ffmpeg -hide_banner -encoders | findstr /I "nvenc qsv libx264"
```

```bash
python3.12 --version
ffmpeg -version
ffmpeg -hide_banner -encoders | grep -E "nvenc|qsv|libx264"
```

The encoder list should include `h264_nvenc` (NVIDIA), `h264_qsv` (Intel, Windows builds), and `libx264`. On Linux without NVIDIA use `--encoder x264`.

GPU drivers:

- **NVIDIA:** current proprietary driver. Check the card and driver: `nvidia-smi`.
- **Intel (QSV only, optional, mainly Windows):** current Intel Arc Graphics driver. If you do not need QSV, installing it is optional.

### 2. Python virtual environment

From the project root.

**Windows:**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

If PowerShell blocks `Activate.ps1`, either allow scripts for the current window:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.venv\Scripts\Activate.ps1
```

or skip activation entirely and call `.venv\Scripts\python.exe` directly — all command examples in this README use that form.

**Linux:**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

On Linux `.venv\Scripts\python.exe` in the examples below means `.venv/bin/python`, and `scripts/run_detached.py` works on POSIX as well (uses a new session).

### 3. Python dependencies

**Windows (and Linux with NVIDIA GPU):** first install the CUDA build of PyTorch (it is not on regular PyPI), then the remaining dependencies:

```powershell
pip install torch==2.14.1+cu130 torchvision==0.29.1+cu130 --index-url https://download.pytorch.org/whl/cu130
pip install -r requirements.txt
```

**Linux without NVIDIA:** plain PyTorch from PyPI is enough:

```bash
pip install -r requirements.txt
```

`requirements.txt` uses environment markers: on Windows it pins `torch==2.14.1+cu130`/`torchvision==0.29.1+cu130`, on Linux/macOS it pins the regular `2.14.1`/`0.29.1` wheels, so the second command does not reinstall the CUDA build installed in the first step. `onnxruntime-gpu` falls back to CPU if CUDA libraries are unavailable; for a CPU-only Linux machine you can replace it with `onnxruntime` (OCR will run slower).

Verify that PyTorch sees the GPU:

```powershell
python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
```

Expected output: `2.14.1+cu130 True <your NVIDIA GPU name>`. If it prints `False`, update the NVIDIA driver and check that the CUDA build of torch is installed rather than the PyPI version.

### 4. Models

```powershell
.venv\Scripts\python.exe scripts\download_models.py
```

What the model download script does:

- downloads `yolov8m-face-lindevs.pt` from `lindevs/yolov8-face` releases into `models/` (streamed, with file size and format validation, printing size and SHA-256); on a repeated run, a valid existing file is not downloaded again;
- optionally `--face-model s` downloads `yolov8s-face-lindevs.pt`; `--skip-ocr` skips the OCR warm-up;
- initialises `OcrEngine` so that RapidOCR downloads and warms up the PP-OCRv5 models (detector + Cyrillic-capable recognition). If OCR warm-up fails, the script prints a warning but exits successfully: RapidOCR will retry the download on first use. The RapidOCR models themselves live in the RapidOCR cache, not in the repository.

### 5. Verify the installation

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m video_obfuscator --help
```

The tests should pass (80 tests), and `--help` should list the subcommands. Then continue to the Quick start section.

## Quick start

### Where videos come from and where results go

By default (see `config.yaml`) the directories are relative to the project root:

| Purpose | Config key | Default | Environment variable |
|---|---|---|---|
| Source videos | `paths.input_dir` | `input/` | `VO_INPUT_DIR` |
| Finished videos | `paths.output_dir` | `output/` | `VO_OUTPUT_DIR` |
| Plans, previews, audits | `paths.work_dir` | `work/` | `VO_WORK_DIR` |
| Model weights | `paths.models_dir` | `models/` | `VO_MODELS_DIR` |

Configuration options:

1. Put videos into `input/` (the directory is ignored by git).
2. Create a local `config.local.yaml` (ignored by git) that is deep-merged with `config.yaml`:

   ```yaml
   paths:
     input_dir: "D:/Videos/Interviews"
   ```

3. Set the environment variables `VO_INPUT_DIR`, `VO_OUTPUT_DIR`, `VO_WORK_DIR`, `VO_MODELS_DIR` — they have the highest priority.

The global `--config PATH` flag is specified **before** the subcommand name, for example `python -m video_obfuscator --config my.yaml inventory`. An explicitly provided config replaces `config.yaml` and is **not** merged with `config.local.yaml` (missing keys fall back to built-in defaults).

`input/` processes top-level video files with `.mp4`, `.mkv`, `.mov`, `.m4v`, `.avi`, `.webm` extensions (non-recursive).

### Basic commands

```powershell
# 1. Video list and metadata (work/inventory.json)
.venv\Scripts\python.exe -m video_obfuscator inventory

# 2. Analyse a fragment of the source video: starting at 60 s, 30 s long
.venv\Scripts\python.exe -m video_obfuscator analyze "video.mp4" --start 60 --duration 30
# -> work/plans/video__60s_30s.json

# 3. "Original | mask" review sheets (work/reviews/video__60s_30s/sheet_*.jpg)
.venv\Scripts\python.exe -m video_obfuscator preview "work/plans/video__60s_30s.json"

# 4. Render from the plan (audio=yt and the config encoder by default)
.venv\Scripts\python.exe -m video_obfuscator render "work/plans/video__60s_30s.json"
# -> output/video__60s_30s_anonymized.mp4
# Archive version with the original audio, without normalisation:
# .venv\Scripts\python.exe -m video_obfuscator render "work/plans/video__60s_30s.json" --audio copy --out "output/video__60s_30s_archive.mp4"

# 5. Audit the finished file (by path or by name in output/)
# This is a separate step: render/run/batch do not run the face audit themselves.
.venv\Scripts\python.exe -m video_obfuscator audit "output/video__60s_30s_anonymized.mp4" --fps 1

# 6. Analyse + render a single video or fragment in one command
.venv\Scripts\python.exe -m video_obfuscator run "video.mp4"
.venv\Scripts\python.exe -m video_obfuscator run "video.mp4" --start 60 --duration 30 --encoder x264
```

`TARGET` in `analyze`, `run`, and commands that accept a plan is a file path, a file name in `input_dir`, a stem, or an unambiguous substring of the name.

The plan and output file names are built from the stem and clip parameters: no trimming — `<stem>`; with `--start 60 --duration 30` — `<stem>__60s_30s`; with `--start` only — `<stem>__from_60s`. Whole seconds are written without a fractional part, fractional seconds to two decimal places (`__60.5s_30s`), so different ranges do not overwrite each other. The default output video is `output/<clip_name>_anonymized.mp4`. Plans live in `work/plans/<clip_name>.json`.

Complete list of options:

| Command | Options |
|---|---|
| `inventory` | `[--input-dir DIR]` |
| `analyze [TARGET]` | `TARGET` defaults to `all`; `--only a,b` (substring filter with `all`), `--start`, `--duration`, `--face-fps`, `--ocr-fps`, `--no-text`, `--out-plan PATH` |
| `preview PLAN` | `--interval` (default 30 s), `--cols` (3), `--max-sheets N`, `--start`, `--duration` |
| `render PLAN` | `--out PATH`, `--encoder nvenc\|qsv\|x264`, `--audio yt\|copy`, `--max-frames N`, `--preview`, `--review-interval` (30), `--start`, `--duration` |
| `run TARGET` | `--out PATH`, `--encoder nvenc\|qsv\|x264`, `--audio yt\|copy`, `--out-plan PATH`, `--reanalyze`, `--preview`, `--review-interval`, `--max-frames N`, `--start`, `--duration`, `--face-fps`, `--ocr-fps`, `--no-text` |
| `audit OUTPUT` | `--fps` (1.0), `--conf` (0.20), `--start`, `--duration`, `--audio yt\|copy\|skip` (from config by default), `--plan PATH`, `--plan-offset SEC` |
| `mask-region PLAN` | `--box x0,y0,x1,y1` (required), `--from`, `--to`, `--label`, `--start`, `--duration` |
| `allow-box PLAN` | `--box x0,y0,x1,y1` (required), `--from`, `--to`, `--start`, `--duration` |
| `batch` | `--only a,b`, `--limit N`, `--force`, `--analyze-only`, `--preview`, `--encoder`, `--audio`, `--face-fps`, `--ocr-fps` |

Argument notes:

- `analyze`/`run`: `--start` and `--duration` are specified in **seconds of the source video** and cut the clip for analysis and rendering. `--no-text` disables OCR and all text masks (name captions and address-bar URLs); faces are still masked. `--reanalyze` in `run` rebuilds the plan; otherwise an existing plan is reused.
- `run` without `--reanalyze` uses an existing plan if one is present; `--out-plan PATH` sets a different location for the plan. `--preview` additionally builds review sheets after rendering. `run` does not run the face audit — run `audit` separately afterwards (the finished file's loudness is still checked automatically inside `render`).
- `render PLAN`: if `PLAN` is a path to a JSON plan, `--start`/`--duration` cut a sub-range **inside the plan clip** (seconds relative to the plan start), masks and audio are shifted accordingly, and the output file name and review sheets are derived from that sub-range. If `PLAN` is a video name, `--start`/`--duration` only help locate an existing plan for that clip and do not trim it again. `--preview` builds review sheets at `--review-interval` spacing. `--max-frames N` limits the number of frames (handy for a quick check).
- `preview`: for a JSON plan path, `--start`/`--duration` set a sub-range inside the plan clip; for a video name they only locate the plan. `--interval` sets the spacing between frames, `--cols` the number of columns per sheet, and `--max-sheets` caps the number of sheets.
- `audit`: path to a finished file or its name in `output_dir`. `--fps` is the frequency of the independent face check, `--conf` the detector confidence threshold, `--start`/`--duration` the range from the start of the finished file. `--audio yt` checks loudness against the normalisation targets, `--audio copy` only measures it for an archive version, `--audio skip` skips the audio check; by default `encoding.audio` from the config is used. If a matching plan exists (`work/plans/<stem>.json` for `<stem>_anonymized.mp4`), it is loaded automatically: detections whose centre lies inside a planned face mask are treated as mask artefacts and do not fail the audit (the detector sometimes fires on the dark capsule and toolbar). Anything outside the planned masks is still a finding. For a render of a sub-range from a larger plan, pass `--plan PATH --plan-offset SEC` (the shift from the start of the finished file to the plan timeline). Exit code 1 if faces outside masks are found or the audit fails.
- `mask-region` and `allow-box`: `--from` and `--to` are **seconds relative to the start of the plan clip**, not the source video; `--to` defaults to the clip duration. `--box x0,y0,x1,y1` are coordinates in source-frame pixels **or** fractions from 0 to 1 of width/height (for example, `0.72,0.12,0.98,0.55`). If a video name is passed instead of a plan path, `--start`/`--duration` help locate the right plan.
- Long commands (full-video analysis/render or `batch`) are convenient to run detached from the terminal: `.venv\Scripts\python.exe scripts\run_detached.py --log work\logs\batch.log -- batch --only interview`. The script immediately prints the PID and the log path, and the process keeps running after the terminal is closed; on Windows it uses `DETACHED_PROCESS`, on POSIX a new session. Watch progress in the log; a plan is ready when `work/plans/<name>.json` appears.
- `batch`: processes all videos in `input_dir` in name order. `--only` is a comma-separated substring filter, `--limit N` takes the first N videos. Existing output files are skipped unless `--force` is given; existing plans are reused and rebuilt with `--force`. `--analyze-only` only analyses. `--face-fps`/`--ocr-fps` override the sampling rate to speed up a batch (for example, `--ocr-fps 0.5`); `--encoder` and `--audio` apply to all files. The final summary is `work/batch_last.json`. `batch` does not run the face audit: after a batch, check the finished files with separate `audit` calls (the loudness of every file is checked inside rendering).

### Review and manual edits

1. Analyse the clip and build previews:

   ```powershell
   .venv\Scripts\python.exe -m video_obfuscator analyze "video.mp4" --start 60 --duration 30
   .venv\Scripts\python.exe -m video_obfuscator preview "work/plans/video__60s_30s.json"
   ```

2. Review `work/reviews/video__60s_30s/sheet_*.jpg`: on each frame the original is on the left and the masked frame on the right. The plan also stores `text_masks` with the recognised name captions and address-bar URL boxes.

3. Add a mask to an area the automation missed (a chat, a panel with personal data, a sensitive code fragment):

   ```powershell
   .venv\Scripts\python.exe -m video_obfuscator mask-region "work/plans/video__60s_30s.json" --from 0 --to 12.5 --box 0.72,0.12,0.98,0.55 --label "chat panel"
   ```

   A manual region is drawn on top of everything, including code, over the interval `[from, to)`.

4. Remove a redundant automatic mask, for example a false-positive name or URL box (mask centre inside the rectangle and intervals overlapping):

   ```powershell
   .venv\Scripts\python.exe -m video_obfuscator allow-box "work/plans/video__60s_30s.json" --from 0 --to 30 --box 0.10,0.20,0.65,0.45
   ```

   `allow-box` only removes `text_masks` and `region_masks`; it does not affect faces or face tracks.

5. Rebuild previews if needed, then run `render` and `audit`. The JSON plan is the source of truth for rendering: plan edits go into the next render without re-analysis.

### Batch processing

```powershell
# Only analyse videos whose names contain "interview" (at most two)
.venv\Scripts\python.exe -m video_obfuscator batch --only "interview" --limit 2 --analyze-only

# Full cycle with previews; existing results are skipped
.venv\Scripts\python.exe -m video_obfuscator batch --only "interview" --limit 2 --preview

# Rebuild everything from scratch
.venv\Scripts\python.exe -m video_obfuscator batch --force
```

### Full cycle with audit

The pipeline has three steps, and the audit is a separate command that must be invoked explicitly:

```powershell
# 1. Analysis: builds the mask plan in work/plans/
.venv\Scripts\python.exe -m video_obfuscator analyze "video.mp4"

# 2. Render: builds output/<name>_anonymized.mp4 and checks loudness itself
.venv\Scripts\python.exe -m video_obfuscator render "work/plans/video.json" --encoder nvenc --audio yt

# 3. Audit: independently looks for remaining faces and checks the audio
.venv\Scripts\python.exe -m video_obfuscator audit "output/video_anonymized.mp4" --fps 1 --plan "work/plans/video.json"
```

On a full video, an audit at 1 fps takes about 10–15 minutes. A long render is convenient to launch detached, with the audit started after the finished file appears:

```powershell
# render in the background; the script prints the PID and log path immediately
.venv\Scripts\python.exe scripts\run_detached.py --log work\logs\render.log -- render "work/plans/video.json"

# after the render finishes, the audit can also be sent to the background
.venv\Scripts\python.exe scripts\run_detached.py --log work\logs\audit.log -- audit "output/video_anonymized.mp4" --fps 1 --plan "work/plans/video.json"
```

`run_detached.py` does not wait for the command to finish, so start the audit only after the render is done and `output/video_anonymized.mp4` exists. The audit picks up the matching plan automatically (for `output/video_anonymized.mp4` — `work/plans/video.json`), so `--plan` can be omitted; when rendering a sub-range from a larger plan, add `--plan-offset SEC`.

### When to do the manual review

The automated `audit` and the manual human review are separate checks done at different stages:

1. **Before rendering (after `analyze` and `preview`).** Review the "original | mask" sheets and the plan (`text_masks`). Fix masks with `mask-region`/`allow-box` and rebuild previews until the plan looks right. This is the cheapest point to fix masks: only the plan changes, not the video.
2. **After rendering (after `audit`).** Run `audit` on the finished file. If it reports findings or `done_with_issues`, inspect the flagged timestamps in the output video, compare them with the source, add manual masks to the plan if needed, then **re-render and run `audit` again**. Do not publish a file with unresolved findings. Also check the audio report in `work/audits/*_audio.json`.
3. **After a clean `audit` (before publishing).** Watch the finished video (or at least sample frames and every section with code, screen sharing, chats, notifications, small previews/thumbnails, and any non-text personal data). `audit` only looks for faces and checks loudness; it does not detect unrecognised text, icons, documents, photos without faces, or background details. The final human review is mandatory before upload.
4. **For batches.** `batch` does not run `audit`; run `audit` for every output file, then do the human review of each finished video before publishing.

### Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Tests use only synthetic data and the project's installed dependencies: they do not access the network, GPU, ffmpeg, or model files, and do not read `config.local.yaml`.

The same test suite runs automatically in GitHub Actions on every push to `master` and every pull request (`.github/workflows/ci.yml`, `ubuntu-latest`, Python 3.12). CI installs only the lightweight test dependencies (`numpy`, `opencv-python-headless`, `pyyaml`, `pytest`) — torch, RapidOCR, ONNX Runtime, and ffmpeg are not needed for the tests.

## Configuration parameters

All parameters live in `config.yaml`; local overrides go into `config.local.yaml` (merged with `config.yaml`). The defaults target YouTube upload. Every parameter is described below.

### `paths`

| Parameter | Default | What it controls |
|---|---|---|
| `input_dir` | `input` | Folder with source videos (read-only). Overridden by `VO_INPUT_DIR`. |
| `output_dir` | `output` | Where finished `*_anonymized.mp4` files are written. Overridden by `VO_OUTPUT_DIR`. |
| `work_dir` | `work` | Plans, previews, audit reports, cache. Overridden by `VO_WORK_DIR`. |
| `models_dir` | `models` | Face model weights. Overridden by `VO_MODELS_DIR`. |

### `models` — face detector

| Parameter | Default | What it controls |
|---|---|---|
| `face` | `yolov8m-face-lindevs.pt` | Weight file name in `models_dir`. |
| `face_img_size` | `960` | YOLO detector input size; larger sees small faces better but is slower. |
| `face_conf` | `0.20` | Confidence threshold for the full-frame pass. |
| `face_iou` | `0.50` | IoU threshold for NMS inside the YOLO prediction. |
| `face_tiled` | `true` | Enables the second 3×3 tiled pass (small/rotated/partially hidden faces). |
| `face_tile_conf` | `0.08` | Low threshold for the tiled pass; edge-touching and oversized false boxes are additionally filtered in code. |

### `sampling` — analysis rate

| Parameter | Default | What it controls |
|---|---|---|
| `face_fps` | `3.0` | How many times per second the face detector runs; intermediate frames are reconstructed by interpolation/smoothing. |
| `ocr_fps` | `1.0` | How many times per second full-frame OCR runs (names, contacts, top-strip URLs). |
| `tiled_every` | `3` | Tiled face pass on every Nth face sample (3 = once per second at `face_fps: 3`). Frames coinciding with OCR always use tiling. |

### `faces` — face masks

| Parameter | Default | What it controls |
|---|---|---|
| `expand_left`, `expand_right` | `0.55` | Face box expansion left/right as a fraction of the box width (hair, ears, head edge). |
| `expand_top` | `0.65` | Expansion upwards as a fraction of the box height. |
| `expand_bottom` | `0.75` | Expansion downwards as a fraction of the height (chin, neck). |
| `min_pad_px` | `6` | Minimum expansion in pixels for very small faces. |
| `hold_sec` | `0.8` | How many seconds to hold the mask before the first and after the last detection of a track. 0.8 s covers a face that appears right after a video-call layout change. |
| `max_gap_sec` | `1.5` | Maximum gap between detections that is bridged by interpolation; longer gaps are not covered. |
| `smooth_sec` | `0.9` | Mask stabilisation window: the centre is averaged over nearby samples within ±`smooth_sec/2`, and the size covers all boxes in the window. `0` disables smoothing. |
| `smooth_pad` | `0.02` | Extra margin (fraction) on the half-width/half-height of the stabilised mask. |
| `smooth_max_samples` | `8` | Maximum number of neighbouring samples on each side included in the smoothing window. |
| `smooth_shrink_rate` | `0.35` | Maximum mask shrink rate (fraction of radius per second). Growth is instant, shrinking is slow — removes "breathing" after head movements. |
| `min_box_px` | `14` | Face detections smaller than this size (px) are dropped as noise. |
| `fill_color_rgb` | `[43, 46, 54]` | Colour of solid live-face capsules (RGB). |
| `mask_style` | `pixelate` | How **all** faces are covered: `pixelate` — a coarse mosaic of the underlying face/portrait inside the capsule or disc; `solid` — a solid fill in `fill_color_rgb`. The legacy name `portrait_mask_style` from early plans is accepted as an alias. |
| `pixelate_block_px` | `32` | Mosaic block size at 1080p (scaled proportionally for other heights). Large blocks are intentional: pixelation is weaker than a solid mask, especially for a repeatedly shown static portrait. |

### `text` — participant name labels

| Parameter | Default | What it controls |
|---|---|---|
| `enabled` | `true` | Enables OCR and masking of name captions, contacts and URL boxes (faces are masked regardless). |
| `min_conf` | `0.45` | Minimum OCR confidence for a caption box to be masked. |
| `pad_frac` | `0.18` | Padding around a text box as a fraction of its height. |
| `min_pad_px`, `max_pad_px` | `3`, `10` | Lower and upper bounds for the padding in pixels. |
| `add_half_window` | `true` | Safety overlap windows: a mask from sample `t` is active on `[t − 1/ocr_fps, t + 1/ocr_fps]`; at any moment the union of neighbouring sample masks is active. |
| `fill_color_rgb` | `[43, 46, 54]` | Colour of rectangular text masks and manual regions. |
| `stopwords` | list of UI words | Captions matching these words (case-insensitive) are not treated as names (for example `Вы`, `Камера`, `Task`). |
| `url_regex` | URL/domain regex | URL/domain-like text in the top 12% of the frame (browser address bar) is masked as `url`; letter+digit path identifiers (room slugs) are also masked anywhere they reappear. |
| `phone_regex` | phone regex | Phone-like text with at least 10 digits and separators is masked as `contact` anywhere in the frame. |
| `email_regex` | e-mail regex | E-mail addresses are masked as `contact` anywhere in the frame. |
| `gap_bridge_sec` | `3.0` | Repeated name/URL/contact masks are extended across short gaps (e.g. while a dialog hides faces and OCR misses a sample). |

### `encoding` — video and audio

| Parameter | Default | What it controls |
|---|---|---|
| `encoder` | `nvenc` | Video encoder: `nvenc` (NVIDIA RTX), `qsv` (Intel Quick Sync), `x264` (CPU fallback). Overridden by `--encoder`. |
| `video_bitrate_ceiling_mbps` | `8` | Bitrate ceiling (`maxrate`, `bufsize` = 2×) for `nvenc` and `qsv`; not applied to `x264`. |
| `audio` | `yt` | Audio mode: `yt` — normalisation and AAC for YouTube, `copy` — original track untouched. Overridden by `--audio`. |
| `audio_normalization.target_lufs` | `-14.0` | Target integrated loudness, LUFS. |
| `audio_normalization.true_peak_db` | `-1.5` | True peak ceiling, dBTP (headroom for YouTube transcoding). |
| `audio_normalization.lra` | `11.0` | Target loudness range (LRA), LU. |
| `audio_normalization.lra_compress_above` | `15.0` | If measured LRA is above this threshold, a gentle speech compressor is enabled before `loudnorm`. |
| `audio_normalization.compressor.threshold_db` | `-18.0` | Compressor threshold, dB. |
| `audio_normalization.compressor.ratio` | `2.0` | Compression ratio (2:1 is gentle). |
| `audio_normalization.compressor.attack_ms` / `release_ms` | `20` / `250` | Compressor attack and release times, ms. |
| `audio_normalization.compressor.makeup_db` | `0.0` | Additional gain after the compressor, dB. |
| `audio_normalization.codec` | `aac` | Audio codec (AAC-LC). |
| `audio_normalization.sample_rate` | `48000` | Finished audio sample rate, Hz. |
| `audio_normalization.channels` | `2` | Channels (stereo). |
| `audio_normalization.bitrate` | `384k` | Target AAC bitrate; on speech the built-in ffmpeg encoder usually actually produces ~225–275 kbit/s. |
| `nvenc.preset` | `p6` | NVENC preset (speed/quality). |
| `nvenc.cq` | `19` | NVENC quality: lower is better and produces a larger file. |
| `nvenc.multipass` | `qres` | Two-pass bit distribution in NVENC. |
| `qsv.preset` | `slow` | QSV preset. |
| `qsv.global_quality` | `17` | QSV quality (ICQ); 17 was chosen by benchmarking on small code. |
| `qsv.look_ahead` | `1` | Enables QSV look-ahead (without it quality drops noticeably). |
| `x264.preset` | `medium` | libx264 preset. |
| `x264.crf` | `17` | libx264 quality: lower is better and produces a larger file. |

## How it works

```mermaid
flowchart LR
    A[Source video] --> B[analyze]
    B --> B1[Frames at face/OCR rate]
    B1 --> B2[YOLO face detection<br/>tracking + stabilisation]
    B1 --> B3[OCR + name/URL filter<br/>labels and address bar]
    B2 --> P[(Plan JSON<br/>work/plans/*.json)]
    B3 --> P
    P --> V[preview / manual edits<br/>mask-region, allow-box]
    V --> P
    P --> R[render]
    R --> R1[Pixelate faces<br/>fill text/region masks]
    R1 --> R2[H.264 encode<br/>+ loudnorm AAC audio]
    R2 --> O[Anonymized MP4]
    O --> U[audit<br/>remaining faces + loudness]
    U --> F[Human review and publish]
```

1. **Sampling.** Analysis reads the frame stream at `max(face_fps, ocr_fps)`: by default 3 fps for faces (`sampling.face_fps: 3.0`) and 1 fps for OCR (`sampling.ocr_fps: 1.0`).
2. **Face detection.** Every face sample runs through the full-frame YOLOv8-face detector; every 3rd face sample (`sampling.tiled_every: 3`) is additionally processed in overlapping 3×3 tiles, and results are merged by NMS. Partial boxes cut by an inner tile border are discarded (the neighbouring overlapping tile sees them), and boxes of very different sizes are not merged — this prevents giant false masks when the layout changes. Frames coinciding with OCR samples always use the tiled pass.
3. **Tracking, geometry, and stabilisation.** Detections are linked into tracks by greedy IoU; between adjacent samples the mask is interpolated if the gap is at most `faces.max_gap_sec` (1.5 s) and held for `faces.hold_sec` (0.8 s) before the first / after the last detection — this covers a face appearing right after a video-call layout change, before the next detection. The box is expanded by `faces.expand_*` and `faces.min_pad_px`. Live faces are stabilised (`faces.smooth_sec: 0.9`): the mask centre is averaged over a centred time window, and the size covers all expanded face boxes in that window; growth is instant, while shrinking is limited by `faces.smooth_shrink_rate` (0.35/s). This removes capsule "breathing" and jitter without exposing the face. A small static track (portrait or profile photo) gets a disc with a radius of at least 15% of the frame height. At render time **all** faces are covered with a pixel mosaic (`faces.mask_style: pixelate`, block `faces.pixelate_block_px`): live faces inside a capsule, static portraits inside a disc; the block grid is anchored to the frame, so the mosaic does not shimmer. `mask_style: solid` restores solid capsules/discs in `fill_color_rgb`. Identical text masks from neighbouring samples are merged into one interval and not redrawn repeatedly.
4. **OCR.** RapidOCR (PP-OCRv5, detector + Cyrillic recognition model) reads the full frame on every OCR sample; when faces are present, 2× zoomed regions around faces are also OCR'd. Full-frame caption boxes above the topmost face are dropped so page headers are not treated as captions. Other text on the frame is not masked.
5. **Name, contact and URL filter.** `TextPolicy` masks signals with confidence at least `text.min_conf`: (a) name/surname captions (short, letter-only, capitalised, not in `text.stopwords`) — initials, prose/task lines and UI captions are skipped; (b) phone/e-mail matches (`phone_regex`/`email_regex`) anywhere as `contact`; (c) `url_regex` matches in the top 12% strip as `url`, plus URL-derived slug tokens (letter+digit path segments) wherever they reappear (e.g. page header); (d) names already remembered from earlier frames, including partial OCR fragments, even if no face is currently detected. Boxes are expanded by `text.pad_frac`/`min_pad_px`/`max_pad_px`.
6. **Safe mask windows and gap bridging.** With `text.add_half_window: true`, a mask found at time `t` is active on `[t − 1/ocr_fps, t + 1/ocr_fps]`, so adjacent windows overlap and the union of neighbouring sample masks is used; the last window is extended to the end of the clip. Repeated name/URL/contact masks are additionally bridged across gaps up to `text.gap_bridge_sec` so a dialog or occlusion that hides faces for several seconds does not reopen a leak.
7. **JSON plan.** The analysis result (`work/plans/*.json`) contains the source and clip parameters, face tracks, text masks with time intervals, regions, statistics, and the `faces`/`text` config. Rendering and previews read only the plan.
8. **Single-pass render.** Source frames are piped into ffmpeg; text/region masks are filled with an opaque rectangle, and all faces (live — capsule, static portraits — disc) are covered with a coarse pixel mosaic; with `faces.mask_style: solid`, with a solid fill. H.264 encoding (`yuv420p`, `+faststart`, no metadata/chapters/subtitles) via `h264_nvenc` (preset `p6`, CQ 19, multipass `qres`), `h264_qsv` (preset `slow`, global_quality 17, look_ahead 1), or `libx264` (preset `medium`, CRF 17); `nvenc`/`qsv` respect the `encoding.video_bitrate_ceiling_mbps` ceiling (8 Mbit/s). According to the in-project benchmark ([docs/encoder-benchmark.md](docs/encoder-benchmark.md)), on small-code fragments NVENC remains the primary encoder (best PSNR/VMAF and OCR readability, 220–300 fps), while QSV with `gq17` and `look_ahead=1` is suitable for parallel rendering; `libx264` is the fallback. The frame count is capped at the clip duration (`round(duration × fps)`): ffmpeg sometimes returns 1–2 extra frames that would fall outside all mask intervals, meaning the last frame would pass without anonymisation. The temporary `<output>.part` file replaces the final file only after the encoder closes successfully.
9. **Audit.** Run as a separate `audit` command after `render`/`run`/`batch` (it is not called automatically by those commands). `audit` independently runs the tiled face detector over the finished file at `--fps` frequency and `--conf` threshold, and measures the loudness of the final track. The report is saved in `work/audits/<stem>.json`; the command exits with code 1 if faces are found or the check fails. The loudness check right after audio assembly is still performed automatically inside `render`: if it is out of tolerance, the audio is rebuilt and a report is written to `work/audits/`.

## Audio

### Chosen parameters for YouTube

For publishing to YouTube, the project sets and uses these defaults:

- **`target_lufs: -14.0`** — integrated loudness −14 LUFS. YouTube targets roughly −14 LUFS (this is measurable player behaviour, not a published standard): louder videos are turned down, quiet ones are not raised. Normalising louder than −14 is therefore counterproductive, while quieter output will sound quieter than neighbouring videos.
- **`true_peak_db: -1.5`** — true peak no higher than −1.5 dBTP: headroom for YouTube's Opus/AAC transcoding to avoid clipping.
- **`lra: 11.0`** — target loudness range 11 LU; with `lra_compress_above: 15.0`, gentle speech compression (2:1, threshold −18 dB) is enabled.
- **`codec: aac`, `sample_rate: 48000`, `channels: 2`, `bitrate: 384k`** — AAC-LC 48 kHz stereo with a 384 kbit/s target bitrate (YouTube's upload recommendation; on speech the built-in ffmpeg AAC encoder usually actually produces ~225–275 kbit/s).
- Post-render tolerance: loudness from `target_lufs − 1.5` to `target_lufs + 1.0` LUFS and true peak no higher than −1.0 dBTP.

All these values are set in `config.yaml` → `encoding.audio_normalization` (see the parameter table above). If you need a different level, for example −16 LUFS, just change `target_lufs` and `true_peak_db`; the normalisation and tolerance logic recalculates from the new values.

- `encoding.audio: yt` (default) — two-pass loudness normalisation for YouTube:
  - the first pass measures `input_i`, `input_tp`, `input_lra`, `input_thresh` via ffmpeg `loudnorm`;
  - if `input_lra` is above `lra_compress_above` (15 LU), a gentle speech compressor (`acompressor`: threshold −18 dB, ratio 2.0, attack 20 ms, release 250 ms) is enabled before `loudnorm`, after which the measurement is repeated;
  - the second pass applies `loudnorm` with the measured values: target −14 LUFS (`target_lufs`), true peak −1.5 dBTP (`true_peak_db`), LRA 11 (`lra`), `linear=true`;
  - encoding: AAC-LC (`aac`), 48 kHz (`sample_rate`), stereo (`channels: 2`), target bitrate `384k` (on speech the built-in ffmpeg AAC encoder usually actually produces ~225–275 kbit/s; this is normal and transparent for interviews).
- After rendering, the final file is measured again. Tolerance: integrated loudness between −15.5 and −13.0 LUFS and true peak no higher than −1.0 dBTP. If the check fails, the audio track is automatically rebuilt without re-encoding the video (with a stricter true peak target), and the file is measured once more. The result (mode, before/after measurements, re-mux flag, `passed`, `issues`) is saved in `work/audits/<finished_file_stem>_audio.json`.
- If the source has no audio or measurement fails, audio is copied as is (if a track is present).
- `--audio copy` (or `encoding.audio: copy`) — the original audio track is copied without transcoding or normalisation. The `--audio` flag is available on `render`, `run`, and `batch`.
- `audit` independently measures the finished file's loudness and adds an `audio` block to the `work/audits/<stem>.json` report.

## Limitations and honest warnings

- **Speech is not anonymised.** Names, voices, and any spoken information in the video remain as they are. In `yt` mode, audio changes only in loudness/encoding.
- **Other screen text is intentionally left alone.** Task statements, code, documents, chat messages, and any text other than participant name captions, phone/e-mail contacts, top-strip URLs and URL-derived identifiers are not masked. If they contain personal data, mask a fragment manually with `mask-region` or edit/remove that part in the source.
- **Background, clothing, hands, and surroundings remain visible.** Faces and text/manual regions are masked, not the person or the background.
- **Pixelation is weaker than a solid mask.** By default all faces are covered with a coarse mosaic; for a repeatedly shown static portrait this is less reliable than a solid disc. If maximum confidence is needed, set `faces.mask_style: solid` (or increase `pixelate_block_px`).
- **Not all participant names are caught.** New names are accepted only while faces are detected (or after they were seen on an earlier face frame), so a call where all cameras are off from the very start is not masked for names automatically; OCR may miss small, blurry, low-contrast, or unusual names; captions above the topmost face (outside face-probe regions) and initials-only labels stay visible by design. Icons, photos without a detected face, graphics, and other non-text carriers of personal data are not covered. Review is required.
- **The face detector can make mistakes.** Extreme angles, heavy occlusion, partially hidden, or very small faces may be missed. The automated `audit` uses the same class of detector and is not proof that no faces remain; auditing and spot-checking manually are mandatory.
- **A human must review the result before publishing.** Neither the program nor the audit provides a legal guarantee of anonymity or complete data concealment.

## Repository hygiene

`.gitignore` excludes from git:

- `.venv/`, `models/` — environment and model weights;
- `input/`, `output/`, `work/` — sources, results, plans, previews, and audits;
- `config.local.yaml` — local paths and settings;
- `__pycache__/`, `*.pyc`, `.pytest_cache/`, `*.log`, `*.part`, `*.audiotmp.mp4`.

Plans (`work/plans/*.json`), review sheets (`work/reviews/`), audit reports, and finished videos contain personal data (recognised text, frames, file names). Never commit them, even if you temporarily moved them to another folder or added exceptions. Do not publish `config.local.yaml`, and do not attach real plans, screenshots, or videos to issues.

Model weights are not distributed with the repository: they are fetched by `scripts/download_models.py`. Check the terms of use of the weights and tools before publishing.

## Third-party components and licenses

The project uses third-party libraries and models; before publishing, the repository owner must choose a license for their own code and verify dependency licenses:

- **Ultralytics YOLO** — **AGPL-3.0** license (and a commercial Ultralytics license). Using and distributing the code under AGPL-3.0 carries corresponding obligations.
- **`lindevs/yolov8-face` weights** (`yolov8m-face-lindevs.pt`, `yolov8s-face-lindevs.pt`) — not included in the repository; see the upstream `lindevs/yolov8-face` repository and the original dataset/weights source for weight usage terms.
- **RapidOCR and PP-OCRv5 models** (detector and Cyrillic recognition model) — check the RapidOCR and PP-OCRv5 model licenses upstream.
- **ONNX Runtime**, **PyTorch**, **torchvision**, **OpenCV**, **NumPy**, **SciPy**, **Pillow**, **PyYAML**, **requests**, **tqdm** — each dependency has its own license.
- **ffmpeg** (including NVENC/QSV and libx264) — a separate project with its own licenses and codec patent considerations; keep this in mind when distributing builds.

No license for the project itself has been chosen in this repository; the author should do so deliberately after checking the conditions above. README material is not legal advice.

## Project structure

```
video-obfuscator/
├─ video_obfuscator/          # package
│  ├─ __init__.py
│  ├─ __main__.py             # entry point: python -m video_obfuscator
│  ├─ cli.py                  # arguments and subcommands
│  ├─ config.py               # defaults, config.yaml, config.local.yaml, env
│  ├─ probe.py                # ffprobe, video list
│  ├─ media.py                # frame reading, ffmpeg encoders, FrameWriter
│  ├─ runtime.py              # CUDA DLL setup for ONNX Runtime
│  ├─ faces.py                # face detector, tracks, mask geometry
│  ├─ ocr.py                  # TextBox and OcrEngine (RapidOCR PP-OCRv5)
│  ├─ textmask.py             # participant name and address-bar URL policy
│  ├─ analyze.py              # video analysis and plan writing
│  ├─ render.py               # plan rendering, audio post-check
│  ├─ audio.py                # loudnorm, audio filters, loudness check
│  ├─ audit.py                # finished-file audit
│  ├─ review.py               # "original | mask" review sheets
│  └─ mask_utils.py           # rectangle and capsule fills
├─ scripts/
│  ├─ download_models.py      # face weight download and RapidOCR warm-up
│  └─ run_detached.py         # run a long command in the background with log and PID
├─ tests/
│  ├─ test_audio.py
│  ├─ test_textmask.py
│  ├─ test_config.py
│  ├─ test_faces_geometry.py
│  └─ test_mask_utils.py
├─ docs/
│  ├─ example.png              # synthetic before/after example image
│  └─ encoder-benchmark.md     # NVENC / QSV / x264 comparison on small code
├─ config.yaml                # tracked default settings
├─ requirements.txt
├─ .github/
│  └─ workflows/
│     └─ ci.yml                # GitHub Actions: pytest on push/PR
├─ .gitignore
├─ README.md
└─ README.ru.md
```

Directories and files created at runtime and not tracked by git: `.venv/`, `models/`, `input/`, `output/`, `work/` (`work/plans/`, `work/reviews/`, `work/audits/`, `work/inventory.json`, `work/batch_last.json`), `config.local.yaml`.
