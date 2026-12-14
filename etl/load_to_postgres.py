"""Load the cleaned customer CSV into the PostgreSQL star schema."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import pandas as pd
from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "processed" / "customers_cleaned.csv"
AGE_BINS = [0, 20, 30, 40, 50, 121]
AGE_LABELS = ["<20", "20-29", "30-39", "40-49", "50+"]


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


def load_customers(input_path: Path, engine: Engine) -> int:
    if not input_path.is_file():
        raise FileNotFoundError(
            f"Cleaned CSV not found: {input_path}. Run etl/clean_customers.py first."
        )

    frame = pd.read_csv(input_path)
    required_columns = {
        "CustomerID", "Gender", "Age", "Annual_Income", "Spending_Score"
    }
    missing = required_columns.difference(frame.columns)
    if missing:
        raise ValueError(f"Cleaned CSV is missing columns: {sorted(missing)}")

    frame["Age_Label"] = pd.cut(
        frame["Age"],
        bins=AGE_BINS,
        labels=AGE_LABELS,
        right=False,
        include_lowest=True,
    )
    if frame["Age_Label"].isna().any():
        raise ValueError("Age values fall outside the configured age bands.")

    with engine.begin() as connection:
        # Create sql/01_star_schema.sql before running this loader.
        genders = (
            frame["Gender"].dropna().astype(str).str.strip().drop_duplicates().tolist()
        )
        connection.execute(
            text(
                "INSERT INTO dim_genders (gender) VALUES (:gender) "
                "ON CONFLICT (gender) DO NOTHING"
            ),
            [{"gender": gender} for gender in genders],
        )

        ages = [
            {"age_min": low, "age_max": high, "age_label": label}
            for low, high, label in zip(AGE_BINS[:-1], AGE_BINS[1:], AGE_LABELS)
        ]
        connection.execute(
            text(
                "INSERT INTO dim_age_ranges (age_min, age_max, age_label) "
                "VALUES (:age_min, :age_max, :age_label) "
                "ON CONFLICT (age_label) DO NOTHING"
            ),
            ages,
        )

        gender_dim = pd.read_sql(
            text("SELECT gender, gender_id FROM dim_genders"), connection
        )
        age_dim = pd.read_sql(
            text("SELECT age_label, age_range_id FROM dim_age_ranges"), connection
        )

        fact = frame.merge(
            gender_dim, left_on="Gender", right_on="gender", how="left"
        ).merge(
            age_dim, left_on="Age_Label", right_on="age_label", how="left"
        )
        if fact[["gender_id", "age_range_id"]].isna().any().any():
            raise ValueError("Unable to map one or more source rows to dimensions.")

        fact = fact[
            [
                "CustomerID",
                "gender_id",
                "age_range_id",
                "Age",
                "Annual_Income",
                "Spending_Score",
            ]
        ].copy()
        fact.columns = [
            "customer_id",
            "gender_id",
            "age_range_id",
            "age",
            "annual_income",
            "spending_score",
        ]
        for column in ("customer_id", "gender_id", "age_range_id", "age"):
            fact[column] = fact[column].astype("int64")

        staging_table = "stg_customer_facts"
        fact.to_sql(staging_table, connection, if_exists="replace", index=False)
        connection.execute(
            text(
                """
                INSERT INTO fact_customers (
                    customer_id, gender_id, age_range_id, age,
                    annual_income, spending_score
                )
                SELECT
                    customer_id, gender_id, age_range_id, age,
                    annual_income, spending_score
                FROM stg_customer_facts
                ON CONFLICT (customer_id) DO UPDATE SET
                    gender_id = EXCLUDED.gender_id,
                    age_range_id = EXCLUDED.age_range_id,
                    age = EXCLUDED.age,
                    annual_income = EXCLUDED.annual_income,
                    spending_score = EXCLUDED.spending_score
                """
            )
        )
        connection.execute(text("DROP TABLE stg_customer_facts"))

    return len(fact)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    args = parser.parse_args()

    engine = build_engine()
    try:
        rows = load_customers(args.input, engine)
        print(f"Loaded or updated {rows:,} customer records.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
