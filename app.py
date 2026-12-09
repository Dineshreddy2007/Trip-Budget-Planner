"""Trip Budget Planner: Streamlit interface.

Run with:  streamlit run app.py
"""

import pandas as pd
import streamlit as st

import planner as tp

st.set_page_config(page_title="Trip Budget Planner", page_icon="🧳", layout="wide")

SYMBOLS = {
    "INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "SGD": "S$",
    "THB": "฿", "AUD": "A$", "CAD": "C$", "CHF": "CHF ", "MYR": "RM ",
    "IDR": "Rp ", "CNY": "CN¥", "KRW": "₩",
}


def group_digits(n: int, code: str) -> str:
    """Thousands grouping; Indian lakh style for INR."""
    s = str(abs(n))
    if code == "INR" and len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    else:
        s = f"{abs(n):,}"
    return ("-" if n < 0 else "") + s


def money(value: float, code: str) -> str:
    return f"{SYMBOLS.get(code, code + ' ')}{group_digits(int(round(value)), code)}"


@st.cache_data(ttl=3600, show_spinner="Fetching exchange rates...")
def get_rates() -> tp.Rates:
    return tp.fetch_rates()


def load_sample() -> None:
    """Button callback: restore the example trip, including the sidebar setup."""
    st.session_state["trip_name"] = "Goa getaway"
    st.session_state["home"] = "INR"
    st.session_state["budget"] = 50000.0
    st.session_state["travelers"] = 4
    st.session_state["days"] = 3
    st.session_state["items"] = tp.sample_items("INR")
    st.session_state["is_sample"] = True
    st.session_state.pop("items_editor", None)


def clear_items() -> None:
    """Button callback: empty the table so the user can enter their own trip."""
    st.session_state["items"] = pd.DataFrame(columns=tp.ITEM_COLUMNS)
    st.session_state["is_sample"] = False
    st.session_state.pop("items_editor", None)


# ---------- Sidebar: trip setup ----------
with st.sidebar:
    st.header("Trip setup")
    trip_name = st.text_input("Trip name", "Goa getaway", key="trip_name")
    home = st.selectbox("Your currency", tp.CURRENCIES, index=0, key="home")
    budget = st.number_input(f"Total budget ({home})", min_value=0.0, value=50000.0, step=1000.0, key="budget")
    travelers = st.number_input("Travelers", min_value=1, value=4, step=1, key="travelers")
    days = st.number_input("Days", min_value=1, value=3, step=1, key="days")

    st.divider()
    st.subheader("Trip abroad?")
    trip_cur = st.selectbox("Destination currency", tp.CURRENCIES, index=tp.CURRENCIES.index("USD"))
    if st.button("Refresh exchange rates"):
        get_rates.clear()
        st.rerun()

rates = get_rates()

# ---------- Header ----------
st.title("🧳 Trip Budget Planner")
st.caption(f"{trip_name or 'My trip'} · {int(travelers)} travelers · {int(days)} days")

if "items" not in st.session_state:
    st.session_state["items"] = tp.sample_items(home)
    st.session_state["is_sample"] = True

tab_plan, tab_dash, tab_fx = st.tabs(["📝 Plan & track", "📊 Dashboard", "💱 Currency"])

# ---------- Tab 1: plan and log ----------
with tab_plan:
    st.markdown(
        "Add each cost with an **estimate** before the trip and fill in the **actual** amount as you spend. "
        "Each row can use its own currency; everything is converted to "
        f"**{home}** for the totals."
    )
    col_a, col_b, col_c = st.columns([3, 1, 1])
    if st.session_state.get("is_sample"):
        col_a.info("These rows are example data. Edit them, or clear the table to start your own trip.")
    else:
        col_a.caption("Enter your own items below, or load the example trip to see how the app works.")
    col_b.button("Load sample data", on_click=load_sample, use_container_width=True)
    col_c.button("Clear table", on_click=clear_items, use_container_width=True)

    edited = st.data_editor(
        st.session_state["items"],
        key="items_editor",
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        column_config={
            "Category": st.column_config.SelectboxColumn("Category", options=tp.CATEGORIES, default="Other", required=True),
            "Item": st.column_config.TextColumn("Item", max_chars=80),
            "Planned": st.column_config.NumberColumn("Planned (estimate)", min_value=0.0, step=100.0, default=0.0, format="%.2f"),
            "Actual": st.column_config.NumberColumn("Actual (spent)", min_value=0.0, step=100.0, default=0.0, format="%.2f"),
            "Currency": st.column_config.SelectboxColumn("Currency", options=tp.CURRENCIES, default=home, required=True),
        },
    )

items = tp.clean_items(edited, home)
items_home = tp.with_home_amounts(items, home, rates)
summary = tp.summarize(items_home, budget, int(travelers), int(days))
cats = tp.category_table(items_home)

with tab_plan:
    c1, c2, c3 = st.columns(3)
    c1.metric("Planned total", money(summary["planned"], home))
    c2.metric("Spent so far", money(summary["actual"], home))
    c3.metric("Left of budget", money(summary["remaining"], home))
    st.download_button(
        "Download as CSV",
        data=items_home.to_csv(index=False).encode("utf-8"),
        file_name="trip-budget.csv",
        mime="text/csv",
    )

# ---------- Tab 2: dashboard ----------
with tab_dash:
    for level, message in tp.build_warnings(summary, cats, lambda v: money(v, home)):
        getattr(st, level)(message)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Budget", money(summary["budget"], home))
    m2.metric("Planned", money(summary["planned"], home), f"{summary['planned_pct']:.0f}% of budget", delta_color="off")
    m3.metric("Spent", money(summary["actual"], home), f"{summary['used_pct']:.0f}% of budget", delta_color="off")
    m4.metric(
        "Remaining",
        money(summary["remaining"], home),
        "over budget" if summary["remaining"] < 0 else "still available",
        delta_color="inverse" if summary["remaining"] < 0 else "normal",
    )
    st.progress(min(summary["used_pct"] / 100, 1.0), text=f"{summary['used_pct']:.0f}% of the budget used")

    st.subheader("Planned vs actual by category")
    if items_home.empty:
        st.write("Add some items in the Plan & track tab to see the chart.")
    else:
        st.bar_chart(cats[["Planned", "Actual"]], y_label=f"Amount ({home})")
        view = cats.copy()
        for col in view.columns:
            view[col] = view[col].map(lambda v: money(v, home))
        st.dataframe(view, use_container_width=True)

    st.subheader("Per-person share")
    p1, p2, p3, p4 = st.columns(4)
    p1.metric("Planned per person", money(summary["planned_per_person"], home))
    p2.metric("Spent per person", money(summary["actual_per_person"], home))
    p3.metric("Spent per day", money(summary["actual_per_day"], home))
    p4.metric("Can still spend per day", money(summary["left_per_day"], home))
    st.caption(
        f"Everyone's equal share of the budget is {money(summary['budget'] / int(travelers), home)}. "
        f"Each person has {money(summary['left_per_person'], home)} left."
    )

    if trip_cur != home:
        try:
            st.info(
                f"In {trip_cur}: budget ≈ {money(tp.convert(summary['budget'], home, trip_cur, rates), trip_cur)}, "
                f"spent ≈ {money(tp.convert(summary['actual'], home, trip_cur, rates), trip_cur)}."
            )
        except KeyError:
            st.warning("No exchange rate available for that currency pair.")

# ---------- Tab 3: currency ----------
with tab_fx:
    st.subheader("Currency converter")
    if rates.live:
        st.success(f"Live rates from {rates.source}" + (f" ({rates.as_of})" if rates.as_of else ""))
    else:
        st.warning(
            "Could not reach a currency API, so approximate built-in rates are being used. "
            "Check your connection and press Refresh exchange rates in the sidebar."
        )
        if rates.errors:
            with st.expander("What went wrong"):
                for err in rates.errors:
                    st.code(err)

    f1, f2, f3 = st.columns(3)
    amount = f1.number_input("Amount", min_value=0.0, value=1000.0, step=100.0)
    cur_from = f2.selectbox("From", tp.CURRENCIES, index=tp.CURRENCIES.index(home), key="fx_from")
    cur_to = f3.selectbox("To", tp.CURRENCIES, index=tp.CURRENCIES.index(trip_cur), key="fx_to")
    result = tp.convert(amount, cur_from, cur_to, rates)
    st.metric(f"{money(amount, cur_from)} equals", money(result, cur_to))
    one = tp.convert(1, cur_to, cur_from, rates)
    st.caption(f"1 {cur_to} = {one:,.4f} {cur_from}")
