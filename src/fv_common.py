"""Shared pieces for the fair-value model: snapshot loading, feature lists, CV, metrics, baselines.

Design (see README):
  - One cross-section: every card that traded on SNAPSHOT_DATE, one row per card.
  - Target: log price on that day.
  - Features: card attributes only (no price history), so the model answers
    "what should a card like this cost today?"
  - GroupKFold by card: each card's prediction comes from a model that never saw that card.
    All inputs are known on the snapshot day, so there is no look-ahead.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parent.parent
FEATURES = ROOT / "data" / "processed" / "features_daily.parquet"
FIGURES = ROOT / "reports" / "figures"
RESULTS = ROOT / "reports"

SNAPSHOT_DATE = "2026-11-28"   # latest day where every card still has 7 days of future prices
N_FOLDS = 5
SEED = 27

FACE_STATS = ["pace", "shooting", "passing", "dribbling", "defending", "physical"]


def load_snapshot(date=SNAPSHOT_DATE):
    """Rows for every card that traded on `date`."""
    df = pd.read_parquet(FEATURES)
    snap = df[(df["price_date"] == date) & (df["status"] == "traded")].reset_index(drop=True)
    return snap


def playstyle_columns(df):
    return sorted(c for c in df.columns if c.startswith("ps_"))


def cv_folds(df):
    """5 folds grouped by card. Each card is one row here, but grouping keeps this safe
    if we later stack several snapshot days."""
    gkf = GroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    return list(gkf.split(df, groups=df["card_id"]))


def metrics(y_true, y_pred):
    """R² and errors on the log scale, plus the median absolute % price error."""
    err = y_pred - y_true
    ss_res = np.sum(err ** 2)
    ss_tot = np.sum((y_true - y_true.mean()) ** 2)
    return {
        "R2": 1 - ss_res / ss_tot,
        "MAE_log": np.mean(np.abs(err)),
        "RMSE_log": np.sqrt(np.mean(err ** 2)),
        "median_abs_pct_err": 100 * np.median(np.abs(np.exp(err) - 1)),
    }


def oof_predict(df, folds, fit_predict):
    """Out-of-fold predictions: fit on 4 folds, predict the 5th, for every fold."""
    pred = np.full(len(df), np.nan)
    for train_idx, test_idx in folds:
        pred[test_idx] = fit_predict(df.iloc[train_idx], df.iloc[test_idx])
    return pred


def group_mean_baseline(keys):
    """Baseline: predict the training-fold mean log price of the card's group.
    Groups unseen in training fall back to the overall training mean."""
    def fit_predict(train, test):
        means = train.groupby(keys)["log_price"].mean().rename("pred")
        out = test[keys].merge(means, left_on=keys, right_index=True, how="left")["pred"]
        return out.fillna(train["log_price"].mean()).to_numpy()
    return fit_predict


def global_mean_baseline(train, test):
    return np.full(len(test), train["log_price"].mean())
