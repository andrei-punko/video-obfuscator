"""Tests for configuration merging, explicit files and env overrides."""
from __future__ import annotations

import copy
from pathlib import Path

from video_obfuscator.config import (
    DEFAULTS,
    PROJECT_ROOT,
    deep_merge,
    input_dir,
    load_config,
    models_dir,
    output_dir,
    resolve_path,
    work_dir,
)


def test_deep_merge_nested_override_does_not_mutate_inputs() -> None:
    base = {"paths": {"input_dir": "input", "work_dir": "work"}, "encoding": {"audio": "yt", "encoder": "nvenc"}}
    override = {"paths": {"input_dir": "videos"}, "encoding": {"encoder": "x264"}, "extra": [1, 2]}
    base_snapshot = copy.deepcopy(base)
    override_snapshot = copy.deepcopy(override)

    merged = deep_merge(base, override)

    assert merged == {
        "paths": {"input_dir": "videos", "work_dir": "work"},
        "encoding": {"audio": "yt", "encoder": "x264"},
        "extra": [1, 2],
    }
    assert base == base_snapshot
    assert override == override_snapshot
    # Result must not alias nested containers from the inputs.
    merged["paths"]["work_dir"] = "changed"
    merged["extra"].append(3)
    assert base["paths"]["work_dir"] == "work"
    assert override["extra"] == [1, 2]


def test_deep_merge_none_or_empty_override_returns_deep_copy() -> None:
    base = {"a": {"b": 1}}
    for override in (None, {}):
        merged = deep_merge(base, override)
        assert merged == base
        merged["a"]["b"] = 99
        assert base["a"]["b"] == 1


def test_load_config_explicit_path_merges_defaults(tmp_path: Path) -> None:
    cfg_file = tmp_path / "custom.yaml"
    cfg_file.write_text(
        "\n".join(
            [
                "paths:",
                "  input_dir: input",
                "faces:",
                "  expand_left: 0.40",
                "encoding:",
                "  encoder: x264",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    cfg = load_config(cfg_file, use_local=False)

    assert cfg["paths"]["input_dir"] == "input"
    assert cfg["faces"]["expand_left"] == 0.40
    # Unspecified sibling keys fall back to DEFAULTS.
    assert cfg["faces"]["expand_right"] == DEFAULTS["faces"]["expand_right"]
    assert cfg["faces"]["hold_sec"] == DEFAULTS["faces"]["hold_sec"]
    assert cfg["encoding"]["encoder"] == "x264"
    assert cfg["encoding"]["audio"] == "yt"
    assert cfg["encoding"]["audio_normalization"]["target_lufs"] == -14.0
    assert cfg["_project_root"] == str(PROJECT_ROOT)


def test_load_config_explicit_path_ignores_project_local_config(tmp_path: Path) -> None:
    cfg_file = tmp_path / "custom.yaml"
    cfg_file.write_text("paths:\n  input_dir: input\n", encoding="utf-8")

    cfg = load_config(cfg_file, use_local=True)

    # Local overrides only apply when no explicit config path is given.
    assert cfg["paths"]["input_dir"] == "input"


def test_load_config_missing_explicit_path_falls_back_to_defaults(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "does_not_exist.yaml", use_local=False)
    assert cfg["paths"] == DEFAULTS["paths"]
    assert cfg["encoding"]["encoder"] == DEFAULTS["encoding"]["encoder"]


def test_env_overrides_paths(tmp_path: Path, monkeypatch) -> None:
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    work = tmp_path / "work"
    models = tmp_path / "models"
    monkeypatch.setenv("VO_INPUT_DIR", str(in_dir))
    monkeypatch.setenv("VO_OUTPUT_DIR", str(out_dir))
    monkeypatch.setenv("VO_WORK_DIR", str(work))
    monkeypatch.setenv("VO_MODELS_DIR", str(models))

    cfg = load_config(use_local=False)

    assert input_dir(cfg) == in_dir.resolve()
    assert output_dir(cfg) == out_dir.resolve()
    assert work_dir(cfg) == work.resolve()
    assert models_dir(cfg) == models.resolve()


def test_path_resolution_relative_and_absolute(tmp_path: Path) -> None:
    cfg = load_config(use_local=False)

    assert resolve_path(cfg, "relative/dir") == (PROJECT_ROOT / "relative/dir").resolve()
    assert resolve_path(cfg, tmp_path) == tmp_path


def test_shipped_config_has_generic_default_paths() -> None:
    # Reads the checked-in config.yaml only (never config.local.yaml).
    cfg = load_config(use_local=False)
    assert cfg["paths"]["input_dir"] == "input"
    assert cfg["paths"]["output_dir"] == "output"
    assert cfg["paths"]["work_dir"] == "work"
    assert cfg["paths"]["models_dir"] == "models"
    assert cfg["models"]["face"] == "yolov8m-face-lindevs.pt"
    assert cfg["encoding"]["audio"] == "yt"
