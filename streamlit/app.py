"""Streamlit interface for exploring the customer segmentation view."""

from __future__ import annotations

import os

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine


st.set_page_config(
    page_title="Customer Segmentation Dashboard",
    page_icon="📊",
    layout="wide",
)

st.title("Customer Segmentation & Clustering")
st.caption(
    "Explore customer groups by annual income and spending score. "
    "The dashboard reads from the PostgreSQL analytical view."
)


@st.cache_resource
def get_engine() -> Engine:
    required = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            "Database configuration is incomplete. Set POSTGRES_USER, "
            "POSTGRES_PASSWORD, and POSTGRES_DB; POSTGRES_HOST and "
            "POSTGRES_PORT are optional."
        )

    url = URL.create(
        "postgresql+psycopg2",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.environ["POSTGRES_DB"],
    )
    return create_engine(url, pool_pre_ping=True)


@st.cache_data(ttl=300)
def load_data() -> pd.DataFrame:
    return pd.read_sql_query(
        """
        SELECT
            customer_id,
            segment,
            annual_income,
            spending_score,
            spending_rank_in_segment,
            spending_percentile_in_segment,
            avg_income_per_segment,
            avg_spending_per_segment,
            income_diff_from_segment_avg,
            spending_diff_from_segment_avg
        FROM vw_customer_segmentation_enriched
        """,
        get_engine(),
    )


try:
    customers = load_data()
except Exception as exc:
    st.error(
        "Could not load the PostgreSQL reporting view. Check the database "
        "environment variables and confirm that the schema, ETL, clustering, "
        "and analytical-view scripts have been run."
    )
    st.exception(exc)
    st.stop()

required_columns = {
    "customer_id", "segment", "annual_income", "spending_score"
}
missing_columns = required_columns.difference(customers.columns)
if missing_columns:
    st.error(f"The reporting view is missing columns: {sorted(missing_columns)}")
    st.stop()

if customers.empty:
    st.info("The reporting view contains no customer rows yet.")
    st.stop()

st.sidebar.header("Filters")
available_segments = sorted(customers["segment"].dropna().unique().tolist())
selected_segments = st.sidebar.multiselect(
    "Customer segments",
    options=available_segments,
    default=available_segments,
)
income_min = float(customers["annual_income"].min())
income_max = float(customers["annual_income"].max())
spend_min = float(customers["spending_score"].min())
spend_max = float(customers["spending_score"].max())

if income_min == income_max:
    income_range = (income_min, income_max)
else:
    income_range = st.sidebar.slider(
        "Annual income (k$)",
        min_value=income_min,
        max_value=income_max,
        value=(income_min, income_max),
    )

if spend_min == spend_max:
    spending_range = (spend_min, spend_max)
else:
    spending_range = st.sidebar.slider(
        "Spending score",
        min_value=spend_min,
        max_value=spend_max,
        value=(spend_min, spend_max),
    )

filtered = customers[
    customers["segment"].isin(selected_segments)
    & customers["annual_income"].between(*income_range)
    & customers["spending_score"].between(*spending_range)
].copy()

total_customers = len(filtered)
avg_income = filtered["annual_income"].mean() if total_customers else 0
avg_spending = filtered["spending_score"].mean() if total_customers else 0

kpi_1, kpi_2, kpi_3 = st.columns(3)
kpi_1.metric("Customers in view", f"{total_customers:,}")
kpi_2.metric("Average annual income", f"{avg_income:,.1f} k$")
kpi_3.metric("Average spending score", f"{avg_spending:,.1f}")

st.subheader("Income vs. spending by segment")
if filtered.empty:
    st.info("No customers match the selected filters.")
else:
    figure = px.scatter(
        filtered,
        x="annual_income",
        y="spending_score",
        color="segment",
        hover_data=["customer_id"],
        title="Customer segments",
        labels={
            "annual_income": "Annual income (k$)",
            "spending_score": "Spending score (1–100)",
            "segment": "Segment",
        },
    )
    st.plotly_chart(figure, use_container_width=True)

st.subheader("Filtered customer records")
st.dataframe(filtered, use_container_width=True, hide_index=True)

st.download_button(
    "Download filtered customers",
    data=filtered.to_csv(index=False).encode("utf-8"),
    file_name="filtered_customers.csv",
    mime="text/csv",
    disabled=filtered.empty,
)
