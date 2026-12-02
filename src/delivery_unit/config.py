"""Project paths shared by the pipeline and the app.

Paths default to the repository layout. ``DELIVERY_UNIT_DATA_DIR`` overrides the data folder,
which tests use to write into a temporary directory.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
TARGETS_FILE = CONFIG_DIR / "targets.yaml"


def data_dir() -> Path:
    """Return the root data folder (``data/`` unless overridden by the environment)."""
    override = os.environ.get("DELIVERY_UNIT_DATA_DIR")
    return Path(override) if override else PROJECT_ROOT / "data"


def raw_dir() -> Path:
    """Return the folder that holds downloaded source files."""
    return data_dir() / "raw"


def processed_dir() -> Path:
    """Return the folder that holds validated parquet outputs read by the app."""
    return data_dir() / "processed"
