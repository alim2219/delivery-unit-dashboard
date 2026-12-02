"""Run the app locally: ``uv run python -m delivery_unit.app``."""

from __future__ import annotations

import os

from delivery_unit.app.main import app

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8050")), debug=False)
