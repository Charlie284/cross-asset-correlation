import json
from pathlib import Path

from pandas.testing import assert_frame_equal
from streamlit.testing.v1 import AppTest

from crossasset import report
from crossasset.cli import main
from crossasset.demo import demo_series


def test_demo_series_is_repeatable():
    first, metadata = demo_series()
    second, other = demo_series()
    assert metadata == other
    assert len(first) == 4
    for key in first:
        assert metadata[key]["synthetic"] is True
        assert_frame_equal(first[key], second[key])


def test_demo_report_without_cache(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("demo tried loading provider data")

    monkeypatch.setattr(report, "load_registry_series", fail)
    cache = tmp_path / "no-cache"
    output = tmp_path / "report"
    assert main(["report", "--demo", "--cache-dir", str(cache), "--out", str(output)]) == 0
    assert not cache.exists()
    assert json.loads((output / "provenance.json").read_text())["synthetic"] is True
    assert "not market observations" in (output / "REPORT.md").read_text()
    assert "Synthetic demo:" in (output / "asof_heatmap.html").read_text()


def test_demo_dashboard_without_cache(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["app.py", "--demo"])
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=20).run()
    assert not app.exception
    assert "Synthetic demo" in app.info[0].value
    assert [m.value for m in app.metric if m.label == "Series"] == ["4"]
    assert not (tmp_path / "data").exists()
