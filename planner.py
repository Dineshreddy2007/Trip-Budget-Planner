"""Core logic for the Trip Budget Planner.

Everything here is plain Python and pandas, so it can be tested without
Streamlit. The Streamlit interface lives in app.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
import requests

CATEGORIES = ["Travel", "Stay", "Food", "Activities", "Shopping", "Other"]

CURRENCIES = [
    "INR", "USD", "EUR", "GBP", "JPY", "SGD", "THB",
    "AUD", "CAD", "CHF", "MYR", "IDR", "CNY", "KRW",
]

# Approximate units per 1 USD. Only used when every live API call fails,
# so the app still works offline (for example on a hackathon venue Wi-Fi).
FALLBACK_RATES_PER_USD = {
    "USD": 1.0, "INR": 85.0, "EUR": 0.92, "GBP": 0.78, "JPY": 150.0,
    "SGD": 1.33, "THB": 35.0, "AUD": 1.5, "CAD": 1.36, "CHF": 0.88,
    "MYR": 4.5, "IDR": 15800.0, "CNY": 7.2, "KRW": 1350.0,
}

# (name, url, params, how to read the rates out of the JSON)
RATE_PROVIDERS = [
    (
        "Frankfurter",
        "https://api.frankfurter.dev/v1/latest",
        {"base": "USD"},
        lambda data: (data["rates"], data.get("date", "")),
    ),
    (
        "open.er-api.com",
        "https://open.er-api.com/v6/latest/USD",
        {},
        lambda data: (data["rates"], data.get("time_last_update_utc", "")),
    ),
]

ITEM_COLUMNS = ["Category", "Item", "Planned", "Actual", "Currency"]


@dataclass
class Rates:
    """Exchange rates expressed as units of each currency per 1 USD."""

    per_usd: dict[str, float]
    source: str
    as_of: str = ""
    live: bool = False
    errors: list[str] = field(default_factory=list)


def fetch_rates(timeout: float = 6.0) -> Rates:
    """Try each live provider in order, then fall back to built-in rates."""
    errors: list[str] = []
    for name, url, params, read in RATE_PROVIDERS:
        try:
            response = requests.get(url, params=params, timeout=timeout)
            response.raise_for_status()
            rates, as_of = read(response.json())
            table = dict(FALLBACK_RATES_PER_USD)  # fills any code the API lacks
            table.update({code: float(value) for code, value in rates.items()})
            table["USD"] = 1.0
            return Rates(per_usd=table, source=name, as_of=str(as_of), live=True, errors=errors)
        except Exception as exc:  # network, HTTP, or JSON shape problems
            errors.append(f"{name}: {exc}")
    return Rates(
        per_usd=dict(FALLBACK_RATES_PER_USD),
        source="Built-in approximate rates (offline)",
        live=False,
        errors=errors,
    )


def convert(amount: float, from_cur: str, to_cur: str, rates: Rates) -> float:
    """Convert an amount between two currencies using USD-based rates."""
    if from_cur == to_cur:
        return float(amount)
    table = rates.per_usd
    if from_cur not in table or to_cur not in table:
        raise KeyError(f"No rate for {from_cur} or {to_cur}")
    return float(amount) / table[from_cur] * table[to_cur]


def sample_items(home_currency: str = "INR") -> pd.DataFrame:
    """Example rows so the app opens in a working state."""
    rows = [
        ("Travel", "Return train tickets", 9600, 9600, home_currency),
        ("Travel", "Scooter rental", 3000, 3400, home_currency),
        ("Stay", "Beach villa, 3 nights", 18000, 18000, home_currency),
        ("Food", "Meals and cafes", 8000, 9800, home_currency),
        ("Activities", "Water sports", 4800, 3600, home_currency),
        ("Shopping", "Souvenirs", 2000, 0, home_currency),
    ]
    return pd.DataFrame(rows, columns=ITEM_COLUMNS)


def clean_items(df: pd.DataFrame, home_currency: str) -> pd.DataFrame:
    """Drop empty rows, fix types and fill blanks so maths never breaks."""
    out = df.copy()
    for col in ITEM_COLUMNS:
        if col not in out.columns:
            out[col] = None
    out = out[ITEM_COLUMNS]
    out["Category"] = out["Category"].where(out["Category"].isin(CATEGORIES), "Other")
    out["Item"] = out["Item"].fillna("").astype(str)
    out["Planned"] = pd.to_numeric(out["Planned"], errors="coerce").fillna(0.0).clip(lower=0)
    out["Actual"] = pd.to_numeric(out["Actual"], errors="coerce").fillna(0.0).clip(lower=0)
    out["Currency"] = out["Currency"].where(out["Currency"].isin(CURRENCIES), home_currency)
    keep = (out["Item"].str.strip() != "") | (out["Planned"] > 0) | (out["Actual"] > 0)
    return out[keep].reset_index(drop=True)


def with_home_amounts(df: pd.DataFrame, home_currency: str, rates: Rates) -> pd.DataFrame:
    """Add Planned (home) and Actual (home) columns converted to the home currency."""
    out = df.copy()
    out["Planned (home)"] = [
        convert(row.Planned, row.Currency, home_currency, rates) for row in out.itertuples()
    ]
    out["Actual (home)"] = [
        convert(row.Actual, row.Currency, home_currency, rates) for row in out.itertuples()
    ]
    return out


def category_table(items_home: pd.DataFrame) -> pd.DataFrame:
    """Planned vs actual per category, in home currency, for the chart."""
    grouped = items_home.groupby("Category")[["Planned (home)", "Actual (home)"]].sum()
    grouped = grouped.reindex(CATEGORIES).fillna(0.0)
    grouped.columns = ["Planned", "Actual"]
    grouped["Difference"] = grouped["Actual"] - grouped["Planned"]
    return grouped


def summarize(items_home: pd.DataFrame, budget: float, travelers: int, days: int) -> dict:
    """Headline numbers for the dashboard."""
    travelers = max(1, int(travelers))
    days = max(1, int(days))
    planned = float(items_home["Planned (home)"].sum())
    actual = float(items_home["Actual (home)"].sum())
    return {
        "budget": float(budget),
        "planned": planned,
        "actual": actual,
        "remaining": float(budget) - actual,
        "planned_remaining": float(budget) - planned,
        "used_pct": (actual / budget * 100) if budget > 0 else (100.0 if actual > 0 else 0.0),
        "planned_pct": (planned / budget * 100) if budget > 0 else (100.0 if planned > 0 else 0.0),
        "planned_per_person": planned / travelers,
        "actual_per_person": actual / travelers,
        "actual_per_day": actual / days,
        "left_per_person": (float(budget) - actual) / travelers,
        "left_per_day": max(float(budget) - actual, 0.0) / days,
    }


def build_warnings(summary: dict, categories: pd.DataFrame, fmt) -> list[tuple[str, str]]:
    """Return (level, message) pairs. Level is 'error', 'warning' or 'success'.

    fmt is a function that formats a number in the home currency.
    """
    warnings: list[tuple[str, str]] = []
    budget = summary["budget"]

    if summary["actual"] > budget:
        over = summary["actual"] - budget
        warnings.append(("error", f"Over budget: you have spent {fmt(over)} more than the budget."))
    elif budget > 0 and summary["used_pct"] >= 85:
        warnings.append(("warning", f"Close to the limit: {summary['used_pct']:.0f}% of the budget is used."))

    if summary["planned"] > budget:
        over = summary["planned"] - budget
        warnings.append(("warning", f"The plan itself is {fmt(over)} above the budget. Trim an estimate or raise the budget."))

    for name, row in categories.iterrows():
        if row["Planned"] > 0 and row["Actual"] > row["Planned"]:
            warnings.append(("warning", f"{name} is {fmt(row['Actual'] - row['Planned'])} over its estimate."))
        elif row["Planned"] == 0 and row["Actual"] > 0:
            warnings.append(("warning", f"{name} has spending but no estimate."))

    if not warnings:
        warnings.append(("success", "On track: spending is within the budget and every estimate."))
    return warnings
