from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .config import REGIME_WINDOWS, SeriesSpec


def build_price_panel(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    panel = None
    for key, frame in frames.items():
        s = frame.set_index("date")["value"].rename(key)
        panel = s.to_frame() if panel is None else panel.join(s, how="outer")
    if panel is None or panel.empty:
        raise ValueError("no input series")
    return panel.sort_index()


def compute_return_panel(price_panel: pd.DataFrame, registry: dict[str, SeriesSpec] | dict) -> pd.DataFrame:
    """Compute simple price returns or yield changes in basis points.

    Returns/changes are calculated only from consecutive observations within each series.
    No series is reindexed or forward-filled before this calculation.
    """
    out = pd.DataFrame(index=price_panel.index)
    for key in price_panel.columns:
        spec = registry[key]
        values = price_panel[key]
        if spec.kind == "yield":
            out[key] = values.diff() * 100.0
        elif spec.kind == "price":
            out[key] = values.pct_change(fill_method=None)
        else:
            raise ValueError(f"{key}: unsupported kind {spec.kind!r}")
    return out


def correlation_value(x: pd.Series, y: pd.Series, method: str) -> float:
    if method == "spearman":
        # Spearman is Pearson correlation of within-sample average ranks; implementing
        # the ranks directly avoids an optional SciPy dependency.
        return float(x.rank(method="average").corr(y.rank(method="average"), method="pearson"))
    if method == "pearson":
        return float(x.corr(y, method="pearson"))
    raise ValueError("method must be pearson or spearman")


def pairwise_correlations(returns: pd.DataFrame, method: str = "pearson", min_periods: int = 30) -> tuple[pd.DataFrame, pd.DataFrame]:
    if min_periods < 2:
        raise ValueError("min_periods must be at least 2")
    cols = list(returns.columns)
    corr = pd.DataFrame(np.nan, index=cols, columns=cols, dtype=float)
    counts = pd.DataFrame(0, index=cols, columns=cols, dtype=int)
    for a in cols:
        for b in cols:
            if a == b:
                n = int(returns[a].notna().sum())
                counts.loc[a, b] = n
                corr.loc[a, b] = 1.0 if n >= min_periods else np.nan
                continue
            pair = returns[[a, b]].dropna()
            n = len(pair)
            counts.loc[a, b] = n
            if n >= min_periods and pair[a].nunique() > 1 and pair[b].nunique() > 1:
                corr.loc[a, b] = correlation_value(pair[a], pair[b], method)
    return corr, counts


def _window_corr(sample: pd.DataFrame, a: str, b: str, method: str, min_periods: int) -> float:
    pair = sample[[a, b]].dropna()
    if len(pair) < min_periods or pair[a].nunique() <= 1 or pair[b].nunique() <= 1:
        return np.nan
    return float(correlation_value(pair[a], pair[b], method))


def rolling_correlations(returns: pd.DataFrame, window: int = 63, min_periods: int = 30, method: str = "pearson") -> pd.DataFrame:
    if window < min_periods:
        raise ValueError("window must be >= min_periods")
    result = pd.DataFrame(index=returns.index)
    cols = list(returns.columns)
    values = returns[cols]
    for i, a in enumerate(cols):
        for b in cols[i + 1 :]:
            name = f"{a} / {b}"
            if method == "pearson":
                # pandas rolling corr is trailing-only and pairwise-complete within each window.
                result[name] = values[a].rolling(window=window, min_periods=min_periods).corr(values[b])
            else:
                series = []
                for end in range(len(values)):
                    start = max(0, end - window + 1)
                    sample = values.iloc[start : end + 1]
                    series.append(_window_corr(sample, a, b, method, min_periods))
                result[name] = series
    return result


def asof_correlation(returns: pd.DataFrame, asof: str | pd.Timestamp | None = None, window: int = 63, min_periods: int = 30, method: str = "pearson") -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp | None]:
    eligible = returns.dropna(how="all")
    if eligible.empty:
        return pd.DataFrame(), pd.DataFrame(), None
    if asof is None:
        date = eligible.index.max()
    else:
        requested = pd.Timestamp(asof)
        dates = eligible.index[eligible.index <= requested]
        if len(dates) == 0:
            return pd.DataFrame(), pd.DataFrame(), None
        date = dates.max()
    endpos = eligible.index.get_loc(date)
    startpos = max(0, endpos - window + 1)
    sample = eligible.iloc[startpos : endpos + 1]
    corr, counts = pairwise_correlations(sample, method=method, min_periods=min_periods)
    return corr, counts, date


def missingness_report(prices: pd.DataFrame, registry: dict[str, SeriesSpec] | dict) -> pd.DataFrame:
    rows = []
    for key in prices.columns:
        s = prices[key]
        observed = s.dropna()
        rows.append(
            {
                "series": key,
                "label": registry[key].label,
                "group": registry[key].group,
                "calendar_rows": int(len(s)),
                "observed_rows": int(len(observed)),
                "missing_rows": int(s.isna().sum()),
                "missing_pct": float(s.isna().mean() * 100.0),
                "first_observation": observed.index.min().date().isoformat() if len(observed) else None,
                "last_observation": observed.index.max().date().isoformat() if len(observed) else None,
            }
        )
    return pd.DataFrame(rows)


def regime_comparison(returns: pd.DataFrame, method: str = "pearson", min_periods: int = 10) -> pd.DataFrame:
    rows = []
    cols = list(returns.columns)
    for i, a in enumerate(cols):
        for b in cols[i + 1 :]:
            row = {"pair": f"{a} / {b}"}
            for regime, (start, end) in REGIME_WINDOWS.items():
                sample = returns.loc[pd.Timestamp(start) : pd.Timestamp(end), [a, b]].dropna()
                row[f"{regime}_observations"] = len(sample)
                row[f"{regime}_correlation"] = (
                    correlation_value(sample[a], sample[b], method)
                    if len(sample) >= min_periods and sample[a].nunique() > 1 and sample[b].nunique() > 1
                    else np.nan
                )
            row["stress_minus_calm"] = row.get("stress_covid_2020_correlation", np.nan) - row.get("calm_2017_correlation", np.nan)
            rows.append(row)
    return pd.DataFrame(rows)


def heatmap_figure(corr: pd.DataFrame, labels: dict[str, str], title: str) -> go.Figure:
    names = [labels.get(c, c) for c in corr.columns]
    fig = go.Figure(
        data=go.Heatmap(
            z=corr.values,
            x=names,
            y=names,
            zmin=-1,
            zmax=1,
            colorscale="RdBu",
            reversescale=True,
            colorbar={"title": "correlation"},
            hovertemplate="x=%{x}<br>y=%{y}<br>corr=%{z:.3f}<extra></extra>",
        )
    )
    fig.update_layout(title=title, height=620, margin={"l": 110, "r": 30, "t": 70, "b": 110})
    return fig


def line_figure(rolling: pd.DataFrame, columns: list[str], title: str) -> go.Figure:
    fig = go.Figure()
    for col in columns:
        fig.add_trace(go.Scatter(x=rolling.index, y=rolling[col], mode="lines", name=col))
    fig.update_layout(title=title, yaxis={"range": [-1.02, 1.02], "title": "rolling correlation"}, height=460, margin={"l": 60, "r": 30, "t": 65, "b": 50})
    return fig


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
