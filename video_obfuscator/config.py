from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent


DEFAULTS: dict[str, Any] = {
    "paths": {
        "input_dir": "input",
        "output_dir": "output",
        "work_dir": "work",
        "models_dir": "models",
    },
    "models": {
        "face": "yolov8m-face-lindevs.pt",
        "face_img_size": 960,
        "face_conf": 0.20,
        "face_iou": 0.50,
    },
    "sampling": {"face_fps": 3.0, "ocr_fps": 1.0, "tiled_every": 3},
    "faces": {
        "expand_left": 0.55,
        "expand_right": 0.55,
        "expand_top": 0.65,
        "expand_bottom": 0.75,
        "min_pad_px": 8,
        "hold_sec": 0.8,
        "max_gap_sec": 1.5,
        "smooth_sec": 0.9,
        "smooth_pad": 0.02,
        "smooth_max_samples": 8,
        "smooth_shrink_rate": 0.35,
        "min_box_px": 14,
        "fill_color_rgb": [43, 46, 54],
        "mask_style": "pixelate",
        "pixelate_block_px": 32,
    },
    "text": {
        "enabled": True,
        "min_conf": 0.45,
        "pad_frac": 0.18,
        "min_pad_px": 3,
        "max_pad_px": 10,
        "add_half_window": True,
        "fill_color_rgb": [43, 46, 54],
        "stopwords": [
            "вы", "ты", "я", "мы", "он", "она", "они", "это",
            "камера", "микрофон", "говорит", "говорящий", "экран", "чат",
            "участники", "участник", "выйти", "реакции", "запись", "ещё", "еще",
            "вкл", "выкл", "задача", "условие", "пример", "решение", "ответ",
            "вход", "выход", "примечание", "описание", "настройки", "свернуть",
            "развернуть", "закрыть", "поиск", "интервью", "вопрос", "ответы",
            "профиль", "аудио", "видео", "поддержка", "комната", "комнате",
            "персональные", "звонок", "отображение", "вид", "сообщение",
            "сообщения", "навигация", "микрофон", "наушники", "громкость",
            "you", "camera", "microphone", "mic", "speaking", "screen", "chat",
            "participants", "participant", "leave", "reactions", "record",
            "mute", "unmute", "video", "search", "settings", "more", "stop",
            "start", "share", "task", "problem", "example", "solution", "answer",
            "input", "output", "note", "description", "meeting", "everyone",
            "audio", "profile", "support", "room", "personal", "display", "view",
            "message", "messages", "phone", "call",
        ],
        "url_regex": r"(?:https?://|www\.|[\w.-]+\.(?:ru|com|org|net|io|team|dev|me|by|kz|ua|su|info|app|ai|co)(?:/|\b)|[\w.-]+\.[A-Za-z]{2,}/)\S*",
        "phone_regex": r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)",
        "email_regex": r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b",
        "gap_bridge_sec": 3.0,
    },
    "encoding": {
        "encoder": "nvenc",
        "video_bitrate_ceiling_mbps": 8,
        "audio": "yt",
        "audio_normalization": {
            "target_lufs": -14.0,
            "true_peak_db": -1.5,
            "lra": 11.0,
            "lra_compress_above": 15.0,
            "compressor": {
                "threshold_db": -18.0, "ratio": 2.0, "attack_ms": 20.0,
                "release_ms": 250.0, "makeup_db": 0.0,
            },
            "codec": "aac", "sample_rate": 48000, "channels": 2, "bitrate": "384k",
        },
        "nvenc": {"preset": "p6", "cq": 19, "multipass": "qres"},
        "qsv": {"preset": "slow", "global_quality": 17, "look_ahead": 1},
        "x264": {"preset": "medium", "crf": 17},
    },
}


def deep_merge(base: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_config(path: str | Path | None = None, *, use_local: bool = True) -> dict[str, Any]:
    """Load defaults + config.yaml (+ gitignored config.local.yaml) + env overrides."""
    import os

    if path:
        data = _read_yaml(Path(path))
    else:
        data = _read_yaml(PROJECT_ROOT / "config.yaml")
        if use_local:
            data = deep_merge(data, _read_yaml(PROJECT_ROOT / "config.local.yaml"))
    cfg = deep_merge(DEFAULTS, data)
    # Environment overrides are convenient for batch runs on another machine.
    for env_key, path_key in (
        ("VO_INPUT_DIR", "input_dir"),
        ("VO_OUTPUT_DIR", "output_dir"),
        ("VO_WORK_DIR", "work_dir"),
        ("VO_MODELS_DIR", "models_dir"),
    ):
        val = os.environ.get(env_key)
        if val:
            cfg["paths"][path_key] = val
    cfg["_project_root"] = str(PROJECT_ROOT)
    return cfg


def resolve_path(cfg: dict[str, Any], value: str | Path) -> Path:
    p = Path(value)
    if p.is_absolute():
        return p
    return (Path(cfg["_project_root"]) / p).resolve()


def input_dir(cfg: dict[str, Any]) -> Path:
    return resolve_path(cfg, cfg["paths"]["input_dir"])


def output_dir(cfg: dict[str, Any]) -> Path:
    return resolve_path(cfg, cfg["paths"]["output_dir"])


def work_dir(cfg: dict[str, Any]) -> Path:
    return resolve_path(cfg, cfg["paths"]["work_dir"])


def models_dir(cfg: dict[str, Any]) -> Path:
    return resolve_path(cfg, cfg["paths"]["models_dir"])
