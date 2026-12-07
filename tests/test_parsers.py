import io
import zipfile

import pandas as pd
import pytest

from crossasset.config import REGISTRY
from crossasset.data import _parse_cboe, _parse_ecb, _parse_eia_xls, _parse_treasury_year


def test_cboe_parser():
    text = "DATE,SPX\n01/02/2024,100.0\n" + "\n".join(f"01/{day:02d}/2024,{100+day}" for day in range(3, 32))
    out = _parse_cboe(text, REGISTRY["spx"])
    assert len(out) >= 29
    assert out["date"].iloc[0] == pd.Timestamp("2024-01-02")


def test_ecb_parser_normalizes_jpy_cross():
    rows = ["Date,USD,JPY"] + [f"2024-01-{day:02d},1.10,110.0" for day in range(1, 29)] + ["2024-02-01,1.10,110.0", "2024-02-02,1.10,110.0"]
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as z:
        z.writestr("eurofxref-hist.csv", "\n".join(rows))
    eur = _parse_ecb(payload.getvalue(), REGISTRY["eurusd"])
    payload.seek(0)
    jpy = _parse_ecb(payload.getvalue(), REGISTRY["jpyusd"])
    assert eur["value"].iloc[0] == pytest.approx(1.10)
    assert jpy["value"].iloc[0] == pytest.approx(0.01)


def test_treasury_parser():
    rows = ['Date,"2 Yr","10 Yr"'] + [f"01/{day:02d}/2024,4.0,4.2" for day in range(1, 32)]
    out = _parse_treasury_year("\n".join(rows), REGISTRY["us10y"], 2024)
    assert out["value"].iloc[0] == pytest.approx(4.2)
