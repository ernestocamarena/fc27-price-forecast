"""Proof checks for features_daily.parquet. Read-only.

1. Shape, duplicates, and that the row count matches the frozen price data.
2. Missing values per column (only columns that have any).
3. Leakage spot-checks: LAG/LEAD columns recomputed by hand in pandas must match the SQL.
4. Target sanity: targets are missing exactly where the future day is past the card's last day.
5. One sample card, a few days, so the columns can be eyeballed.
"""
import numpy as np
import pandas as pd

df = pd.read_parquet("data/processed/features_daily.parquet")
clean = pd.read_parquet("data/processed/price_daily_clean.parquet")

print(f"1. rows {len(df):,} (clean data {len(clean):,}), cards {df.card_id.nunique():,}, columns {df.shape[1]}")
print(f"   duplicate card-days: {df.duplicated(['card_id', 'price_date']).sum()}")

na = df.isna().sum()
print("\n2. Missing values (columns with any):")
print((na[na > 0] / len(df)).round(3).to_string())

# 3. Recompute lag/lead in pandas and compare to the SQL output
g = df.groupby("card_id")["log_price"]
checks = {
    "log_price_lag1": g.shift(1),
    "target_ret_1d": g.shift(-1) - df["log_price"],
    "target_ret_7d": g.shift(-7) - df["log_price"],
    "ma7_log_price": g.transform(lambda s: s.rolling(7, min_periods=1).mean()),
}
print("\n3. SQL vs pandas recomputation (max absolute difference, NaN positions must match):")
for col, expected in checks.items():
    same_nan = (df[col].isna() == expected.isna()).all()
    diff = np.nanmax(np.abs(df[col] - expected))
    print(f"   {col:16s} max diff {diff:.2e}  NaN positions match: {same_nan}")

# 4. 7-day target must be missing for the last 7 days of every card
last7 = df["price_date"] > df["series_end"] - pd.Timedelta(days=7)
print(f"\n4. target_ret_7d present in a card's last 7 days: {df.loc[last7, 'target_ret_7d'].notna().sum()} (should be 0)")
print(f"   market_ret_1d_lag1 on the first day: {df.loc[df.price_date == df.price_date.min(), 'market_ret_1d_lag1'].unique()} (should be NaN)")

# 5. Sample
cols = ["card_id", "price_date", "avg_price", "ret_1d", "ma7_log_price", "target_ret_1d",
        "market_ret_1d_lag1", "card_age_days", "days_since_release_event", "cards_released_7d",
        "rating", "card_family", "n_playstyles"]
print("\n5. Sample: Haaland (card 1), Dec 1-5")
print(df.loc[(df.card_id == 1) & df.price_date.between("2026-12-01", "2026-12-05"), cols]
      .to_string(index=False, float_format=lambda x: f"{x:.4f}"))
