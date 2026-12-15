"""Headless smoke test of the Streamlit app using Streamlit's AppTest framework.
This checks that the app runs and responds to widgets WITHOUT raising exceptions.
It does not replace looking at the dashboard in a real browser."""
import os

from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(__file__), "..", "scada_dashboard.py")


def make():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def test_app_starts_and_runs_and_shows_metrics():
    at = make()
    [b for b in at.sidebar.button if b.label == "Run"][0].click().run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "PT-101 Pressure" in labels and "GT-101 Gas" in labels


def test_fault_injection_and_stage5_view():
    at = make()
    [b for b in at.sidebar.button if b.label == "Run"][0].click().run()
    at.sidebar.checkbox(key="f_gas_leak").check().run()
    assert not at.exception
    at.sidebar.radio[0].set_value("Stage 5 - Mini SCADA").run()
    assert not at.exception
    assert "GT-101 Gas" not in [m.label for m in at.metric]       # gas is a Stage 6 feature
