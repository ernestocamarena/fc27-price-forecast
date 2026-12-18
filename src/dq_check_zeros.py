"""Data-quality check: where do the zero prices in price_daily sit? Read-only.

A 0 on FUTBIN's daily graph means no recorded price that day. We sort every card into:
  never traded  - all its days are 0
  leading zeros - 0s before its first real price (card not on the market yet)
  middle zeros  - 0s between two real prices
  trailing zeros- 0s after its last real price ("extinct": no longer listed)
"""
import sqlite3

import pandas as pd

from db import DB_PATH

conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
daily = pd.read_sql_query(
    "SELECT card_id, price_date, avg_price FROM price_daily ORDER BY card_id, price_date", conn)
players = pd.read_sql_query("SELECT card_id, rating, card_type, release_date FROM players", conn)
conn.close()

daily["traded"] = daily["avg_price"] > 0
# Position of each day inside its card's series, and of the first/last traded day
daily["pos"] = daily.groupby("card_id").cumcount()
traded_pos = daily[daily["traded"]].groupby("card_id")["pos"].agg(first_traded="min", last_traded="max")
daily = daily.merge(traded_pos, on="card_id", how="left")


def zero_kind(row):
    if pd.isna(row.first_traded):
        return "never traded"
    if row.pos < row.first_traded:
        return "leading"
    if row.pos > row.last_traded:
        return "trailing"
    return "middle"


zeros = daily[~daily["traded"]].copy()
zeros["kind"] = [zero_kind(r) for r in zeros.itertuples()]

print("Zero-price rows by kind")
print(zeros.groupby("kind").agg(rows=("card_id", "size"), cards=("card_id", "nunique")).to_string())

# Card-level summary
per_card = daily.groupby("card_id").agg(days=("pos", "size"), traded_days=("traded", "sum"),
                                        first_traded=("first_traded", "first"),
                                        last_traded=("last_traded", "first"))
per_card["never_traded"] = per_card["traded_days"] == 0
per_card["extinct"] = (~per_card["never_traded"]) & (per_card["last_traded"] < per_card["days"] - 1)
per_card = per_card.merge(players, left_index=True, right_on="card_id")

print("\nCards: never traded / extinct (trailing zeros) / trading at the end")
print(f"  total cards with daily rows: {len(per_card)}")
print(f"  never traded:                {per_card['never_traded'].sum()}")
print(f"  extinct (ends in zeros):     {per_card['extinct'].sum()}")
print(f"  trading on its last day:     {(~per_card['never_traded'] & ~per_card['extinct']).sum()}")

print("\nNever-traded cards by card type (top 10)")
print(per_card[per_card["never_traded"]]["card_type"].value_counts().head(10).to_string())

print("\nExtinct cards: how many trailing zero days (distribution)")
ext = per_card[per_card["extinct"]]
print((ext["days"] - 1 - ext["last_traded"]).describe().round(1).to_string())

print("\nMiddle zeros: rows per card (only cards that have any)")
mid = zeros[zeros["kind"] == "middle"].groupby("card_id").size()
print(mid.describe().round(1).to_string())

print("\nSample: 5 cards with middle zeros, showing the days around one zero")
sample_ids = mid.sort_values().index[:5]
for cid in sample_ids:
    s = daily[daily["card_id"] == cid].reset_index(drop=True)
    z = s.index[(~s["traded"]) & (s["pos"] > s["first_traded"]) & (s["pos"] < s["last_traded"])][0]
    print(f"  card {cid}: " + ", ".join(f"{d[5:]}={p}" for d, p in
                                        zip(s.loc[z - 2:z + 2, 'price_date'], s.loc[z - 2:z + 2, 'avg_price'])))
