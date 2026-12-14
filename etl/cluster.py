"""Assign customer segments with standardized K-Means features."""

from __future__ import annotations

import os

# Avoid excessive OpenMP threading on small datasets and Windows environments.
os.environ.setdefault("OMP_NUM_THREADS", "1")

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine


def build_engine() -> Engine:
    """Create a PostgreSQL engine from environment variables."""
    required = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            "Missing database environment variables: "
            + ", ".join(missing)
            + ". Set POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, "
              "and optionally POSTGRES_HOST/POSTGRES_PORT."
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


def assign_segments(engine: Engine, n_clusters: int = 4, random_state: int = 42) -> int:
    frame = pd.read_sql(
        "SELECT customer_id, annual_income, spending_score FROM fact_customers",
        engine,
    )
    if frame.empty:
        raise ValueError("fact_customers is empty. Load customer records first.")
    if len(frame) < n_clusters:
        raise ValueError(
            f"Need at least {n_clusters} customers to create {n_clusters} clusters."
        )
    if frame[["annual_income", "spending_score"]].isna().any().any():
        raise ValueError("Clustering features contain null values.")

    model = make_pipeline(
        StandardScaler(),
        KMeans(n_clusters=n_clusters, random_state=random_state, n_init=10),
    )
    frame["segment"] = model.fit_predict(
        frame[["annual_income", "spending_score"]]
    ).astype("int64")

    with engine.begin() as connection:
        frame[["customer_id", "segment"]].to_sql(
            "tmp_customer_segments",
            connection,
            if_exists="replace",
            index=False,
        )
        connection.execute(
            text(
                """
                UPDATE fact_customers AS target
                SET segment = source.segment
                FROM tmp_customer_segments AS source
                WHERE target.customer_id = source.customer_id
                """
            )
        )
        connection.execute(text("DROP TABLE tmp_customer_segments"))

    return len(frame)


def main() -> None:
    engine = build_engine()
    try:
        rows = assign_segments(engine)
        print(f"Updated segment labels for {rows:,} customers.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
