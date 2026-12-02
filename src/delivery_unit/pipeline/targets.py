"""Load and validate ``config/targets.yaml``."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from delivery_unit.config import TARGETS_FILE
from delivery_unit.pipeline.schemas import TARGETS_SCHEMA

TARGET_COLUMNS = list(TARGETS_SCHEMA.columns)


def load_targets(path: Path = TARGETS_FILE) -> pd.DataFrame:
    """Read the targets file into a validated data frame.

    Raises:
        pandera.errors.SchemaErrors: If any target is malformed.
    """
    entries = yaml.safe_load(path.read_text(encoding="utf-8"))["targets"]
    frame = pd.DataFrame(entries)
    for column in TARGET_COLUMNS:
        if column not in frame:
            frame[column] = None
    frame = frame[TARGET_COLUMNS]
    for column in ("value", "baseline_value"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    for column in ("deadline", "baseline_date"):
        frame[column] = pd.to_datetime(frame[column], errors="coerce").astype("datetime64[ns]")
    frame["rated"] = frame["rated"].astype(bool)
    return TARGETS_SCHEMA.validate(frame, lazy=True)
