from __future__ import annotations

import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from .config import SeriesSpec

USER_AGENT = "crossasset-correlation/0.1 local research; no API key"
TREASURY_START_YEAR = 2015


class DataAccessError(RuntimeError):
    pass


def latest_cache_file(cache_dir: Path, key: str) -> Path | None:
    files = sorted(cache_dir.glob(f"{key}__*.csv"))
    return files[-1] if files else None


def _get(url: str, timeout=(10, 45)) -> requests.Response:
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    response.raise_for_status()
    return response


def _validate_frame(out: pd.DataFrame, spec: SeriesSpec) -> pd.DataFrame:
    out = out.dropna(subset=["date"]).drop_duplicates("date").sort_values("date").reset_index(drop=True)
    if len(out) < 30:
        raise DataAccessError(f"{spec.key}: fewer than 30 dated rows")
    if int(out["value"].notna().sum()) < 30:
        raise DataAccessError(f"{spec.key}: fewer than 30 numeric observations")
    return out[["date", "value"]]


def _parse_cboe(text: str, spec: SeriesSpec) -> pd.DataFrame:
    if text.lstrip().lower().startswith(("<?xml", "<!doctype", "<html")):
        raise DataAccessError(f"{spec.key}: source returned HTML/XML rather than CSV")
    raw = pd.read_csv(io.StringIO(text))
    value_col = raw.columns[1] if len(raw.columns) > 1 else ""
    if "DATE" not in raw.columns or len(raw.columns) < 2:
        raise DataAccessError(f"{spec.key}: expected DATE and value columns, got {list(raw.columns)}")
    return _validate_frame(
        pd.DataFrame({"date": pd.to_datetime(raw["DATE"], format="%m/%d/%Y", errors="coerce"), "value": pd.to_numeric(raw[value_col], errors="coerce")}),
        spec,
    )


def _parse_ecb(payload: bytes, spec: SeriesSpec) -> pd.DataFrame:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
        name = next(n for n in archive.namelist() if n.endswith(".csv"))
        raw = pd.read_csv(archive.open(name))
    except Exception as exc:
        raise DataAccessError(f"{spec.key}: could not decode ECB zip CSV: {exc}") from exc
    if not {"Date", "USD", "JPY"}.issubset(raw.columns):
        raise DataAccessError(f"{spec.key}: ECB file lacks Date/USD/JPY columns")
    dates = pd.to_datetime(raw["Date"], errors="coerce")
    usd = pd.to_numeric(raw["USD"], errors="coerce")
    if spec.key == "eurusd":
        values = usd
    elif spec.key == "jpyusd":
        jpy = pd.to_numeric(raw["JPY"], errors="coerce")
        values = usd / jpy.where(jpy != 0)
    else:
        raise DataAccessError(f"{spec.key}: unsupported ECB series")
    return _validate_frame(pd.DataFrame({"date": dates, "value": values}), spec)


def _parse_treasury_year(text: str, spec: SeriesSpec, year: int) -> pd.DataFrame:
    raw = pd.read_csv(io.StringIO(text))
    if "Date" not in raw.columns or spec.source_series not in raw.columns:
        raise DataAccessError(f"{spec.key}: Treasury {year} lacks Date/{spec.source_series}; columns={list(raw.columns)}")
    return pd.DataFrame(
        {
            "date": pd.to_datetime(raw["Date"], format="%m/%d/%Y", errors="coerce"),
            "value": pd.to_numeric(raw[spec.source_series], errors="coerce"),
        }
    )


def _download_treasury(spec: SeriesSpec) -> pd.DataFrame:
    current_year = datetime.now(timezone.utc).year
    years = list(range(TREASURY_START_YEAR, current_year + 1))

    def one(year: int) -> pd.DataFrame:
        response = _get(spec.url.format(year=year), timeout=(10, 30))
        return _parse_treasury_year(response.text, spec, year)

    with ThreadPoolExecutor(max_workers=4) as pool:
        pieces = list(pool.map(one, years))
    return _validate_frame(pd.concat(pieces, ignore_index=True), spec)


def _parse_eia_xls(payload: bytes, spec: SeriesSpec) -> pd.DataFrame:
    try:
        raw = pd.read_excel(io.BytesIO(payload), sheet_name="Data 1", header=2)
    except Exception as exc:
        raise DataAccessError(f"{spec.key}: could not decode EIA xls: {exc}") from exc
    if "Date" not in raw.columns or len(raw.columns) < 2:
        raise DataAccessError(f"{spec.key}: EIA sheet lacks Date/value columns")
    value_col = raw.columns[1]
    return _validate_frame(
        pd.DataFrame({"date": pd.to_datetime(raw["Date"], errors="coerce"), "value": pd.to_numeric(raw[value_col], errors="coerce")}),
        spec,
    )


def download_series(spec: SeriesSpec) -> pd.DataFrame:
    if spec.handler == "treasury_yield":
        return _download_treasury(spec)
    response = _get(spec.url)
    if spec.handler == "cboe_index":
        return _parse_cboe(response.text, spec)
    if spec.handler == "ecb_fx":
        return _parse_ecb(response.content, spec)
    if spec.handler == "eia_xls":
        return _parse_eia_xls(response.content, spec)
    raise DataAccessError(f"{spec.key}: unknown handler {spec.handler}")


def write_metadata(cache_dir: Path, spec: SeriesSpec, frame: pd.DataFrame, cache_file: Path) -> Path:
    clean = frame.dropna(subset=["value"])
    meta = {
        "key": spec.key,
        "label": spec.label,
        "group": spec.group,
        "source": spec.source,
        "source_series": spec.source_series,
        "source_url": spec.url,
        "terms_url": spec.terms_url,
        "cache_file": cache_file.name,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_start": clean["date"].min().date().isoformat() if not clean.empty else None,
        "data_end": clean["date"].max().date().isoformat() if not clean.empty else None,
        "rows": int(len(frame)),
        "non_missing_rows": int(len(clean)),
        "kind": spec.kind,
        "unit": spec.unit,
        "fx_orientation": spec.fx_orientation,
        "notes": spec.notes,
    }
    path = cache_file.with_suffix(".json")
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return path


def fetch_series(spec: SeriesSpec, cache_dir: Path | str = "data/raw", refresh: bool = False, offline: bool = False) -> tuple[pd.DataFrame, dict]:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = latest_cache_file(cache_dir, spec.key)
    if offline or (cached is not None and not refresh):
        if cached is None:
            raise DataAccessError(f"{spec.key}: offline/no cached copy; run `python -m crossasset.cli download` when online")
        frame = pd.read_csv(cached, parse_dates=["date"])
        meta_file = cached.with_suffix(".json")
        meta = json.loads(meta_file.read_text()) if meta_file.exists() else {"cache_file": cached.name, "offline_cache": True}
        return frame, meta

    try:
        frame = download_series(spec)
    except (requests.RequestException, DataAccessError) as exc:
        if cached is not None:
            frame = pd.read_csv(cached, parse_dates=["date"])
            meta_file = cached.with_suffix(".json")
            meta = json.loads(meta_file.read_text()) if meta_file.exists() else {"cache_file": cached.name}
            meta["stale_cache_reason"] = str(exc)
            return frame, meta
        if isinstance(exc, DataAccessError):
            raise
        raise DataAccessError(f"{spec.key}: download failed and no cache exists: {exc}") from exc

    datestamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    cache_file = cache_dir / f"{spec.key}__{datestamp}.csv"
    frame.to_csv(cache_file, index=False, date_format="%Y-%m-%d")
    write_metadata(cache_dir, spec, frame, cache_file)
    return frame, json.loads(cache_file.with_suffix(".json").read_text())


def load_registry_series(registry: dict[str, SeriesSpec], cache_dir: Path | str = "data/raw", refresh: bool = False, offline: bool = False) -> tuple[dict[str, pd.DataFrame], dict[str, dict]]:
    frames, metadata = {}, {}
    errors = []
    for key, spec in registry.items():
        try:
            frames[key], metadata[key] = fetch_series(spec, cache_dir, refresh=refresh, offline=offline)
        except DataAccessError as exc:
            errors.append(str(exc))
    if errors and not frames:
        raise DataAccessError("No series could be loaded. " + " | ".join(errors))
    if errors:
        metadata["_errors"] = {"errors": errors}
    return frames, metadata


def validate_user_csv(path_or_buffer) -> pd.DataFrame:
    """Validate a user CSV with required columns date,value.

    Extra columns are ignored. Dates must parse, values must be numeric, duplicate dates
    are rejected, and at least 30 rows are required for correlation work.
    """
    try:
        raw = pd.read_csv(path_or_buffer)
    except Exception as exc:
        raise ValueError(f"Could not read CSV: {exc}") from exc
    required = {"date", "value"}
    missing = required.difference(raw.columns)
    if missing:
        raise ValueError(f"CSV must contain columns date,value; missing {sorted(missing)}")
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(raw["date"], errors="coerce"),
            "value": pd.to_numeric(raw["value"], errors="coerce"),
        }
    )
    bad_dates = int(out["date"].isna().sum())
    if bad_dates:
        raise ValueError(f"{bad_dates} rows have invalid dates")
    if out["date"].duplicated().any():
        raise ValueError("duplicate dates are not allowed")
    if len(out) < 30:
        raise ValueError("at least 30 rows are required")
    if int(out["value"].notna().sum()) < 30:
        raise ValueError("at least 30 non-missing numeric values are required")
    return out.sort_values("date").reset_index(drop=True)
