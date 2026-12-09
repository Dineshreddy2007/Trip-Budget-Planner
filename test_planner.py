"""Tests for planner.py. Run: python test_planner.py (or pytest)."""

import pandas as pd

import planner as tp

RATES = tp.Rates(per_usd={"USD": 1.0, "INR": 80.0, "EUR": 0.5, "THB": 40.0}, source="test", live=False)


def test_convert_same_currency_is_identity():
    assert tp.convert(123.0, "INR", "INR", RATES) == 123.0


def test_convert_between_currencies():
    assert tp.convert(8000, "INR", "USD", RATES) == 100.0
    assert tp.convert(100, "USD", "INR", RATES) == 8000.0
    assert tp.convert(4000, "THB", "INR", RATES) == 8000.0


def test_clean_items_fixes_types_and_drops_empty_rows():
    raw = pd.DataFrame(
        {
            "Category": ["Food", "Nope", None],
            "Item": ["Lunch", "", None],
            "Planned": ["100", None, None],
            "Actual": [None, "x", None],
            "Currency": ["INR", "ZZZ", None],
        }
    )
    out = tp.clean_items(raw, "INR")
    assert len(out) == 1
    assert out.loc[0, "Planned"] == 100.0 and out.loc[0, "Actual"] == 0.0


def test_summary_and_per_person():
    df = pd.DataFrame(
        [("Food", "Dinner", 1000, 1200, "INR"), ("Stay", "Hotel", 100, 100, "USD")],
        columns=tp.ITEM_COLUMNS,
    )
    home = tp.with_home_amounts(df, "INR", RATES)
    s = tp.summarize(home, budget=10000, travelers=4, days=2)
    assert s["planned"] == 1000 + 8000
    assert s["actual"] == 1200 + 8000
    assert s["remaining"] == 10000 - 9200
    assert s["actual_per_person"] == 9200 / 4
    assert s["actual_per_day"] == 9200 / 2


def test_warnings_over_budget_and_category_overrun():
    df = pd.DataFrame([("Food", "Dinner", 1000, 5000, "INR")], columns=tp.ITEM_COLUMNS)
    home = tp.with_home_amounts(df, "INR", RATES)
    s = tp.summarize(home, budget=3000, travelers=2, days=1)
    msgs = tp.build_warnings(s, tp.category_table(home), lambda v: f"{v:.0f}")
    levels = [level for level, _ in msgs]
    assert "error" in levels
    assert any("Food" in text for _, text in msgs)


def test_on_track_message():
    df = pd.DataFrame([("Food", "Dinner", 1000, 800, "INR")], columns=tp.ITEM_COLUMNS)
    home = tp.with_home_amounts(df, "INR", RATES)
    s = tp.summarize(home, budget=5000, travelers=2, days=1)
    msgs = tp.build_warnings(s, tp.category_table(home), lambda v: f"{v:.0f}")
    assert msgs == [("success", "On track: spending is within the budget and every estimate.")]


def test_fetch_rates_falls_back_when_offline(monkeypatch=None):
    import requests

    original = requests.get

    def boom(*args, **kwargs):
        raise requests.ConnectionError("offline")

    requests.get = boom
    try:
        rates = tp.fetch_rates()
    finally:
        requests.get = original
    assert rates.live is False and rates.per_usd["USD"] == 1.0 and len(rates.errors) == 2


def test_fetch_rates_reads_live_payload():
    import requests

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"date": "2026-12-08", "rates": {"INR": 90.0, "EUR": 0.9}}

    original = requests.get
    requests.get = lambda *a, **k: Resp()
    try:
        rates = tp.fetch_rates()
    finally:
        requests.get = original
    assert rates.live and rates.per_usd["INR"] == 90.0 and rates.per_usd["THB"] == 35.0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
