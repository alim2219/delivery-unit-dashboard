"""The app must only read processed data: it may not import pipeline code."""

from __future__ import annotations

import re
from pathlib import Path

APP = Path(__file__).parents[1] / "src" / "delivery_unit" / "app"


def test_app_does_not_import_the_pipeline():
    offenders = [
        str(path.relative_to(APP))
        for path in APP.rglob("*.py")
        if re.search(r"delivery_unit\.pipeline|from \.\.pipeline", path.read_text(encoding="utf-8"))
    ]
    assert offenders == []
