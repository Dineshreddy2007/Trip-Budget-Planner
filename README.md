# Trip Budget Planner

Python Hackathon project. Friends planning a weekend trip overspend, so this app keeps the plan, the real spending and everyone's share in one place.

## Features

- Plan items (travel, stay, food, activities, shopping, other) with estimates
- Log actual spending next to each estimate
- Per-person share of planned and actual cost, plus per-day numbers
- Over-budget warnings: total budget, the plan itself, and each category
- Planned vs actual chart by category
- Level up: live currency conversion for trips abroad. Each row can use its own currency, and totals convert to your home currency. Rates come from the Frankfurter API, then open.er-api.com, then built-in approximate rates if you are offline. No API key is needed.

The app opens with an example trip. Use **Load sample data** on the Plan & track tab to bring it back at any time.

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501.

## Files

| File | What it does |
| --- | --- |
| `app.py` | Streamlit interface: sidebar setup, editable table, dashboard, converter |
| `planner.py` | Logic: rate fetching, conversion, summaries, warnings (no Streamlit needed) |
| `sample_data.csv` | The example Goa trip as plain data |
| `test_planner.py` | Tests for the logic. Run with `python -m pytest` or `python test_planner.py` |

## Ideas to extend

- Track who paid each expense and show who owes whom
- Save and load trips as JSON
- Set a budget per category
