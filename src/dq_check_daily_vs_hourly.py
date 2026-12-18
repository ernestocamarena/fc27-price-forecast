"""Data-quality check: does each daily average match the hourly prices of the same day?

Read-only. Answers two questions:
  1. Is price_date labelled correctly? (daily avg should match the mean of the SAME day's
     hourly prices better than the previous day's)
  2. Is each card's final day complete? (it should match its hourly mean as well as earlier days do)
"""
import sqlite3

import pandas as pd

from db import DB_PATH

conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)

# Hourly prices -> one mean per card per UTC day (UK time = UTC in Nov/Dec, no daylight saving)
hourly = pd.read_sql_query(
    """
    SELECT card_id,
           substr(price_hour, 1, 10) AS price_date,   -- the date part of '2026-12-01T13:00:00Z'
           AVG(price)                AS hourly_mean,
           COUNT(*)                  AS n_hours
    FROM price_hourly
    GROUP BY card_id, price_date
    """,
    conn,
)
# Keep only days with all 24 hours, so the hourly mean itself is a full day
hourly = hourly[hourly["n_hours"] == 24]

daily = pd.read_sql_query(
    "SELECT card_id, price_date, avg_price FROM price_daily WHERE price_date >= '2026-11-23'",
    conn,
)
# Each card's final day in price_daily
last_day = pd.read_sql_query(
    "SELECT card_id, MAX(price_date) AS last_date FROM price_daily GROUP BY card_id", conn
)
conn.close()

daily = daily.merge(last_day, on="card_id")
daily["is_final_day"] = daily["price_date"] == daily["last_date"]


def agreement(merged):
    """Share of rows where daily avg is within 5% of the hourly mean, plus median abs % gap."""
    gap = (merged["avg_price"] / merged["hourly_mean"] - 1).abs()
    return pd.Series({"rows": len(merged), "within_5pct": (gap <= 0.05).mean(),
                      "median_abs_gap_pct": 100 * gap.median()})


# Question 1: same-day alignment vs. shifted by one day
same = daily.merge(hourly, on=["card_id", "price_date"])
shifted_hourly = hourly.assign(
    price_date=(pd.to_datetime(hourly["price_date"]) + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d"))
prev = daily.merge(shifted_hourly, on=["card_id", "price_date"])

print("Q1. Label check: daily avg vs hourly mean")
print(pd.DataFrame({"same day": agreement(same),
                    "previous day": agreement(prev)}).round(3).to_string())

# Question 2: final day vs. earlier days, same-day alignment
print("\nQ2. Final day vs earlier days (same-day alignment)")
print(same.groupby("is_final_day").apply(agreement, include_groups=False).round(3).to_string())

# And by calendar date, to see if the agreement drops near the end of the window
print("\nAgreement by date (same-day alignment)")
print(same.groupby("price_date").apply(agreement, include_groups=False).round(3).to_string())
