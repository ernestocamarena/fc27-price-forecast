"""Fair-value robustness: re-run the same baselines, ridge and LightGBM on other snapshot days.

Run:  .venv\\Scripts\\python.exe src\\fv_dates.py
Writes reports/fv_dates_results.csv, reports/figures/fv_dates.png

Why: the main model was scored on one day (Nov 28). If the scores hold on very different
days (early market, mid-season, final week), the result is not a fluke of that one day.

Each date is its own independent study: a fresh cross-section of the cards that traded
that day, fresh card-grouped folds, fresh models. Nothing is shared between dates.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fv_common import (FEATURES, FIGURES, RESULTS, SNAPSHOT_DATE, cv_folds, global_mean_baseline,
                       group_mean_baseline, metrics, oof_predict, playstyle_columns)
from fv_lightgbm import feature_columns, fit_lgbm, prepare
from fv_linear import add_linear_columns, ridge_model

# Oct 10: two weeks after launch (market still settling)
# Oct 31: mid-season
# Nov 28: the original snapshot, included as the reference
# Dec 5:  last day on which every card in the data still has a price
DATES = ["2026-10-10", "2026-10-31", SNAPSHOT_DATE, "2026-12-05"]


def evaluate_date(all_days, date):
    """Score every model on one snapshot day. Returns one row per model."""
    snap = all_days[(all_days["price_date"] == date) & (all_days["status"] == "traded")].reset_index(drop=True)
    snap = add_linear_columns(prepare(snap))
    folds = cv_folds(snap)
    y = snap["log_price"].to_numpy()
    ps_cols = playstyle_columns(snap)
    lgbm_cols = feature_columns(snap)

    def ridge_fp(train, test):
        # Ridge's one-hot encoder needs plain strings, not pandas categories
        to_str = lambda d: d.astype({c: str for c in ["position", "card_type", "card_family", "league", "nation"]})
        return ridge_model(ps_cols).fit(to_str(train), train["log_price"]).predict(to_str(test))

    def lgbm_fp(train, test):
        model = fit_lgbm(train, lgbm_cols)
        return model.predict(test[lgbm_cols], num_iteration=model.best_iteration_)

    preds = {
        "Baseline: overall mean": oof_predict(snap, folds, global_mean_baseline),
        "Baseline: mean by rating": oof_predict(snap, folds, group_mean_baseline(["rating"])),
        "Baseline: mean by rating x family": oof_predict(snap, folds, group_mean_baseline(["rating", "card_family"])),
        "Ridge regression": oof_predict(snap, folds, ridge_fp),
        "LightGBM": oof_predict(snap, folds, lgbm_fp),
    }
    rows = []
    for name, p in preds.items():
        rows.append({"date": date, "n_cards": len(snap), "model": name, **metrics(y, p)})
    return pd.DataFrame(rows)


def run(dates, out_name, title, chart="bar"):
    """Score all models on each date, print tables, save a CSV and a chart.
    chart="bar" suits a few dates; chart="line" suits many (one line per model)."""
    all_days = pd.read_parquet(FEATURES)   # read once, slice per date
    results = []
    for d in dates:
        r = evaluate_date(all_days, d)
        print(f"{d}: {r['n_cards'].iloc[0]:,} cards  "
              f"baseline R² {r.loc[r.model == 'Baseline: mean by rating x family', 'R2'].iloc[0]:.3f}  "
              f"LightGBM R² {r.loc[r.model == 'LightGBM', 'R2'].iloc[0]:.3f}")
        results.append(r)
    results = pd.concat(results, ignore_index=True)
    results.to_csv(RESULTS / f"{out_name}.csv", index=False)

    # Wide tables for printing: one row per date, one column per model
    for metric in ["R2", "median_abs_pct_err"]:
        wide = results.pivot(index="date", columns="model", values=metric)
        wide = wide[[c for c in ["Baseline: mean by rating", "Baseline: mean by rating x family",
                                 "Ridge regression", "LightGBM"]]]
        print(f"\n{metric} by date (out-of-fold)")
        print(wide.round(3).to_string())

    # LightGBM's edge over the best baseline, per date
    pivot = results.pivot(index="date", columns="model", values="median_abs_pct_err")
    edge = pivot["Baseline: mean by rating x family"] - pivot["LightGBM"]
    print("\nLightGBM median-error improvement over the best baseline (percentage points):")
    print(edge.round(2).to_string())

    # Chart: median % error per model across dates
    FIGURES.mkdir(parents=True, exist_ok=True)
    show = ["Baseline: mean by rating", "Baseline: mean by rating x family", "Ridge regression", "LightGBM"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    for ax, metric, label in zip(axes, ["R2", "median_abs_pct_err"], ["R² (higher is better)", "Median % price error (lower is better)"]):
        wide = results.pivot(index="date", columns="model", values=metric)[show]
        x = np.arange(len(wide))
        if chart == "line":
            for m in show:
                ax.plot(x, wide[m], marker="o", label=m)
        else:
            width = 0.2
            for i, m in enumerate(show):
                ax.bar(x + (i - 1.5) * width, wide[m], width, label=m)
        ax.set_xticks(x, [d[5:] for d in wide.index] if len(wide) > 6 else wide.index,
                      rotation=45 if len(wide) > 6 else 0)
        ax.set_title(label)
        if metric == "R2":
            ax.set_ylim(0.8, 1.0)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=9, frameon=False)
    fig.suptitle(title)
    fig.tight_layout(rect=(0, 0.07, 1, 1))   # leave room at the bottom for the legend
    fig.savefig(FIGURES / f"{out_name}.png", dpi=150)
    print(f"\nSaved {RESULTS / (out_name + '.csv')} and {FIGURES / (out_name + '.png')}")
    return results


if __name__ == "__main__":
    run(DATES, "fv_dates_results", "Fair-value model on four snapshot days (out-of-fold, card-grouped 5-fold CV)")
