from dataclasses import dataclass

ECB_ZIP = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip"
TREASURY_YEAR_CSV = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv"
)


@dataclass(frozen=True)
class SeriesSpec:
    key: str
    label: str
    group: str
    source: str
    source_series: str
    url: str
    kind: str  # "price" or "yield"
    unit: str
    handler: str
    terms_url: str
    fx_orientation: str = "not_fx"  # usd_per_foreign, derived_usd_per_foreign, not_fx
    notes: str = ""


REGISTRY = {
    "spx": SeriesSpec(
        key="spx",
        label="S&P 500 index",
        group="equities",
        source="Cboe U.S. Indices daily prices",
        source_series="SPX_History.csv",
        url="https://cdn.cboe.com/api/global/us_indices/daily_prices/SPX_History.csv",
        kind="price",
        unit="index level",
        handler="cboe_index",
        terms_url="https://www.cboe.com/use-of-content/",
    ),
    "djx": SeriesSpec(
        key="djx",
        label="Dow Jones Industrial Average (Cboe DJX)",
        group="equities",
        source="Cboe U.S. Indices daily prices",
        source_series="DJX_History.csv",
        url="https://cdn.cboe.com/api/global/us_indices/daily_prices/DJX_History.csv",
        kind="price",
        unit="index level",
        handler="cboe_index",
        terms_url="https://www.cboe.com/use-of-content/",
        notes="DJX is a scaled Dow Jones Industrial Average index; simple returns are scale-invariant.",
    ),
    "eurusd": SeriesSpec(
        key="eurusd",
        label="EUR in USD",
        group="fx",
        source="European Central Bank euro reference rates",
        source_series="eurofxref-hist.csv USD",
        url=ECB_ZIP,
        kind="price",
        unit="USD per EUR",
        handler="ecb_fx",
        terms_url="https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html",
        fx_orientation="usd_per_foreign",
    ),
    "jpyusd": SeriesSpec(
        key="jpyusd",
        label="JPY in USD",
        group="fx",
        source="European Central Bank euro reference rates",
        source_series="eurofxref-hist.csv USD/JPY cross",
        url=ECB_ZIP,
        kind="price",
        unit="USD per JPY",
        handler="ecb_fx",
        terms_url="https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html",
        fx_orientation="derived_usd_per_foreign",
        notes="ECB publishes foreign units per EUR. USD/JPY is computed as (USD per EUR)/(JPY per EUR), giving USD per JPY.",
    ),
    "us10y": SeriesSpec(
        key="us10y",
        label="US 10Y Treasury par yield",
        group="rates",
        source="U.S. Treasury daily par yield curve",
        source_series="10 Yr",
        url=TREASURY_YEAR_CSV,
        kind="yield",
        unit="basis-point change",
        handler="treasury_yield",
        terms_url="https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics",
    ),
    "us2y": SeriesSpec(
        key="us2y",
        label="US 2Y Treasury par yield",
        group="rates",
        source="U.S. Treasury daily par yield curve",
        source_series="2 Yr",
        url=TREASURY_YEAR_CSV,
        kind="yield",
        unit="basis-point change",
        handler="treasury_yield",
        terms_url="https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics",
    ),
    "wti": SeriesSpec(
        key="wti",
        label="WTI crude oil spot",
        group="commodities",
        source="U.S. Energy Information Administration",
        source_series="RWTC daily",
        url="https://www.eia.gov/dnav/pet/hist_xls/RWTCD.xls",
        kind="price",
        unit="USD per barrel",
        handler="eia_xls",
        terms_url="https://www.eia.gov/about/copyrights_reuse.php",
    ),
    "henryhub": SeriesSpec(
        key="henryhub",
        label="Henry Hub natural gas spot",
        group="commodities",
        source="U.S. Energy Information Administration",
        source_series="RNGWHHD daily",
        url="https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls",
        kind="price",
        unit="USD per million Btu",
        handler="eia_xls",
        terms_url="https://www.eia.gov/about/copyrights_reuse.php",
    ),
}

GROUPS = ("equities", "fx", "rates", "commodities")

# Fixed before analysis. These windows are not inferred from the correlation output.
# COVID shock: the 2020 liquidity/volatility crisis. Calm: the broadly documented low-volatility 2017 year.
REGIME_WINDOWS = {
    "stress_covid_2020": ("2020-02-19", "2020-04-30"),
    "calm_2017": ("2017-01-03", "2017-12-29"),
}
