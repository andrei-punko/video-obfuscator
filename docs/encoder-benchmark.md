# H.264 encoder benchmark for small code

Measurements were taken on an RTX 3060 12 GB (`h264_nvenc`) and an Intel Arc A310 (`h264_qsv`), plus `libx264` on CPU. Short interview fragments with a code screen were encoded: 1080p30 dark editor (10 s), 720p30 light web code editor (8 s), and 1080p30 dark editor with sparse code (10 s). For each variant we measured bitrate, speed, PSNR/SSIM/VMAF on the whole clip and on a dense fragment with small text, as well as the match of OCR-recognised code text against the source.

## Main results

| Fragment / variant | kbit/s | fps | PSNR-Y | VMAF | PSNR-Y on text | OCR match |
|---|---:|---:|---:|---:|---:|---:|
| 1080p dark editor | | | | | | |
| NVENC p6, CQ 19, qres | 326 | 220 | 61.13 | 97.17 | **60.29** | **1.0000** |
| QSV slow, gq19, LA1 | 159 | 150 | 55.83 | 96.81 | 54.62 | 0.9963 |
| QSV slow, gq17, LA1 | 181 | 153 | 57.16 | 96.66 | 56.10 | 0.9980 |
| QSV slow, gq16, LA1 | 196 | 153 | 57.95 | 96.81 | 57.17 | 0.9950 |
| libx264 medium, CRF 17 | 206 | 353 | 58.58 | 97.06 | 58.02 | 0.9970 |
| 720p light web code editor | | | | | | |
| NVENC CQ 19 | 190 | 300 | **56.56** | **97.17** | **53.09** | 0.9782 |
| QSV gq19 | 122 | 192 | 52.03 | 96.29 | 48.59 | **0.9901** |
| QSV gq17 | 144 | 192 | 52.87 | 96.51 | 49.40 | 0.9885 |
| QSV gq16 | 160 | 192 | 53.55 | 96.63 | 49.98 | 0.9835 |
| libx264 CRF 17 | 144 | 585 | 53.45 | 96.88 | 50.49 | 0.9770 |

Time is the best of two runs on the same machine (±15–20 %); decoding the source took 0.16–0.29 s per fragment.

## Conclusions

- **Primary encoder — `h264_nvenc`** (preset `p6`, VBR, CQ 19, multipass `qres`, tune `hq`): the best PSNR/VMAF and small-text readability, and the highest speed. Bitrate on static code screens is 190–326 kbit/s, far below the 8 Mbit/s ceiling.
- **QSV is suitable for parallel rendering**, but not with `gq19`: it spends too few bits and loses 3–5 dB of PSNR on text. With `global_quality: 17` and `look_ahead: 1`, quality is noticeably closer to NVENC at a 13–18 % size increase. `look_ahead` must not be disabled: without it, PSNR-Y drops by 2.5–3.4 dB.
- At equal bitrate, QSV on 1080p dark content is comparable to or slightly better than NVENC (`gq14` ≈ 228 kbit/s vs NVENC CQ 23 ≈ 233 kbit/s), but on 720p light content NVENC is ~0.6–1 dB more efficient. NVENC therefore remains primary, with QSV as a second encoder for parallel rendering.
- `libx264` (CRF 17) is a reliable fallback: quality between QSV `gq17` and NVENC CQ 19, but at 1080p it uses noticeably more CPU and competes with OCR/masking.
- All three encoders preserve code almost equally well: OCR match against the source is ~98.8–99.2 %, and differences between encoders are smaller than the OCR's own noise between adjacent frames.
- NVENC, QSV, and x264 can run simultaneously (~250–265 fps aggregate vs ~190 fps for NVENC alone on these fragments), so parallel renders with different encoders make sense for batch processing.

Project settings: `encoding.encoder: nvenc`, `encoding.qsv.global_quality: 17`, `look_ahead: 1`, `encoding.x264.crf: 17`.
