"""Build the static dashboard (docs/index.html) from the result CSVs in reports/.

Run:  .venv\\Scripts\\python.exe src\\build_dashboard.py
Writes docs/index.html: one self-contained page (Plotly.js from its CDN), ready for GitHub Pages.

Every number on the page is read from reports/*.csv here, so re-running the analyses and then
this script keeps the dashboard in sync. The page layout and chart code live in
src/dashboard_template.html; this script only fills in the data.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
TEMPLATE = ROOT / "src" / "dashboard_template.html"
OUT = ROOT / "docs" / "index.html"

MODELS = {"LightGBM": "LightGBM", "Ridge regression": "Ridge regression",
          "Baseline: mean by rating x family": "Baseline (rating × card family)"}
SIGNALS = {"sig_lgbm": "Below LightGBM fair value", "sig_baseline": "Below baseline fair value",
           "sig_reversal": "Below own 7-day average"}
FEATURE_NAMES = {"card_type": "Card type (promo)", "rating": "Overall rating", "card_family": "Card family",
                 "league": "League", "nation": "Nation", "position": "Position", "card_age_days": "Card age (days)",
                 "skill_moves": "Skill moves", "weak_foot": "Weak foot", "n_playstyles": "Number of PlayStyles",
                 "n_playstyles_plus": "Number of PlayStyles+", "is_gk": "Goalkeeper", "stats_missing": "Stats missing"}


def feature_label(name):
    if name in FEATURE_NAMES:
        return FEATURE_NAMES[name]
    if name.startswith("ps_"):
        return "PlayStyle: " + name[3:].replace("_", " ").title()
    return name.replace("_", " ").capitalize()


def records(df):
    """DataFrame -> list of dicts with plain floats (NaN -> None) for JSON."""
    return json.loads(df.replace({np.nan: None}).to_json(orient="records"))


def main():
    # --- Fair value: weekly accuracy -------------------------------------------------------
    thu = pd.read_csv(REPORTS / "fv_thursdays_results.csv")
    thu = thu[thu["model"].isin(MODELS)].assign(model=lambda d: d["model"].map(MODELS))
    wide = thu.pivot(index="date", columns="model", values="median_abs_pct_err")
    edge = wide["Baseline (rating × card family)"] - wide["LightGBM"]

    lgbm_main = pd.read_csv(REPORTS / "fv_lightgbm_results.csv", index_col=0)
    shap = pd.read_csv(REPORTS / "fv_shap_importance.csv", index_col=0).head(10).reset_index()
    shap.columns = ["feature", "value"]
    shap["feature"] = shap["feature"].map(feature_label)

    # --- Fair value: underpriced cards --------------------------------------------------------
    up = pd.read_csv(REPORTS / "fv_underpriced_thursdays_weekly.csv")
    up = up[["date", "cards", "signal", "diff_pct", "ci95_low_pct", "ci95_high_pct", "n_flagged"]]
    up["signal"] = up["signal"].map(SIGNALS)
    up_sum = pd.read_csv(REPORTS / "fv_underpriced_thursdays_summary.csv")
    up_sum["signal"] = up_sum["signal"].map(SIGNALS)

    # --- Promo event study ----------------------------------------------------------------------
    es_day = pd.read_csv(REPORTS / "es_did_by_day.csv")
    es_evt = pd.read_csv(REPORTS / "es_did_by_event.csv")
    raw3 = es_day[(es_day["day"] == 3) & es_day["series"].str.endswith(": raw")]
    es_tests = {}
    for grp, sub in es_evt.groupby("group"):   # t-test across the 10 events, same as the event-study script
        x = sub["did_day3_pct"]
        es_tests[grp] = {"mean": x.mean(), "n_neg": int((x < 0).sum()), "p": stats.ttest_1samp(x, 0).pvalue,
                         "min": x.min(), "max": x.max()}
    ts = pd.read_csv(REPORTS / "es_thunderstruck_paths.csv")
    ts = ts[["group", "day", "futbin_fc26", "futbin_fc27", "ours_median", "n_cards"]]
    ts_sum = pd.read_csv(REPORTS / "es_thunderstruck_summary.csv")
    ih20 = ts_sum[(ts_sum["group"] == "Icons & Heroes") & (ts_sum["day"] == 20)].iloc[0]

    n_cards_main = int(pd.read_csv(REPORTS / "fv_dates_results.csv").query("date == '2026-11-28'")["n_cards"].iloc[0])

    data = {
        "kpi": {
            "lgbm_err": lgbm_main.loc["LightGBM", "median_abs_pct_err"],
            "base_err": lgbm_main.loc["Baseline: mean by rating x family", "median_abs_pct_err"],
            "lgbm_r2": lgbm_main.loc["LightGBM", "R2"],
            "n_cards": n_cards_main,
            "weeks_won": int((edge > 0).sum()), "weeks": int(len(edge)), "mean_edge": edge.mean(),
            "drop_min": raw3["mean_pct"].max(), "drop_max": raw3["mean_pct"].min(),
            "ts_fc27": ih20["fc27_ours"], "ts_fc26": ih20["fc26_futbin"],
        },
        "models": records(thu[["date", "model", "R2", "median_abs_pct_err", "n_cards"]]),
        "shap": records(shap),
        "under": records(up),
        "under_summary": records(up_sum[["cards", "signal", "weeks", "weeks_positive", "mean_weekly_diff_pct",
                                         "ci95_low_pct", "ci95_high_pct", "t_test_p"]]),
        "es_day": records(es_day),
        "es_event": records(es_evt[["event_date", "event", "group", "did_day3_pct"]]),
        "es_tests": es_tests,
        "ts": records(ts),
        "ts_summary": records(ts_sum[["group", "day", "fc27_ours", "ci95_low", "ci95_high", "fc26_futbin"]]),
    }

    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    k = data["kpi"]
    print(f"Wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KB)")
    print(f"KPIs: LightGBM {k['lgbm_err']:.1f}% vs baseline {k['base_err']:.1f}%; "
          f"won {k['weeks_won']}/{k['weeks']} weeks (+{k['mean_edge']:.1f} pts); "
          f"promo drop {k['drop_min']:.1f} to {k['drop_max']:.1f}%; Thunderstruck {k['ts_fc27']:.1f} vs {k['ts_fc26']:.1f}")


if __name__ == "__main__":
    main()
