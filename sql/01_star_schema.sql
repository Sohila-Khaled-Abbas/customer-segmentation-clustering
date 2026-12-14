-- Customer segmentation star schema.
-- Run this script before loading data into PostgreSQL.

CREATE TABLE IF NOT EXISTS dim_genders (
    gender_id SERIAL PRIMARY KEY,
    gender TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_age_ranges (
    age_range_id SERIAL PRIMARY KEY,
    age_min INT NOT NULL,
    age_max INT NOT NULL,
    age_label TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS fact_customers (
    customer_id INT PRIMARY KEY,
    gender_id INT NOT NULL REFERENCES dim_genders(gender_id),
    age_range_id INT NOT NULL REFERENCES dim_age_ranges(age_range_id),
    age INT NOT NULL,
    annual_income FLOAT NOT NULL,
    spending_score FLOAT NOT NULL,
    segment INT
);
