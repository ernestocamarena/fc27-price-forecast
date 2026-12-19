"""Do PlayStyles improve the LightGBM fair-value model? With vs without, one controlled test.

Run:  .venv\\Scripts\\python.exe src\\fv_playstyle_test.py
Writes reports/fv_playstyle_test.csv and reports/figures/fv_playstyle_test.png

Design
  - Same snapshot (Nov 28), same 5 card-grouped folds, same LightGBM settings as fv_lightgbm.py.
  - "With" = the full model. "Without" = the same model minus all PlayStyle information:
    the 36 ps_* columns (0 none, 1 regular, 2 plus) and the two counts n_playstyles, n_playstyles_plus.
  - Paired comparison: for every card, the change in absolute log error (without minus with).
    Positive = PlayStyles helped (removing them made the error bigger).
    95% bootstrap CI on the mean change (2,000 draws over cards).
  - Card groups: all cards; 1,000+ coins (cheap cards sit near EA's price floor, where
    PlayStyles can't move the price); rated 82+ (the cards people actually play with).
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fv_common import FIGURES, RESULTS, SEED, SNAPSHOT_DATE, cv_folds, load_snapshot, metrics, oof_predict
from fv_lightgbm import feature_columns, fit_lgbm, prepare

N_BOOT = 2000
PS_COUNTS = ["n_playstyles", "n_playstyles_plus"]


def lgbm_oof(df, folds, cols):
    def fp(train, test):
        model = fit_lgbm(train, cols)
        return model.predict(test[cols], num_iteration=model.best_iteration_)
    return oof_predict(df, folds, fp)


def paired_ci(delta, rng):
    draws = [rng.choice(delta, len(delta)).mean() for _ in range(N_BOOT)]
    return delta.mean(), *np.percentile(draws, [2.5, 97.5])


def chart(res):
    """Mean change in error from removing PlayStyles, with 95% CI, per card group."""
    fig, ax = plt.subplots(figsize=(7, 3.2))
    y = np.arange(len(res))[::-1]
    pct = 100 * res[["mean_change_abs_err", "ci95_low", "ci95_high"]].to_numpy()  # log points x100 ~ %
    ax.errorbar(pct[:, 0], y, xerr=[pct[:, 0] - pct[:, 1], pct[:, 2] - pct[:, 0]],
                fmt="o", ms=8, capsize=4, lw=2)
    for yi, (m, _, hi), n in zip(y, pct, res["n_cards"]):
        ax.annotate(f"{m:+.2f}  (n={n:,})", (hi, yi), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=9)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_yticks(y, res["cards"])
    ax.set_xlabel("Extra error without PlayStyles (log points x100, ~%). Right of 0 = PlayStyles help")
    ax.set_title(f"LightGBM fair value with vs without PlayStyles ({SNAPSHOT_DATE}, out-of-fold)", fontsize=10)
    lo, hi = pct.min(), pct.max()
    ax.set_xlim(min(lo, 0) - 0.3, hi + 0.9)
    fig.tight_layout()
    fig.savefig(FIGURES / "fv_playstyle_test.png", dpi=150)


def main():
    rng = np.random.default_rng(SEED)
    df = prepare(load_snapshot())
    folds = cv_folds(df)
    y = df["log_price"].to_numpy()

    with_cols = feature_columns(df)
    without_cols = [c for c in with_cols if not c.startswith("ps_") and c not in PS_COUNTS]
    print(f"Snapshot {SNAPSHOT_DATE}: {len(df):,} cards. "
          f"Features with PlayStyles: {len(with_cols)}, without: {len(without_cols)} "
          f"(removed {len(with_cols) - len(without_cols)})")

    pred_with = lgbm_oof(df, folds, with_cols)
    pred_without = lgbm_oof(df, folds, without_cols)

    groups = [("All cards", np.ones(len(df), bool)),
              ("1,000+ coins", (df["avg_price"] >= 1000).to_numpy()),
              ("Rated 82+", (df["rating"] >= 82).to_numpy())]
    rows = []
    for label, mask in groups:
        m1, m0 = metrics(y[mask], pred_with[mask]), metrics(y[mask], pred_without[mask])
        delta = np.abs(pred_without[mask] - y[mask]) - np.abs(pred_with[mask] - y[mask])
        mean, lo, hi = paired_ci(delta, rng)
        rows.append({"cards": label, "n_cards": int(mask.sum()),
                     "R2_with_ps": m1["R2"], "R2_without_ps": m0["R2"],
                     "median_pct_err_with": m1["median_abs_pct_err"], "median_pct_err_without": m0["median_abs_pct_err"],
                     "MAE_log_with": m1["MAE_log"], "MAE_log_without": m0["MAE_log"],
                     "mean_change_abs_err": mean, "ci95_low": lo, "ci95_high": hi,
                     "share_cards_helped": float((delta > 0).mean())})
    res = pd.DataFrame(rows)
    res.to_csv(RESULTS / "fv_playstyle_test.csv", index=False)
    chart(res)
    print("\nLightGBM with vs without PlayStyles (out-of-fold). Positive change = PlayStyles helped.")
    print(res.round(4).T.to_string())


if __name__ == "__main__":
    main()
