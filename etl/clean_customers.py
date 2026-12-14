"""Validate and standardize the Mall Customers source CSV."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data" / "raw" / "mall_customers.csv"
DEFAULT_OUTPUT = ROOT / "data" / "processed" / "customers_cleaned.csv"

COLUMN_MAP = {
    "Annual Income (k$)": "Annual_Income",
    "Spending Score (1-100)": "Spending_Score",
    "Annual_Income": "Annual_Income",
    "Spending_Score": "Spending_Score",
}
REQUIRED_COLUMNS = {
    "CustomerID",
    "Gender",
    "Age",
    "Annual_Income",
    "Spending_Score",
}


def clean_customers(input_path: Path, output_path: Path) -> pd.DataFrame:
    """Load, validate, standardize, and save the customer dataset."""
    if not input_path.is_file():
        raise FileNotFoundError(
            f"Input CSV not found: {input_path}. "
            "Download the Mall Customers dataset and place it at data/raw/mall_customers.csv."
        )

    frame = pd.read_csv(input_path).rename(columns=COLUMN_MAP)

    missing = REQUIRED_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(
            "The source CSV is missing required columns: "
            + ", ".join(sorted(missing))
        )

    frame = frame[list(sorted(REQUIRED_COLUMNS))].copy()
    frame["Gender"] = frame["Gender"].astype("string").str.strip()
    for column in ("CustomerID", "Age", "Annual_Income", "Spending_Score"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    if frame[list(REQUIRED_COLUMNS)].isna().any().any():
        missing_counts = frame[list(REQUIRED_COLUMNS)].isna().sum()
        details = missing_counts[missing_counts.gt(0)].to_dict()
        raise ValueError(f"Missing or non-numeric values found: {details}")

    if frame["CustomerID"].duplicated().any():
        duplicated = int(frame["CustomerID"].duplicated().sum())
        raise ValueError(f"CustomerID must be unique; found {duplicated} duplicates.")

    frame["CustomerID"] = frame["CustomerID"].astype("int64")
    frame["Age"] = frame["Age"].astype("int64")
    frame["Annual_Income"] = frame["Annual_Income"].astype("float64")
    frame["Spending_Score"] = frame["Spending_Score"].astype("float64")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output_path, index=False)
    return frame


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    cleaned = clean_customers(args.input, args.output)
    print(f"Saved {len(cleaned):,} validated customer rows to {args.output}")


if __name__ == "__main__":
    main()
