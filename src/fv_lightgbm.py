"""Fair-value step 2: LightGBM on the same snapshot and the same folds as the ridge model, then SHAP.

Run:  .venv\\Scripts\\python.exe src\\fv_lightgbm.py
Writes reports/fv_lightgbm_results.csv, reports/fv_shap_importance.csv,
       reports/figures/fv_lightgbm_pred_vs_actual.png, reports/figures/fv_shap_summary.png,
       data/processed/fv_oof_lightgbm.parquet

Choices
  - Same 5 card-grouped folds as fv_linear.py, so the numbers are directly comparable.
  - Number of trees picked by early stopping on a slice of each TRAINING fold (grouped by card),
    never on the test fold.
  - Hyperparameters are fixed, sensible defaults (no tuning yet), so this is a lower bound
    on what LightGBM can do.
  - Raw face stats + is_gk: trees can split on is_gk, so no manual GK split is needed.
  - Blank face stats (321 cards) are left blank: LightGBM learns where to send them.
"""
import matplotlib

matplotlib.use("Agg")
import lightgbm as lgb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.model_selection import GroupShuffleSplit

from fv_common import (FACE_STATS, FIGURES, RESULTS, ROOT, SEED, SNAPSHOT_DATE, cv_folds,
                       group_mean_baseline, load_snapshot, metrics, oof_predict, playstyle_columns)

CATEGORICAL = ["position", "card_type", "card_family", "league", "nation"]
PARAMS = dict(objective="regression", learning_rate=0.03, num_leaves=31, min_child_samples=20,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
              n_estimators=5000, random_state=SEED, verbose=-1)


def feature_columns(df):
    return (["rating"] + FACE_STATS + ["skill_moves", "weak_foot", "is_gk", "stats_missing",
            "card_age_days", "n_playstyles", "n_playstyles_plus"] + playstyle_columns(df) + CATEGORICAL)


def prepare(df):
    df = df.copy()
    for c in CATEGORICAL:
        df[c] = df[c].astype("category")
    return df


def fit_lgbm(train, cols):
    """Hold out 15% of the training cards for early stopping, then return the fitted model."""
    inner = GroupShuffleSplit(n_splits=1, test_size=0.15, random_state=SEED)
    fit_idx, val_idx = next(inner.split(train, groups=train["card_id"]))
    fit, val = train.iloc[fit_idx], train.iloc[val_idx]
    model = lgb.LGBMRegressor(**PARAMS)
    model.fit(fit[cols], fit["log_price"], eval_set=[(val[cols], val["log_price"])],
              callbacks=[lgb.early_stopping(100, verbose=False)])
    return model


def main():
    df = prepare(load_snapshot())
    cols = feature_columns(df)
    folds = cv_folds(df)
    y = df["log_price"].to_numpy()
    print(f"Snapshot {SNAPSHOT_DATE}: {len(df):,} cards, {len(cols)} features, {len(folds)} card-grouped folds")

    n_trees = []

    def lgbm_fit_predict(train, test):
        model = fit_lgbm(train, cols)
        n_trees.append(model.best_iteration_)
        return model.predict(test[cols], num_iteration=model.best_iteration_)

    preds = {
        "Baseline: mean by rating x family": oof_predict(df, folds, group_mean_baseline(["rating", "card_family"])),
        "LightGBM": oof_predict(df, folds, lgbm_fit_predict),
    }
    results = pd.DataFrame({name: metrics(y, p) for name, p in preds.items()}).T
    linear = RESULTS / "fv_linear_results.csv"
    if linear.exists():
        results = pd.concat([pd.read_csv(linear, index_col=0).drop(index="Baseline: mean by rating x family"),
                             results])
    print(f"\nTrees chosen by early stopping per fold: {n_trees}")
    print("\nOut-of-fold results (log price), all models")
    print(results.round(3).to_string())
    results.to_csv(RESULTS / "fv_lightgbm_results.csv")

    out = df[["card_id", "price_date", "log_price", "target_ret_7d"]].copy()
    out["pred_lgbm"] = preds["LightGBM"]
    out["pred_baseline"] = preds["Baseline: mean by rating x family"]
    out.to_parquet(ROOT / "data" / "processed" / "fv_oof_lightgbm.parquet", index=False)

    FIGURES.mkdir(parents=True, exist_ok=True)
    r = results.loc["LightGBM"]
    fig, ax = plt.subplots(figsize=(6, 5.5))
    ax.scatter(np.exp(y), np.exp(preds["LightGBM"]), s=3, alpha=0.25)
    lims = [np.exp(y).min(), np.exp(y).max()]
    ax.plot(lims, lims, color="black", lw=1)
    ax.set(xscale="log", yscale="log", xlabel="Actual price (coins)", ylabel="Predicted fair value (coins)",
           title=f"LightGBM fair value, out-of-fold, {SNAPSHOT_DATE}\n"
                 f"R² {r.R2:.3f}, median error {r.median_abs_pct_err:.1f}%")
    fig.tight_layout()
    fig.savefig(FIGURES / "fv_lightgbm_pred_vs_actual.png", dpi=150)

    # SHAP on a model fit to all cards, with the average tree count from the CV folds.
    # For explanation only; the scores above come from the out-of-fold predictions.
    final = lgb.LGBMRegressor(**{**PARAMS, "n_estimators": int(np.mean(n_trees))}).fit(df[cols], y)
    sample = df[cols].sample(n=min(4000, len(df)), random_state=SEED)
    shap_values = shap.TreeExplainer(final).shap_values(sample)
    importance = (pd.Series(np.abs(shap_values).mean(axis=0), index=cols)
                  .sort_values(ascending=False).rename("mean_abs_shap_log_points"))
    importance.to_csv(RESULTS / "fv_shap_importance.csv")
    print("\nTop 15 features by mean |SHAP| (average effect on log price):")
    print(importance.head(15).round(3).to_string())

    plt.figure()
    shap.summary_plot(shap_values, sample, max_display=15, show=False)
    plt.title("What drives a card's fair value (SHAP, log price)")
    plt.tight_layout()
    plt.savefig(FIGURES / "fv_shap_summary.png", dpi=150, bbox_inches="tight")
    print(f"\nSaved charts to {FIGURES}")


if __name__ == "__main__":
    main()
