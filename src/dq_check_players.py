"""Data-quality check: players missing face stats, and release date vs first sale. Read-only."""
import sqlite3

import pandas as pd

from db import DB_PATH

conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
players = pd.read_sql_query("SELECT * FROM players", conn)
conn.close()
daily = pd.read_parquet("data/processed/price_daily_clean.parquet")
in_clean = players["card_id"].isin(daily["card_id"])

# 1. Who is missing face stats?
no_stats = players[players["pace"].isna()]
print(f"Cards without face stats: {len(no_stats)} ({in_clean[no_stats.index].sum()} of them are in the clean price data)")
print(no_stats["card_type"].value_counts().head(8).to_string())
print(no_stats[["card_id", "player_name", "rating", "position", "card_type"]].head(5).to_string(index=False))

# 2. Release date vs. first traded day in the clean data
first_sale = daily[daily["status"] == "traded"].groupby("card_id")["price_date"].min().rename("first_sale")
p = players.set_index("card_id").join(first_sale, how="inner")
p["release_date"] = pd.to_datetime(p["release_date"])
p["gap_days"] = (p["first_sale"] - p["release_date"]).dt.days
print("\nFirst sale minus release date (days), cards in clean data:")
print(p["gap_days"].describe().round(1).to_string())
print("\nShare of cards whose first sale is BEFORE their release date:", round((p["gap_days"] < 0).mean(), 3))
print("Of those, by card type:")
print(p[p["gap_days"] < 0]["card_type"].value_counts().head(6).to_string())
print("\nFirst sale is on or after Sep 16 by construction; base cards with release_date in August:")
aug = p[p["release_date"] < "2026-09-16"]
print(f"  {len(aug)} cards, first sale ranges {aug['first_sale'].min().date()} to {aug['first_sale'].max().date()}")
