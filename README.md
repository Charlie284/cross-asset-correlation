# Cross-asset correlation heatmap

Downloaded market-data snapshots and generated reports stay in the local checkout and are not included in Git. Fetch the sources yourself or use your own authorized CSVs; the data-source terms below still apply.

A local-only Python research app for comparing aligned daily returns across equity indices, foreign exchange, interest rates, and commodities. It has:

- a CLI (`python -m crossasset.cli ...`)
- a local Streamlit/Plotly dashboard (`app.py`)
- cached, dated real-data downloads in `data/raw/`
- CSV exports and interactive HTML reports in `reports/`
- a built-in synthetic offline demo, automated tests, and a separate cached real-data smoke check

This is a research tool, not investment advice. It has no trading, brokerage, order, credential, cloud, or paid-API functionality.

## Setup

Tested with Python 3.15.2 on macOS. From a clean checkout, create a virtual environment and install the dependencies. Installation may need internet access; the demo commands below do not.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Dependencies are listed in `requirements.txt`: pandas, numpy, plotly, streamlit, pytest, requests, tabulate, and xlrd.

## Offline demo (no market data required)

```bash
.venv/bin/python -m crossasset.cli report --demo --out reports/demo
.venv/bin/streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false -- --demo
```

Open `reports/demo/asof_heatmap.html` or the local URL printed by Streamlit for the dashboard. The demo generates four repeatable synthetic series and an artificial stress window; its date labels are not market observations. It never loads the provider cache or downloads market data. The reports are generated locally and not part of the repository.

## Real-data commands

Download or refresh the public data cache:

```bash
.venv/bin/python -m crossasset.cli download --refresh
```

After populating the cache, generate a real-data report without network access:

```bash
.venv/bin/python -m crossasset.cli report --out reports/example_report --offline --start 2015-01-01
```

Run the interactive local dashboard:

```bash
.venv/bin/streamlit run app.py -- --offline
```

Then open the local URL printed by Streamlit, normally `http://localhost:8501`. Omit `-- --offline` if you want the dashboard's refresh checkbox to download newer data.

Run unit tests:

```bash
.venv/bin/pytest
```

Run the end-to-end real-data smoke check. It uses only the cached public files and writes a complete report under `reports/smoke/`:

```bash
.venv/bin/python -m crossasset.cli smoke --out reports/smoke
```

Validate a user CSV import:

```bash
.venv/bin/python -m crossasset.cli validate-csv path/to/file.csv
```

The user CSV schema is exactly:

```csv
date,value
2024-01-02,100.0
2024-01-03,101.1
```

Required columns are `date` and `value`; extra columns are ignored. Dates must parse and be unique, values must be numeric, and at least 30 rows and 30 non-missing numeric observations are required. In the dashboard, imported series are additionally labeled as either price series or yield series.

## Data sources, access, and terms

All configured series were downloaded without credentials or payment. Public access and the terms/documentation pages below were checked on 2026-12-06 local time. The cached snapshots are dated `20261207` because the downloader stamps files in UTC. Exact URLs are also stored per series in `data/raw/*.json` and `reports/example_report/provenance.json`.

| Group | Series | Source and URL | Observed cached range | Terms/access note |
|---|---|---|---|---|
| Equities | `spx` S&P 500 index | Cboe U.S. Indices daily prices: `https://cdn.cboe.com/api/global/us_indices/daily_prices/SPX_History.csv` | 1975-01-02 to 2026-12-04 | Cboe content is not public-domain. Cboe's website terms permit limited personal non-commercial download/viewing and separate approval/licensing may be required for redistribution or external use. Keep this project local unless you have reviewed/obtained the needed permission: `https://www.cboe.com/use-of-content/` |
| Equities | `djx` Dow Jones Industrial Average (Cboe DJX, scaled) | Cboe U.S. Indices daily prices: `https://cdn.cboe.com/api/global/us_indices/daily_prices/DJX_History.csv` | 1997-09-29 to 2026-12-04 | Same Cboe restriction. Returns are scale-invariant, so DJX scaling does not affect correlations. |
| FX | `eurusd` EUR in USD | ECB euro foreign exchange reference rates zip: `https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip` | 1999-01-04 to 2026-12-04 | Public ECB statistical reference rates. Documentation: `https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html` |
| FX | `jpyusd` JPY in USD | Same ECB file, computed cross rate | 1999-01-04 to 2026-12-04 | ECB reports foreign currency units per EUR. The app computes `(USD per EUR)/(JPY per EUR)` and stores USD per JPY so FX orientation is consistent. |
| Rates | `us10y` US 10Y par yield | U.S. Treasury daily rates CSVs by year, e.g. `https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/2026/all?type=daily_treasury_yield_curve&field_tdr_date_value=2026&page&_format=csv` | 2015-01-02 to 2026-12-03 | U.S. Treasury public interest-rate statistics. Documentation: `https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics` and the XML/feed documentation at `https://home.treasury.gov/treasury-daily-interest-rate-xml-feed` |
| Rates | `us2y` US 2Y par yield | Same Treasury source | 2015-01-02 to 2026-12-03 | Same Treasury note. |
| Commodities | `wti` WTI crude oil spot | EIA Excel file: `https://www.eia.gov/dnav/pet/hist_xls/RWTCD.xls` | 1986-01-02 to 2026-12-01 | EIA says U.S. government publications are public domain and asks for source acknowledgment: `https://www.eia.gov/about/copyrights_reuse.php` |
| Commodities | `henryhub` Henry Hub natural gas spot | EIA Excel file: `https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls` | 1997-01-07 to 2026-12-01 | Same EIA reuse note. |

The app does not use Stooq because its download endpoint currently presents a browser verification challenge in this environment; the app does not bypass that control. FRED was considered but direct CSV requests timed out here, so no provider switch or workaround was attempted.

## Methodology

- Price/index/commodity/FX series use simple daily returns: `value_t / value_(t-1) - 1`.
- Treasury series are yields, not bond prices. The app uses first differences multiplied by 100 and labels them explicitly as **basis-point changes**. They are not total returns.
- FX series are normalized to USD per foreign currency unit. Positive EURUSD or JPYUSD returns mean appreciation of EUR or JPY versus USD.
- Missing values remain missing. Returns are never forward-filled.
- Correlations use pairwise complete observations on exact shared dates. Different market holidays therefore reduce each pair's observation count rather than being filled.
- Pearson is the default. Spearman is available in the CLI and dashboard; Spearman rolling windows are slower because they are rank-transformed per window.
- Rolling and as-of matrices use trailing windows only. The default is 63 rows with at least 30 pairwise observations.
- The observation-count matrices and missingness table are exported so the magnitude of pairwise deletion is visible.

## Stress and calm regimes

The comparison windows are fixed before analysis:

- stress: 2020-02-19 through 2020-04-30, the COVID liquidity/volatility shock
- calm: 2017-01-03 through 2017-12-29, a predeclared low-volatility calendar year

These are transparent calendar criteria, not retrospective labels inferred from the correlation results. They are simple and reproducible, but they are not a statistically estimated regime model.

## Tests and measured results

Earlier measurements from a local real-data checkout (the cache and logs are not shipped):

- Unit tests: `reports/test_results.txt` — **12 passed in 0.48s**
- End-to-end real-data smoke: `reports/real_data_smoke.txt` — **PASS**, all four groups, 8 series, 3,090 aligned calendar rows, as-of 2026-12-04
- Dashboard verification: `reports/dashboard_verification.txt` — HTTP 200 and Streamlit `AppTest` completed with zero exceptions
- Example report: `reports/example_report/REPORT.md`

Measured example-report headline values from the real cached data:

- highest full-sample pair: `spx / djx = 0.9454` over 2,902 observations
- lowest full-sample pair: `jpyusd / us10y = -0.2164` over 2,816 observations

The unit tests cover known positive/negative synthetic pairs, pairwise NaNs without forward filling, no future data in rolling windows, zero variance, minimum-sample enforcement, yield changes in basis points, FX orientation metadata, CSV schema validation, and Spearman rank correlation without SciPy. Synthetic series for tests and the offline demo are generated in memory and are not presented as real data.

## Report outputs

`reports/example_report/` contains:

- `REPORT.md` — summary with measured headline values and limitations
- `asof_heatmap.html` — interactive heatmap with Plotly embedded for offline viewing
- `rolling_pair_chart.html` — interactive rolling pair chart with Plotly embedded for offline viewing
- `aligned_price_levels.csv` — aligned input levels/yields
- `aligned_returns_and_yield_changes.csv` — exported returns and basis-point changes
- `rolling_correlations.csv` — rolling pair export
- `full_sample_correlation_matrix.csv` and observation-count matrices
- `asof_correlation_matrix.csv` and observation-count matrices
- `missingness.csv`
- `predeclared_regime_comparison.csv`
- `provenance.json` — source URLs, terms URLs, download timestamps, cache files, data ranges, method, and window settings

## Limitations

- Correlation is not causation and is unstable across volatility regimes.
- Daily close/fixing timestamps differ across markets, so exact-date correlation can mix nonsynchronous economic events.
- Treasury par yield changes are not Treasury bond or futures returns.
- Exact-date pairwise deletion can create different observation counts for different pairs.
- The rolling window is counted in rows of the aligned calendar, not in exact calendar days.
- Data may be revised, corrected, discontinued, or delayed by providers.
- Cboe raw data should not be republished or externally redistributed without reviewing/obtaining the required permission. The cached CSVs are local research inputs.
- No look-ahead is intentional: rolling windows only use observations up to each row's date. This is also directly tested.

## License

The code and documentation are licensed under the [MIT License](LICENSE). Third-party market data is not distributed with this project and is governed by the respective providers’ terms.
