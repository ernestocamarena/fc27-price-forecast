"""Underpriced-card test repeated on every Thursday, Oct 1 to Nov 26, 2026.

Run:  .venv\\Scripts\\python.exe src\\fv_underpriced_thursdays.py
Writes reports/fv_underpriced_thursdays_weekly.csv, reports/fv_underpriced_thursdays_summary.csv,
       reports/figures/fv_underpriced_thursdays.png

Method (same as fv_underpriced.py, once per Thursday)
  - Fresh out-of-fold LightGBM and baseline fair values for the cards that traded that Thursday
    (card-grouped 5-fold CV, so no card is priced by a model that saw it).
  - In each card group, flag the 10% furthest below fair value and compare their next-7-day
    return with the rest of the group (both minus the group's average), bootstrap 95% CI.
  - Thursday-to-Thursday windows do not overlap, so the 9 weeks are 9 separate repeats.
    Summary per group and signal: weeks with a positive gap, and the mean weekly gap with a
    95% t-interval across weeks (n = 9).

Dates: Dec 3 is left out because its 7-day window ends Dec 10, and most cards' price series
end between Dec 5 and Dec 9, so only ~6,000 cards would have an outcome.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from fv_common import (FEATURES, FIGURES, RESULTS, SEED, cv_folds, group_mean_baseline, oof_predict)
from fv_lightgbm import feature_columns, fit_lgbm, prepare
from fv_underpriced import SIGNALS, evaluate, groups

THURSDAYS = [d.strftime("%Y-%m-%d") for d in pd.date_range("2026-10-01", "2026-11-26", freq="W-THU")]


def snapshot_with_signals(all_days, date):
    """One Thursday's cards with out-of-fold fair values and the three signals."""
    snap = all_days[(all_days["price_date"] == date) & (all_days["status"] == "traded")].reset_index(drop=True)
    snap = prepare(snap)
    folds = cv_folds(snap)
    cols = feature_columns(snap)

    def lgbm_fp(train, test):
        model = fit_lgbm(train, cols)
        return model.predict(test[cols], num_iteration=model.best_iteration_)

    snap["pred_lgbm"] = oof_predict(snap, folds, lgbm_fp)
    snap["pred_baseline"] = oof_predict(snap, folds, group_mean_baseline(["rating", "card_family"]))
    snap["sig_lgbm"] = snap["log_price"] - snap["pred_lgbm"]
    snap["sig_baseline"] = snap["log_price"] - snap["pred_baseline"]
    snap["sig_reversal"] = snap["log_price"] - snap["ma7_log_price"]
    # Outcome must exist: cards whose price series ends within 7 days are dropped
    return snap[snap["target_ret_7d"].notna()].copy()


def main():
    rng = np.random.default_rng(SEED)
    all_days = pd.read_parquet(FEATURES)   # read once, slice per Thursday
    rows = []
    for d in THURSDAYS:
        snap = snapshot_with_signals(all_days, d)
        for label, sub in groups(snap).items():
            for r in evaluate(sub, label, rng):
                rows.append({"date": d, **r})
        print(f"{d}: {len(snap):,} cards with a 7-day outcome")
    weekly = pd.DataFrame(rows)
    weekly.to_csv(RESULTS / "fv_underpriced_thursdays_weekly.csv", index=False)

    # Summary across the 9 weeks
    def summarize(g):
        x = g["diff_pct"].to_numpy()
        half = stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
        return pd.Series({"weeks": len(x), "weeks_positive": int((x > 0).sum()),
                          "weeks_ci_above_0": int((g["ci95_low_pct"] > 0).sum()),
                          "mean_weekly_diff_pct": x.mean(), "ci95_low_pct": x.mean() - half,
                          "ci95_high_pct": x.mean() + half,
                          "t_test_p": stats.ttest_1samp(x, 0).pvalue})

    summary = weekly.groupby(["cards", "signal"], sort=False).apply(summarize, include_groups=False).reset_index()
    summary.to_csv(RESULTS / "fv_underpriced_thursdays_summary.csv", index=False)
    print("\nMost-underpriced 10% minus the rest of its group, 7-day excess return, across 9 Thursdays")
    print(summary.round(3).to_string(index=False))

    print("\nWeekly gap for 82+ cards (percentage points):")
    print(weekly[weekly.cards == "Rated 82+"].pivot(index="date", columns="signal", values="diff_pct")
          .round(2).to_string())

    # Chart: weekly gap with bootstrap CI, one panel per card group
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5), sharex=True)
    x = np.arange(len(THURSDAYS))
    for ax, label in zip(axes.flat, weekly["cards"].unique()):   # same order as groups()
        for i, (sig, name) in enumerate(SIGNALS.items()):
            w = weekly[(weekly.cards == label) & (weekly.signal == sig)].set_index("date").reindex(THURSDAYS)
            ax.errorbar(x + (i - 1) * 0.15, w["diff_pct"],
                        yerr=[w["diff_pct"] - w["ci95_low_pct"], w["ci95_high_pct"] - w["diff_pct"]],
                        fmt="o-", capsize=2, lw=1, label=name)
        s = summary[(summary.cards == label) & (summary.signal == "sig_lgbm")].iloc[0]
        ax.axhline(0, color="black", lw=0.8)
        ax.set_title(f"{label}: LightGBM gap > 0 in {s.weeks_positive:.0f}/9 weeks, "
                     f"mean {s.mean_weekly_diff_pct:+.1f} pts", fontsize=10)
        ax.set_ylabel("Flagged minus rest, 7-day (pts)")
        ax.set_xticks(x, [d[5:] for d in THURSDAYS], rotation=45)
    handles, names = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, names, loc="lower center", ncol=3, frameon=False)
    fig.suptitle("Do the most underpriced 10% beat their group over the next 7 days? Every Thursday, with 95% CIs")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(FIGURES / "fv_underpriced_thursdays.png", dpi=150)
    print(f"\nSaved results and chart to {RESULTS}")


if __name__ == "__main__":
    main()
