"""Stage 5 smoke tests for the Streamlit app (see SPEC.md). No real network here."""
from datetime import date
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from optionslab import data

APP = str(Path(__file__).resolve().parent.parent / "app.py")
TIMEOUT = 120


def offline(start, end):
    raise ConnectionError("tests run offline")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """No network, empty cache, fresh streamlit caches."""
    monkeypatch.setattr(data, "fetch_yfinance", offline)
    monkeypatch.setattr(data, "CACHE_DIR", tmp_path / "cache")
    st.cache_data.clear()
    yield
    st.cache_data.clear()


def start():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT).run()
    assert not at.exception
    return at


def labels(at):
    return [m.label for m in at.metric]


def test_app_starts_with_three_tabs():
    at = start()
    assert [t.label for t in at.tabs] == ["Simulator", "History", "Methodology"]
    assert not at.error


def test_simulator_runs_on_button():
    at = start()
    assert "Mean P&L" not in labels(at)
    at.number_input(key="sim_n_paths").set_value(30)
    at.button(key="sim_run").click().run()
    assert not at.exception and not at.error
    assert "Mean P&L" in labels(at) and "Win rate" in labels(at)
    assert len(at.get("plotly_chart")) >= 4


def test_simulator_result_survives_other_widget_changes():
    at = start()
    at.number_input(key="sim_n_paths").set_value(30)
    at.button(key="sim_run").click().run()
    at.selectbox(key="cfg_kind").set_value("put").run()
    assert not at.exception
    assert "Mean P&L" in labels(at)


def test_history_runs_on_snapshot():
    at = start()
    at.date_input(key="hist_start").set_value(date(2019, 1, 1))
    at.date_input(key="hist_end").set_value(date(2020, 12, 31))
    at.selectbox(key="cfg_kind").set_value("straddle")
    at.selectbox(key="cfg_side").set_value("short")
    at.selectbox(key="cfg_mode").set_value("rolling")
    at.button(key="hist_run").click().run()
    assert not at.exception and not at.error
    assert "Total P&L" in labels(at)
    assert len(at.get("plotly_chart")) >= 4
    text = " ".join(e.value for e in list(at.caption) + list(at.info) + list(at.markdown))
    assert "model price" in text  # the option price is modelled, and the app says so


def test_history_shows_message_when_data_is_unavailable(monkeypatch, tmp_path):
    monkeypatch.setattr(data, "SNAPSHOT_PATH", tmp_path / "missing.csv")
    at = start()
    at.button(key="hist_run").click().run()
    assert not at.exception
    assert len(at.error) == 1
    assert "Total P&L" not in labels(at)


def test_history_rejects_start_after_end():
    at = start()
    at.date_input(key="hist_start").set_value(date(2021, 1, 1))
    at.date_input(key="hist_end").set_value(date(2020, 1, 1))
    at.button(key="hist_run").click().run()
    assert not at.exception
    assert len(at.error) == 1
