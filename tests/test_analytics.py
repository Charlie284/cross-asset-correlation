from io import StringIO

import numpy as np
import pandas as pd
import pytest

from crossasset.analytics import build_price_panel, compute_return_panel, pairwise_correlations, rolling_correlations
from crossasset.config import REGISTRY
from crossasset.data import validate_user_csv


def frame_from_series(series, start="2024-01-01"):
    dates = pd.bdate_range(start, periods=len(series))
    return pd.DataFrame({"date": dates, "value": series})


def test_known_positive_and_negative_pairs():
    rng = np.random.default_rng(3)
    r = rng.normal(0.001, 0.005, 80)
    x = 100 * np.cumprod(1 + r)
    frames = {"a": frame_from_series(x), "b": frame_from_series(100 * np.cumprod(1 + r)), "c": frame_from_series(100 * np.cumprod(1 - r))}
    prices = build_price_panel(frames)
    registry = {k: type("Spec", (), {"kind": "price", "label": k, "group": "test"})() for k in frames}
    returns = compute_return_panel(prices, registry)
    corr, counts = pairwise_correlations(returns, min_periods=20)
    assert corr.loc["a", "b"] > 0.999
    assert corr.loc["a", "c"] < -0.999
    assert counts.loc["a", "b"] == 79


def test_pairwise_nans_are_not_forward_filled():
    dates = pd.bdate_range("2024-01-01", periods=40)
    a = pd.DataFrame({"date": dates, "value": np.linspace(10, 20, 40)})
    b_dates = dates.delete([5, 6, 7])
    b = pd.DataFrame({"date": b_dates, "value": np.linspace(30, 35, len(b_dates))})
    prices = build_price_panel({"a": a, "b": b})
    registry = {k: type("Spec", (), {"kind": "price", "label": k, "group": "test"})() for k in ["a", "b"]}
    returns = compute_return_panel(prices, registry)
    assert returns.loc[dates[5], "b"] != returns.loc[dates[5], "b"]  # NaN, not filled
    _, counts = pairwise_correlations(returns, min_periods=3)
    assert counts.loc["a", "b"] < 39


def test_rolling_correlation_uses_no_future_data():
    rng = np.random.default_rng(7)
    dates = pd.bdate_range("2024-01-01", periods=90)
    base = pd.DataFrame({"a": rng.normal(size=90), "b": rng.normal(size=90)}, index=dates)
    changed_future = base.copy()
    changed_future.loc[dates[-5:], "b"] = 1000.0
    kwargs = {"window": 20, "min_periods": 10, "method": "pearson"}
    first = rolling_correlations(base, **kwargs)["a / b"]
    second = rolling_correlations(changed_future, **kwargs)["a / b"]
    cutoff = dates[-6]
    pd.testing.assert_series_equal(first.loc[:cutoff], second.loc[:cutoff], check_names=False)


def test_zero_variance_returns_nan():
    dates = pd.bdate_range("2024-01-01", periods=50)
    returns = pd.DataFrame({"a": np.zeros(50), "b": np.sin(np.arange(50))}, index=dates)
    corr, counts = pairwise_correlations(returns, min_periods=10)
    assert counts.loc["a", "b"] == 50
    assert np.isnan(corr.loc["a", "b"])


def test_sample_minimum_enforced():
    dates = pd.bdate_range("2024-01-01", periods=5)
    returns = pd.DataFrame({"a": [0.1, 0.2, 0.1, 0.0, -0.1], "b": [0.2, 0.1, 0.0, 0.1, -0.2]}, index=dates)
    corr, counts = pairwise_correlations(returns, min_periods=6)
    assert counts.loc["a", "b"] == 5
    assert np.isnan(corr.loc["a", "b"])


def test_yield_changes_are_basis_points():
    prices = pd.DataFrame({"us10y": [4.00, 4.03, 4.01], "x": [1.0, 1.1, 1.2]}, index=pd.bdate_range("2024-01-01", periods=3))
    registry = {
        "us10y": type("Spec", (), {"kind": "yield", "label": "yield", "group": "rates"})(),
        "x": type("Spec", (), {"kind": "price", "label": "x", "group": "test"})(),
    }
    returns = compute_return_panel(prices, registry)
    assert returns["us10y"].iloc[1] == pytest.approx(3.0)
    assert returns["us10y"].iloc[2] == pytest.approx(-2.0)
    assert returns["x"].iloc[1] == pytest.approx(0.1)


def test_user_csv_schema_validation():
    csv = "date,value,extra\n" + "\n".join(f"2024-01-{day:02d},{day},x" for day in range(1, 29)) + "\n2024-02-01,30,x\n2024-02-02,31,x\n"
    out = validate_user_csv(StringIO(csv))
    assert len(out) == 30
    with pytest.raises(ValueError, match="missing"):
        validate_user_csv(StringIO("date,price\n2024-01-01,1\n"))
    with pytest.raises(ValueError, match="duplicate"):
        validate_user_csv(StringIO("date,value\n" + "\n".join("2024-01-01,1" for _ in range(30)) + "\n"))


def test_registry_covers_four_groups_and_orientations():
    groups = {spec.group for spec in REGISTRY.values()}
    assert {"equities", "fx", "rates", "commodities"}.issubset(groups)
    assert REGISTRY["eurusd"].fx_orientation == "usd_per_foreign"
    assert REGISTRY["jpyusd"].fx_orientation == "derived_usd_per_foreign"
    assert REGISTRY["us10y"].unit == "basis-point change"


def test_spearman_available_without_scipy():
    dates = pd.bdate_range("2024-01-01", periods=30)
    returns = pd.DataFrame({"a": np.arange(30, dtype=float), "b": np.arange(30, dtype=float) ** 2}, index=dates)
    corr, _ = pairwise_correlations(returns, method="spearman", min_periods=10)
    assert corr.loc["a", "b"] == pytest.approx(1.0)
