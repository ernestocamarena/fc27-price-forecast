"""Does adding the card's club improve the LightGBM fair-value model? One controlled test.

Run:  .venv\\Scripts\\python.exe src\\fv_club_test.py
Writes reports/fv_club_test.csv

Design
  - Same snapshot (Nov 28), same 5 card-grouped folds, same LightGBM settings as fv_lightgbm.py.
    The only difference between the two models is the extra `club` column.
  - Club has ~700 values and about half have fewer than 20 cards, so it could just add noise.
    LightGBM handles it as a native category (rare clubs get pooled/smoothed by default).
  - Paired comparison: for every card, the change in absolute log error (with club minus without).
    Negative = club helped. 95% bootstrap CI on the mean change (2,000 draws over cards).
  - Decision rule (set before running): keep club only if the out-of-fold score improves;
    the CI shows whether any improvement is bigger than noise. Reported either way.
"""
import numpy as np
import pandas as pd

from fv_common import RESULTS, SEED, SNAPSHOT_DATE, cv_folds, load_snapshot, metrics, oof_predict
from fv_lightgbm import feature_columns, fit_lgbm, prepare

N_BOOT = 2000


def lgbm_oof(df, folds, cols):
    def fp(train, test):
        model = fit_lgbm(train, cols)
        return model.predict(test[cols], num_iteration=model.best_iteration_)
    return oof_predict(df, folds, fp)


def paired_ci(delta, rng):
    draws = [rng.choice(delta, len(delta)).mean() for _ in range(N_BOOT)]
    return delta.mean(), *np.percentile(draws, [2.5, 97.5])


def main():
    rng = np.random.default_rng(SEED)
    df = prepare(load_snapshot())
    df["club"] = df["club"].astype("category")
    folds = cv_folds(df)
    y = df["log_price"].to_numpy()

    base_cols = feature_columns(df)
    club_cols = base_cols + ["club"]
    print(f"Snapshot {SNAPSHOT_DATE}: {len(df):,} cards, {df['club'].nunique()} clubs")

    pred_without = lgbm_oof(df, folds, base_cols)
    pred_with = lgbm_oof(df, folds, club_cols)

    rows = []
    for label, mask in [("All cards", np.ones(len(df), bool)), ("Rated 82+", (df["rating"] >= 82).to_numpy())]:
        m0, m1 = metrics(y[mask], pred_without[mask]), metrics(y[mask], pred_with[mask])
        delta = np.abs(pred_with[mask] - y[mask]) - np.abs(pred_without[mask] - y[mask])
        mean, lo, hi = paired_ci(delta, rng)
        rows.append({"cards": label, "n_cards": int(mask.sum()),
                     "R2_without_club": m0["R2"], "R2_with_club": m1["R2"],
                     "median_pct_err_without": m0["median_abs_pct_err"], "median_pct_err_with": m1["median_abs_pct_err"],
                     "MAE_log_without": m0["MAE_log"], "MAE_log_with": m1["MAE_log"],
                     "mean_change_abs_err": mean, "ci95_low": lo, "ci95_high": hi,
                     "share_cards_improved": float((delta < 0).mean())})
    res = pd.DataFrame(rows)
    res.to_csv(RESULTS / "fv_club_test.csv", index=False)
    print("\nLightGBM with vs without club (out-of-fold). Negative change = club helped.")
    print(res.round(4).T.to_string())


if __name__ == "__main__":
    main()
