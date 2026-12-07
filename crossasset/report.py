from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .analytics import (
    asof_correlation,
    build_price_panel,
    compute_return_panel,
    heatmap_figure,
    line_figure,
    missingness_report,
    pairwise_correlations,
    regime_comparison,
    rolling_correlations,
    write_json,
)
from .config import REGIME_WINDOWS, REGISTRY
from .data import load_registry_series
from .demo import DEMO_REGISTRY, demo_series


def generate_report(
    out_dir: str | Path,
    cache_dir: str | Path = "data/raw",
    refresh: bool = False,
    offline: bool = False,
    method: str = "pearson",
    window: int = 63,
    min_periods: int = 30,
    start: str | None = None,
    end: str | None = None,
    demo: bool = False,
) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    registry = DEMO_REGISTRY if demo else REGISTRY
    frames, metadata = (demo_series() if demo else
                        load_registry_series(registry, cache_dir=cache_dir, refresh=refresh, offline=offline))
    prices = build_price_panel(frames)
    if start:
        prices = prices.loc[pd.Timestamp(start) :]
    if end:
        prices = prices.loc[: pd.Timestamp(end)]
    prices = prices.dropna(how="all")
    if prices.empty:
        raise ValueError("no observations in selected date range")
    returns = compute_return_panel(prices, registry)

    corr, counts = pairwise_correlations(returns, method=method, min_periods=min_periods)
    asof_corr, asof_counts, asof_date = asof_correlation(returns, window=window, min_periods=min_periods, method=method)
    rolling = rolling_correlations(returns, window=window, min_periods=min_periods, method=method)
    missing = missingness_report(prices, registry)
    regimes = regime_comparison(returns, method=method)

    prices.reset_index(names="date").to_csv(out_dir / "aligned_price_levels.csv", index=False, date_format="%Y-%m-%d")
    returns.reset_index(names="date").to_csv(out_dir / "aligned_returns_and_yield_changes.csv", index=False, date_format="%Y-%m-%d")
    corr.to_csv(out_dir / "full_sample_correlation_matrix.csv")
    counts.to_csv(out_dir / "full_sample_observation_counts.csv")
    asof_corr.to_csv(out_dir / "asof_correlation_matrix.csv")
    asof_counts.to_csv(out_dir / "asof_observation_counts.csv")
    rolling.reset_index(names="date").to_csv(out_dir / "rolling_correlations.csv", index=False, date_format="%Y-%m-%d")
    missing.to_csv(out_dir / "missingness.csv", index=False)
    regimes.to_csv(out_dir / "predeclared_regime_comparison.csv", index=False)

    labels = {k: v.label for k, v in registry.items()}
    prefix = "Synthetic demo: " if demo else ""
    heatmap = heatmap_figure(asof_corr, labels, f"{prefix}{method.title()} correlations, trailing {window} observations ending {asof_date.date()}")
    heatmap.write_html(out_dir / "asof_heatmap.html", include_plotlyjs=True)
    preferred = [c for c in rolling.columns if c.startswith("spx /")][:3] or list(rolling.columns[:3])
    lines = line_figure(rolling, preferred, f"{prefix}Trailing {window}-observation {method} correlations")
    lines.write_html(out_dir / "rolling_pair_chart.html", include_plotlyjs=True)

    strongest = _extreme_pairs(corr, counts, largest=True)
    weakest = _extreme_pairs(corr, counts, largest=False)
    provenance = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "synthetic": demo,
        "method": method,
        "window": window,
        "min_periods": min_periods,
        "start": start,
        "end": end,
        "asof_date": asof_date.date().isoformat(),
        "series_metadata": metadata,
        "regime_windows": REGIME_WINDOWS,
    }
    write_json(out_dir / "provenance.json", provenance)

    report_md = render_markdown_report(
        method=method,
        window=window,
        min_periods=min_periods,
        asof_date=asof_date,
        missing=missing,
        strongest=strongest,
        weakest=weakest,
        regimes=regimes,
        metadata=metadata,
        demo=demo,
    )
    (out_dir / "REPORT.md").write_text(report_md, encoding="utf-8")
    return {
        "out_dir": str(out_dir),
        "rows": int(len(returns)),
        "series": list(returns.columns),
        "asof_date": asof_date.date().isoformat(),
        "strongest": strongest,
        "weakest": weakest,
    }


def _extreme_pairs(corr: pd.DataFrame, counts: pd.DataFrame, largest: bool) -> dict:
    rows = []
    cols = list(corr.columns)
    for i, a in enumerate(cols):
        for b in cols[i + 1 :]:
            if pd.notna(corr.loc[a, b]):
                rows.append((float(corr.loc[a, b]), f"{a} / {b}", int(counts.loc[a, b])))
    if not rows:
        return {"pair": None, "correlation": None, "observations": 0}
    value, pair, n = (max if largest else min)(rows, key=lambda x: x[0])
    return {"pair": pair, "correlation": round(value, 4), "observations": n}


def render_markdown_report(method, window, min_periods, asof_date, missing, strongest, weakest, regimes, metadata, demo=False) -> str:
    errors = metadata.get("_errors", {}).get("errors", [])
    source = ("Generated from synthetic demonstration data. Dates are scenario labels, not market observations."
              if demo else "Generated from locally cached public data.")
    lines = [
        "# Cross-asset correlation report",
        "",
        f"{source} Method: **{method}**. Rolling/as-of window: **{window} trailing calendar rows**; minimum pairwise observations: **{min_periods}**.",
        f"As-of heatmap date: **{asof_date.date()}**.",
        "",
        "Price series use simple daily returns. Yield series use first differences multiplied by 100 and are explicitly interpreted as **basis-point changes**. No returns are forward-filled; correlations use pairwise complete observations on exact shared dates only, so there is no lookahead in the trailing windows.",
        "",
        "## Headline measured results",
        "",
        f"- Highest full-sample pairwise correlation: **{strongest['pair']} = {strongest['correlation']}** ({strongest['observations']} observations).",
        f"- Lowest full-sample pairwise correlation: **{weakest['pair']} = {weakest['correlation']}** ({weakest['observations']} observations).",
        "",
        "## Missingness",
        "",
        missing.to_markdown(index=False),
        "",
        "## Predeclared stress/calm comparison",
        "",
        ("Demo series have an artificial change in correlation during the stress window. This is not evidence about real markets." if demo else
         "Fixed before analysis: stress = 2020-02-19 through 2020-04-30 (COVID liquidity/volatility shock); calm = 2017-01-03 through 2017-12-29 (a predeclared low-volatility calendar year). These are reproducible calendar criteria, not regimes selected after inspecting correlation output."),
        "",
        regimes.sort_values("stress_minus_calm", ascending=False).head(10).to_markdown(index=False),
        "",
        "## Files",
        "",
        "- `asof_heatmap.html` — interactive heatmap",
        "- `rolling_pair_chart.html` — interactive rolling pair chart",
        "- `aligned_returns_and_yield_changes.csv` — exported analysis input",
        "- `rolling_correlations.csv`, correlation matrices, observation counts, missingness, and provenance JSON",
    ]
    if errors:
        lines += ["", "## Load warnings", ""] + [f"- {e}" for e in errors]
    return "\n".join(lines) + "\n"
