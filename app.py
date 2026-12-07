from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from crossasset.analytics import (
    asof_correlation,
    build_price_panel,
    compute_return_panel,
    heatmap_figure,
    line_figure,
    missingness_report,
    pairwise_correlations,
    regime_comparison,
    rolling_correlations,
)
from crossasset.config import REGIME_WINDOWS, REGISTRY, SeriesSpec
from crossasset.data import DataAccessError, load_registry_series, validate_user_csv

st.set_page_config(page_title="Cross-asset correlations", layout="wide")
st.title("Cross-asset correlation heatmap")
st.caption("Local public-data research dashboard. Price returns; Treasury yield changes in basis points. No forward-filled returns, pairwise exact-date observations only.")

offline = "--offline" in sys.argv

with st.sidebar:
    st.header("Data")
    refresh = st.checkbox("Refresh downloads", value=False, disabled=offline)
    method = st.selectbox("Correlation", ["pearson", "spearman"])
    window = st.slider("Rolling window (rows)", 21, 252, 63, step=21)
    min_periods = st.slider("Minimum pairwise observations", 10, min(window, 126), min(30, window))
    keys = st.multiselect("Series", list(REGISTRY), default=list(REGISTRY), format_func=lambda k: f"{k} — {REGISTRY[k].label}")
    st.header("Optional user CSV")
    uploaded = st.file_uploader("CSV with date,value columns", type=["csv"])
    imported_key = st.text_input("Imported series key", value="user_series")
    imported_kind = st.selectbox("Imported series type", ["price", "yield"])

try:
    frames, metadata = load_registry_series({k: REGISTRY[k] for k in keys}, refresh=refresh, offline=offline)
except DataAccessError as exc:
    st.error(str(exc))
    st.stop()

registry = dict(REGISTRY)
if uploaded is not None:
    try:
        frames[imported_key] = validate_user_csv(uploaded)
        registry[imported_key] = SeriesSpec(
            key=imported_key,
            label=imported_key,
            group="user import",
            source="user CSV upload",
            source_series="user",
            url="local upload",
            kind=imported_kind,
            unit="basis-point change" if imported_kind == "yield" else "simple return",
        )
        st.sidebar.success("user CSV validated")
    except ValueError as exc:
        st.sidebar.error(f"CSV rejected: {exc}")

prices = build_price_panel(frames)
min_date, max_date = prices.index.min().date(), prices.index.max().date()
default_start = max(min_date, date(2015, 1, 1))
start, end = st.sidebar.date_input("Analysis range", value=(default_start, max_date), min_value=min_date, max_value=max_date)
if isinstance(start, tuple):
    start, end = start
prices = prices.loc[pd.Timestamp(start) : pd.Timestamp(end)].dropna(how="all")
returns = compute_return_panel(prices, registry)

corr, counts = pairwise_correlations(returns, method=method, min_periods=min_periods)
asof_corr, asof_counts, asof_date = asof_correlation(returns, window=window, min_periods=min_periods, method=method)
rolling = rolling_correlations(returns, window=window, min_periods=min_periods, method=method)
missing = missingness_report(prices, registry)
regimes = regime_comparison(returns, method=method)
labels = {k: v.label for k, v in registry.items()}

left, right = st.columns([2, 1])
with left:
    st.plotly_chart(heatmap_figure(asof_corr, labels, f"{method.title()} correlations ending {asof_date.date()}"), width="stretch")
with right:
    st.metric("As-of date", str(asof_date.date()))
    st.metric("Aligned calendar rows", len(returns))
    st.metric("Series", len(returns.columns))
    st.download_button("Export returns CSV", returns.reset_index(names="date").to_csv(index=False), "aligned_returns_and_yield_changes.csv", "text/csv")
    st.download_button("Export rolling correlations CSV", rolling.reset_index(names="date").to_csv(index=False), "rolling_correlations.csv", "text/csv")

st.subheader("Rolling pair chart")
pair_options = list(rolling.columns)
default_pairs = pair_options[:2]
selected_pairs = st.multiselect("Pairs", pair_options, default=default_pairs)
if selected_pairs:
    st.plotly_chart(line_figure(rolling, selected_pairs, f"Trailing {window}-row {method} correlation"), width="stretch")

st.subheader("Observation count and missingness")
st.dataframe(missing, width="stretch", hide_index=True)
with st.expander("Pairwise full-sample observation counts"):
    st.dataframe(counts, width="stretch")

st.subheader("Predeclared stress vs calm")
st.write("Stress: 2020-02-19 to 2020-04-30. Calm: 2017-01-03 to 2017-12-29. These fixed calendar criteria are declared before analysis rather than inferred from the output.")
st.dataframe(regimes, width="stretch", hide_index=True)

with st.expander("Source metadata and limitations"):
    st.json(metadata)
    st.write("FRED series are public downloads; availability/revision behavior remains controlled by their original providers. Missing market holidays and nonpublication days stay missing. Rolling correlations are trailing only.")
