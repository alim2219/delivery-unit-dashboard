"""One module per metric. Each module exposes a ``METRIC`` :class:`MetricSpec`.

Adding a metric means adding a module here (and its targets in ``config/targets.yaml``);
it is picked up automatically.
"""

from __future__ import annotations

import importlib
import pkgutil

from delivery_unit.pipeline.metrics.base import MetricSpec


def registry() -> dict[str, MetricSpec]:
    """Return every metric defined in this package, keyed by id, in overview order."""
    specs: list[MetricSpec] = []
    for module_info in pkgutil.iter_modules(__path__):
        if module_info.name == "base":
            continue
        module = importlib.import_module(f"{__name__}.{module_info.name}")
        spec = getattr(module, "METRIC", None)
        if isinstance(spec, MetricSpec):
            specs.append(spec)
    return {spec.id: spec for spec in sorted(specs, key=lambda s: s.order)}
