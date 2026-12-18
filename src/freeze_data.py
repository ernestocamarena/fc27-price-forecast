"""Freeze the price data into clean parquet files. Reads data/fc27.db (read-only).

Scraping stopped on Dec 12, 2026 (FUTBIN 403s), so the dataset is frozen here.
Rules (see the data-quality checks in queries/dq_*.sql and src/dq_check_*.py):

  price_daily_clean.parquet
    - Window: Sep 16, 2026 to each card's last scraped day (Dec 10 at the latest).
      Every card's final day was checked against its 24 hourly prices: all complete, none dropped.
    - Drop never-traded cards (every daily price is 0).
    - Drop leading zeros (days before a card's first sale).
    - Middle zeros (no sales between two real prices) -> avg_price = NaN, status 'no_sales'.
    - Trailing zeros (card stopped trading)          -> avg_price = NaN, status 'extinct'.
      Extinct cards are KEPT and flagged with is_extinct.

  price_hourly_clean.parquet
    - Drop the partial final day (Dec 11, which stops at 13:00 UTC).
    - Keep only cards that survive in the daily file; zero prices -> NaN.
"""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from db import DB_PATH

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "processed"
HOURLY_CUTOFF = "2026-12-11"   # first day of hourly data that is incomplete


def load(sql):
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    df = pd.read_sql_query(sql, conn)
    conn.close()
    return df


def freeze_daily():
    daily = load("SELECT card_id, price_date, avg_price FROM price_daily ORDER BY card_id, price_date")
    raw_rows, raw_cards = len(daily), daily["card_id"].nunique()

    traded = daily["avg_price"] > 0
    # For each row: has this card traded on or before this day / on or after this day?
    seen_before = traded.groupby(daily["card_id"]).cummax()
    seen_after = traded[::-1].groupby(daily["card_id"][::-1]).cummax()[::-1]

    # Never-traded cards and leading zeros both have no sale on or before the day -> drop
    daily = daily[seen_before].copy()
    seen_after = seen_after[seen_before]

    daily["status"] = np.select(
        [daily["avg_price"] > 0, seen_after], ["traded", "no_sales"], default="extinct")
    daily["avg_price"] = daily["avg_price"].where(daily["status"] == "traded").astype("float64")

    daily["price_date"] = pd.to_datetime(daily["price_date"])
    daily["is_extinct"] = daily.groupby("card_id")["status"].transform(lambda s: (s == "extinct").any())
    daily["series_end"] = daily.groupby("card_id")["price_date"].transform("max")

    print("price_daily_clean")
    print(f"  raw:   {raw_rows:,} rows, {raw_cards:,} cards")
    print(f"  clean: {len(daily):,} rows, {daily['card_id'].nunique():,} cards")
    print(f"  dropped never-traded cards: {raw_cards - daily['card_id'].nunique():,}")
    print("  rows by status:", daily["status"].value_counts().to_dict())
    print(f"  extinct cards kept: {daily.loc[daily['is_extinct'], 'card_id'].nunique()}")
    print(f"  window: {daily['price_date'].min().date()} to {daily['price_date'].max().date()}")
    print("  cards by series end:",
          daily.groupby("card_id")["series_end"].first().dt.strftime("%m-%d").value_counts().sort_index().to_dict())
    return daily


def freeze_hourly(keep_cards):
    hourly = load(f"SELECT card_id, price_hour, price FROM price_hourly WHERE price_hour < '{HOURLY_CUTOFF}'")
    hourly = hourly[hourly["card_id"].isin(keep_cards)].copy()
    hourly["price_hour"] = pd.to_datetime(hourly["price_hour"])
    hourly["price"] = hourly["price"].where(hourly["price"] > 0).astype("float64")

    print("\nprice_hourly_clean")
    print(f"  rows: {len(hourly):,}, cards: {hourly['card_id'].nunique():,}, "
          f"zero prices set to NaN: {hourly['price'].isna().sum():,}")
    print(f"  window: {hourly['price_hour'].min()} to {hourly['price_hour'].max()}")
    return hourly


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    daily = freeze_daily()
    hourly = freeze_hourly(set(daily["card_id"]))

    daily.to_parquet(OUT_DIR / "price_daily_clean.parquet", index=False)
    hourly.to_parquet(OUT_DIR / "price_hourly_clean.parquet", index=False)
    print(f"\nWrote both files to {OUT_DIR}")


if __name__ == "__main__":
    main()
