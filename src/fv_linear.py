"""Fair-value step 1: simple baselines vs. an interpretable ridge regression on log price.

Run:  .venv\\Scripts\\python.exe src\\fv_linear.py
Writes reports/fv_linear_results.csv, reports/fv_linear_coefficients.csv,
       reports/figures/fv_linear_pred_vs_actual.png, data/processed/fv_oof_linear.parquet
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from fv_common import (FACE_STATS, FIGURES, RESULTS, ROOT, SNAPSHOT_DATE, cv_folds, global_mean_baseline,
                       group_mean_baseline, load_snapshot, metrics, oof_predict, playstyle_columns)


def add_linear_columns(df):
    """Goalkeepers' six face stats are goalkeeping stats (diving, handling, ...).
    A linear model needs them as separate columns, so split each stat by is_gk."""
    df = df.copy()
    for s in FACE_STATS:
        df[f"{s}_out"] = df[s].where(df["is_gk"] == 0, 0)   # outfield value, 0 for keepers
        df[f"{s}_gk"] = df[s].where(df["is_gk"] == 1, 0)    # keeper value, 0 for outfielders
    return df


def ridge_model(ps_cols):
    stat_cols = [f"{s}_{k}" for s in FACE_STATS for k in ("out", "gk")]
    numeric = stat_cols + ["skill_moves", "weak_foot", "card_age_days", "n_playstyles",
                           "n_playstyles_plus", "stats_missing", "is_gk"] + ps_cols
    # Rating as categories: lets the model learn its own price curve per rating point
    categorical = ["rating", "position", "card_type", "card_family", "league", "nation"]

    pre = ColumnTransformer([
        # Median fill (learned on the training fold only) for the 321 cards without face stats
        ("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), numeric),
        # Rare categories (<20 cards in the training fold) are pooled into one "infrequent" column
        ("cat", OneHotEncoder(min_frequency=20, handle_unknown="infrequent_if_exist"), categorical),
    ])
    # RidgeCV picks the penalty strength by internal cross-validation on the training fold
    return make_pipeline(pre, RidgeCV(alphas=np.logspace(-4, 3, 29)))


def main():
    df = add_linear_columns(load_snapshot())
    ps_cols = playstyle_columns(df)
    folds = cv_folds(df)
    y = df["log_price"].to_numpy()
    print(f"Snapshot {SNAPSHOT_DATE}: {len(df):,} cards, {len(folds)} folds grouped by card")

    def ridge_fit_predict(train, test):
        model = ridge_model(ps_cols).fit(train, train["log_price"])
        return model.predict(test)

    preds = {
        "Baseline: overall mean": oof_predict(df, folds, global_mean_baseline),
        "Baseline: mean by rating": oof_predict(df, folds, group_mean_baseline(["rating"])),
        "Baseline: mean by rating x family": oof_predict(df, folds, group_mean_baseline(["rating", "card_family"])),
        "Ridge regression": oof_predict(df, folds, ridge_fit_predict),
    }
    results = pd.DataFrame({name: metrics(y, p) for name, p in preds.items()}).T
    print("\nOut-of-fold results (log price)")
    print(results.round(3).to_string())
    results.to_csv(RESULTS / "fv_linear_results.csv")

    # Coefficients from a fit on all cards (for interpretation only, not for scoring)
    model = ridge_model(ps_cols).fit(df, y)
    names = model[0].get_feature_names_out()
    coefs = pd.Series(model[-1].coef_, index=names)
    coefs.to_csv(RESULTS / "fv_linear_coefficients.csv", header=["coef"])
    print(f"\nChosen ridge penalty (alpha): {model[-1].alpha_:.3g}")
    show = coefs[~coefs.index.str.startswith(("cat__rating", "cat__nation", "cat__league"))]
    print("\nLargest non-rating effects (standardized numeric / one-hot; log points):")
    print(show.reindex(show.abs().sort_values(ascending=False).index).head(15).round(3).to_string())

    # Save out-of-fold predictions for the underpriced-card check later
    out = df[["card_id", "price_date", "log_price", "target_ret_7d"]].copy()
    out["pred_ridge"] = preds["Ridge regression"]
    out.to_parquet(ROOT / "data" / "processed" / "fv_oof_linear.parquet", index=False)

    # Chart: predicted vs. actual price
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharex=True, sharey=True)
    for ax, name in zip(axes, ["Baseline: mean by rating x family", "Ridge regression"]):
        r = results.loc[name]
        ax.scatter(np.exp(y), np.exp(preds[name]), s=3, alpha=0.25)
        lims = [np.exp(y).min(), np.exp(y).max()]
        ax.plot(lims, lims, color="black", lw=1)
        ax.set(xscale="log", yscale="log", xlabel="Actual price (coins)",
               title=f"{name}\nR² {r.R2:.2f}, median error {r.median_abs_pct_err:.0f}%")
    axes[0].set_ylabel("Predicted fair value (coins)")
    fig.suptitle(f"Card fair value, out-of-fold predictions, {SNAPSHOT_DATE} ({len(df):,} cards)")
    fig.tight_layout()
    fig.savefig(FIGURES / "fv_linear_pred_vs_actual.png", dpi=150)
    print(f"\nSaved chart to {FIGURES / 'fv_linear_pred_vs_actual.png'}")


if __name__ == "__main__":
    main()
