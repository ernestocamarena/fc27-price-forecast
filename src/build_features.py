"""Build the card-day features table: data/processed/features_daily.parquet.

One row per card per day in the frozen price data (price_daily_clean.parquet).
Reads fc27.db read-only for card attributes, PlayStyles and events.

Feature groups
  price    - SQL window functions (queries/features_price_windows.sql) + 7-day volatility
  market   - whole-market daily return, lagged one day (known before today's price)
  card     - rating, position, face stats, skill moves, weak foot, card type, league, nation
  playstyle- one column per PlayStyle (0 none, 1 regular, 2 plus) and counts
  time     - card age, day of week, days since launch / last release / last Rivals reset

Leakage rule: every feature uses only information from the same day or earlier.
Columns named target_* look into the future and must never be used as features.
"""
import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from db import DB_PATH

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
WINDOW_SQL = ROOT / "queries" / "features_price_windows.sql"

MARKET_OPEN = pd.Timestamp("2026-09-16")   # first day with any sale in the data
LAUNCH = pd.Timestamp("2026-09-25")        # FC 27 worldwide launch
BASE_TYPES = ["Gold Non Rare", "Silver Non Rare", "Bronze Non Rare"]
RELEASE_EVENTS = ["promo_wave", "promo_drop", "totw"]   # events that add new cards to packs


def read_db(sql):
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    df = pd.read_sql_query(sql, conn)
    conn.close()
    return df


def price_features(daily):
    """Run the window-function SQL on an in-memory SQLite copy of the clean daily prices."""
    daily = daily[["card_id", "price_date", "avg_price"]].copy()
    daily["log_price"] = np.log(daily["avg_price"])          # NaN stays NaN (no-sales / extinct days)
    daily["price_date"] = daily["price_date"].dt.strftime("%Y-%m-%d")

    mem = sqlite3.connect(":memory:")
    daily[["card_id", "price_date", "log_price"]].to_sql("daily", mem, index=False)
    feats = pd.read_sql_query(WINDOW_SQL.read_text(encoding="utf-8"), mem)
    mem.close()

    feats["price_date"] = pd.to_datetime(feats["price_date"])
    # 7-day volatility of daily returns (SQLite has no standard deviation function)
    feats["vol_7d"] = (feats.groupby("card_id")["ret_1d"]
                       .transform(lambda s: s.rolling(7, min_periods=3).std()))
    return feats


def market_features(feats, daily):
    """Trimmed-mean daily return of a fixed set of cards, lagged one day.

    Fixed set = cards observed through Dec 10, so the index is not distorted by
    weekly-slice cards dropping out on Dec 5-9.
    Trimmed mean, not median: about a third of cheap base cards don't move on a given
    day, which pins the median at exactly 0 on 50 of 85 days. Clipping each day's returns
    at the 5th/95th percentile keeps outliers from dominating the mean.
    """
    def trimmed_mean(s):
        return s.clip(s.quantile(0.05), s.quantile(0.95)).mean()

    panel_ids = daily.loc[daily["series_end"] == daily["series_end"].max(), "card_id"].unique()
    mkt = (feats[feats["card_id"].isin(panel_ids)]
           .groupby("price_date")["ret_1d"].apply(trimmed_mean).rename("market_ret_1d").to_frame())
    mkt["market_ret_7d"] = mkt["market_ret_1d"].rolling(7, min_periods=7).sum()
    # Shift by one day: on day t we only use the market move up to t-1
    out = mkt.shift(1).add_suffix("_lag1").reset_index()
    return out, len(panel_ids)


def card_features():
    """Static card attributes plus PlayStyles."""
    p = read_db("SELECT * FROM players")
    p["is_gk"] = (p["position"] == "GK").astype(int)
    p["stats_missing"] = p["pace"].isna().astype(int)
    p["is_base"] = p["card_type"].isin(BASE_TYPES).astype(int)
    p["card_family"] = np.select(
        [p["card_type"].isin(BASE_TYPES),
         p["card_type"].str.contains("Icon"),
         p["card_type"].str.contains("Hero"),
         p["card_type"] == "Team of the Week"],
        ["base", "icon", "hero", "totw"], default="promo")
    p["release_date"] = pd.to_datetime(p["release_date"])
    # FUTBIN lists base cards in August, but nothing could be bought before the market opened
    p["available_from"] = p["release_date"].clip(lower=MARKET_OPEN)

    # PlayStyles: one column per PlayStyle, 0 = none, 1 = regular, 2 = plus
    ps = read_db("SELECT card_id, playstyle, tier FROM player_playstyles")
    ps["level"] = ps["tier"].map({"silver": 1, "gold": 2})
    ps["col"] = "ps_" + ps["playstyle"].map(lambda s: re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_"))
    wide = ps.pivot(index="card_id", columns="col", values="level")
    all_cols = ["ps_" + re.sub(r"[^a-z0-9]+", "_", n.lower()).strip("_")
                for n in read_db("SELECT name FROM playstyles")["name"]]
    wide = wide.reindex(columns=sorted(all_cols)).fillna(0).astype(int)
    wide["n_playstyles"] = (wide > 0).sum(axis=1)
    wide["n_playstyles_plus"] = (wide == 2).sum(axis=1)

    p = p.merge(wide, left_on="card_id", right_index=True, how="left")
    ps_cols = list(wide.columns)
    p[ps_cols] = p[ps_cols].fillna(0).astype(int)        # cards with no PlayStyles at all
    return p.drop(columns=["player_name", "release_date"])


def time_features(dates):
    """Per-date calendar and event features. Events dated on day t count as known on day t."""
    ev = read_db("SELECT event_date, event_type, card_count FROM events WHERE status = 'released'")
    ev["event_date"] = pd.to_datetime(ev["event_date"])
    cal = pd.DataFrame({"price_date": pd.Series(sorted(dates))})

    def days_since(event_dates):
        ev_sorted = pd.DataFrame({"last_event": sorted(event_dates)})
        m = pd.merge_asof(cal, ev_sorted, left_on="price_date", right_on="last_event")
        return (m["price_date"] - m["last_event"]).dt.days

    releases = ev[ev["event_type"].isin(RELEASE_EVENTS)]
    cal["days_since_release_event"] = days_since(releases["event_date"])
    cal["days_since_promo_wave"] = days_since(ev.loc[ev["event_type"] == "promo_wave", "event_date"])
    cal["days_since_rivals_reset"] = days_since(ev.loc[ev["event_type"] == "rivals_reset", "event_date"])

    # New cards released in the last 7 days (today included): a supply signal
    per_day = releases.groupby("event_date")["card_count"].sum()
    per_day = per_day.reindex(pd.date_range(per_day.index.min(), cal["price_date"].max()), fill_value=0)
    cal["cards_released_7d"] = cal["price_date"].map(per_day.rolling(7, min_periods=1).sum()).fillna(0)

    cal["day_of_week"] = cal["price_date"].dt.day_of_week        # Monday = 0
    cal["days_since_launch"] = (cal["price_date"] - LAUNCH).dt.days  # negative = early access
    return cal


def main():
    daily = pd.read_parquet(PROCESSED / "price_daily_clean.parquet")

    feats = price_features(daily)
    market, n_panel = market_features(feats, daily)
    cards = card_features()
    cal = time_features(feats["price_date"].unique())

    df = (feats
          .merge(daily[["card_id", "price_date", "avg_price", "status", "is_extinct", "series_end"]],
                 on=["card_id", "price_date"], how="left")
          .merge(market, on="price_date", how="left")
          .merge(cal, on="price_date", how="left")
          .merge(cards, on="card_id", how="left"))
    df["card_age_days"] = (df["price_date"] - df["available_from"]).dt.days
    df = df.drop(columns="available_from")

    # Put identifiers and targets first so the table is easy to read
    first = ["card_id", "price_date", "status", "avg_price", "log_price",
             "target_ret_1d", "target_ret_3d", "target_ret_7d"]
    df = df[first + [c for c in df.columns if c not in first]]

    out = PROCESSED / "features_daily.parquet"
    df.to_parquet(out, index=False)
    print(f"Wrote {out}")
    print(f"  {len(df):,} rows, {df['card_id'].nunique():,} cards, {df.shape[1]} columns")
    print(f"  market index built from {n_panel:,} cards observed through Dec 10")


if __name__ == "__main__":
    main()
