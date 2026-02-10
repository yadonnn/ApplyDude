"""
config_loader.py — config.yaml 로드 및 기본값 병합 유틸리티
"""

import pathlib
from typing import Any

import yaml

# 프로젝트 루트 (config.yaml 이 위치한 디렉터리)
PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent

_DEFAULTS: dict[str, Any] = {
    "browser": {
        "target_url": "https://example.com",
        "headless": False,
        "viewport": {"width": 1280, "height": 960},
        "user_data_dir": "user_data_dir",
        "args": [],
        "ignore_default_args": [],
    },
    "scraper": {
        "scroll_overlap_px": 200,
        "max_screenshots": 10,
        "output_dir": "output",
        "js_files": {
            "dom_utils": "domUtils.js",
            "bounding_box": "boundingBox.js",
        },
    },
    "debug": False,
}


def _deep_merge(base: dict, override: dict) -> dict:
    """base 딕셔너리에 override 값을 재귀적으로 병합."""
    merged = base.copy()
    for key, val in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(val, dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


def load_config(config_path: str | pathlib.Path | None = None) -> dict[str, Any]:
    """config.yaml 을 로드하고 기본값과 병합하여 반환.

    Args:
        config_path: YAML 파일 경로. None 이면 프로젝트 루트의 config.yaml 사용.

    Returns:
        병합된 설정 딕셔너리.
    """
    if config_path is None:
        config_path = PROJECT_ROOT / "config.yaml"
    else:
        config_path = pathlib.Path(config_path)

    if not config_path.exists():
        print(f"⚠ Config not found at {config_path}, using defaults.")
        return _DEFAULTS.copy()

    with open(config_path, "r", encoding="utf-8") as f:
        user_config = yaml.safe_load(f) or {}

    return _deep_merge(_DEFAULTS, user_config)


def resolve_path(cfg: dict[str, Any], key_path: str) -> pathlib.Path:
    """설정에서 상대 경로를 프로젝트 루트 기준 절대 경로로 변환.

    Args:
        cfg: load_config() 로 로드한 설정 딕셔너리.
        key_path: 점(.) 구분 키 경로 (예: 'scraper.output_dir').

    Returns:
        프로젝트 루트 기준 절대 Path 객체.
    """
    keys = key_path.split(".")
    val = cfg
    for k in keys:
        val = val[k]
    p = pathlib.Path(val)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return p
