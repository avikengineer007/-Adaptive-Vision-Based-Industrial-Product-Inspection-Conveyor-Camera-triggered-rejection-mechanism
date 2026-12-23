"""Configuration loader for the Adaptive Vision-Based Industrial Inspection Conveyor."""

from pathlib import Path
from typing import Any
import yaml


def load_config(path: str | Path = "config/default.yaml") -> dict[str, Any]:
    """Load YAML configuration from disk."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {cfg_path}")
    with cfg_path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid configuration format in {cfg_path}")
    return data
