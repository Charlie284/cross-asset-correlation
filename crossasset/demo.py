"""Offline synthetic input. Dates are scenario labels, not market observations."""

import numpy as np
import pandas as pd

from .config import SeriesSpec


def _spec(key, label, group, kind="price"):
    return SeriesSpec(
        key=key, label=label, group=group, source="Synthetic demo generator",
        source_series=key, url="", kind=kind,
        unit="yield (%)" if kind == "yield" else "arbitrary price units",
        handler="synthetic", terms_url="",
    )


DEMO_REGISTRY = {
    key: _spec(key, label, group, kind)
    for key, label, group, kind in (
        ("demo_equity", "Synthetic equity index", "equities", "price"),
        ("demo_fx", "Synthetic FX rate", "fx", "price"),
        ("demo_yield", "Synthetic interest-rate yield", "rates", "yield"),
        ("demo_commodity", "Synthetic commodity price", "commodities", "price"),
    )
}


def demo_series():
    dates = pd.bdate_range("2017-01-02", "2020-06-30")
    rng = np.random.default_rng(512)
    stress = (dates >= "2020-02-19") & (dates <= "2020-04-30")
    factor = rng.normal(0, np.where(stress, 0.023, 0.007))
    moves = rng.normal(0, 0.004, (4, len(dates)))
    levels = (
        100 * np.exp(np.cumsum(factor + moves[0])),
        1.2 * np.exp(np.cumsum(0.3 * factor + moves[1])),
        3.0 + np.cumsum(-0.65 * factor + moves[2]),
        60 * np.exp(np.cumsum(np.where(stress, 0.85, -0.2) * factor + moves[3])),
    )
    frames = {
        key: pd.DataFrame({"date": dates, "value": values})
        for key, values in zip(DEMO_REGISTRY, levels)
    }
    metadata = {
        key: {"source": spec.source, "synthetic": True, "group": spec.group}
        for key, spec in DEMO_REGISTRY.items()
    }
    return frames, metadata
