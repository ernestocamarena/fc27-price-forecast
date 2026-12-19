"""Are the PlayStyle premiums stable? Re-run fv_playstyle_premium.py on every Thursday.

Run:  .venv\\Scripts\\python.exe src\\fv_playstyle_thursdays.py
Writes reports/fv_playstyle_thursdays_weekly.csv, reports/fv_playstyle_thursdays_summary.csv
       and reports/figures/fv_playstyle_thursdays.png

Design
  - The 10 Thursdays Oct 1 to Dec 3 used in fv_thursdays.py. No future prices are needed, so Dec 3 stays.
  - Each Thursday: exactly the same regression, controls, bootstrap and Holm correction as the
    Nov 28 test (fv_playstyle_premium.estimate), on that day's traded 82+ cards.
  - Stability rule, set before running: a premium is "stable" if its 95% CI is above zero
    in at least 8 of the 10 Thursdays.
  - Caveat: the weeks share most of their cards, so they are not 10 independent samples.
    This checks that a result doesn't hinge on one day's prices; it doesn't multiply the evidence by 10.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fv_common import FEATURES, FIGURES, RESULTS, SEED
from fv_playstyle_premium import estimate

THURSDAYS = [d.strftime("%Y-%m-%d") for d in pd.date_range("2026-10-01", "2026-12-03", freq="W-THU")]
STABLE_WEEKS = 8


def summarize(weekly):
    g = weekly.groupby(["playstyle", "tier"])
    s = g.agg(weeks_reported=("date", "nunique"),
              median_cards=("n_cards", "median"),
              median_premium_pct=("premium_pct", "median"),
              min_premium_pct=("premium_pct", "min"),
              max_premium_pct=("premium_pct", "max"),
              weeks_ci_above_0=("ci95_low_pct", lambda x: int((x > 0).sum())),
              weeks_ci_below_0=("ci95_high_pct", lambda x: int((x < 0).sum())),
              weeks_holm_sig=("p_holm", lambda x: int((x < 0.05).sum()))).reset_index()
    s["stable_premium"] = s["weeks_ci_above_0"] >= STABLE_WEEKS
    return s.sort_values(["tier", "median_premium_pct"], ascending=[True, False]).reset_index(drop=True)


def chart(s):
    """Median weekly premium with the min-max range over the 10 Thursdays.
    Rows: every PlayStyle+ plus any regular PlayStyle with CI above 0 in 5+ weeks."""
    show = s[(s["tier"] == "plus") | (s["weeks_ci_above_0"] >= 5)].copy()
    show["label"] = show["playstyle"] + np.where(show["tier"] == "plus", "+", " (regular)")
    show = show.sort_values("median_premium_pct")
    fig, ax = plt.subplots(figsize=(8.5, 0.4 * len(show) + 1.8))
    y = np.arange(len(show))
    for yi, r in zip(y, show.itertuples()):
        color = "C1" if r.tier == "plus" else "C0"
        ax.plot([r.min_premium_pct, r.max_premium_pct], [yi, yi], color=color, lw=2, alpha=0.5)
        ax.plot(r.median_premium_pct, yi, "o", color=color, ms=7,
                mfc=color if r.stable_premium else "white", mew=1.8)
        ax.annotate(f"{r.weeks_ci_above_0}/{r.weeks_reported}", (r.max_premium_pct, yi),
                    xytext=(6, 0), textcoords="offset points", va="center", fontsize=8.5)
    ax.axvline(0, color="black", lw=0.8)
    lo, hi = show["min_premium_pct"].min(), show["max_premium_pct"].max()
    ax.set_xlim(min(lo, 0) - 10, hi + 0.12 * (hi - min(lo, 0)))   # room for the week counts
    ax.set_yticks(y, show["label"])
    ax.set_xlabel("Premium vs. not having the PlayStyle (%), 82+ cards, other things equal")
    ax.set_title("PlayStyle premium on 10 Thursdays (Oct 1 to Dec 3): median dot, line = weekly min to max\n"
                 f"Number = weeks with 95% CI above 0. Filled dot = stable ({STABLE_WEEKS}+ of 10 weeks)",
                 fontsize=9.5)
    ax.plot([], [], "o", color="C1", label="PlayStyle+")
    ax.plot([], [], "o", color="C0", label="Regular PlayStyle")
    ax.legend(loc="lower right", fontsize=9)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES / "fv_playstyle_thursdays.png", dpi=150)


def main():
    rng = np.random.default_rng(SEED)
    all_days = pd.read_parquet(FEATURES)   # read once, slice per Thursday
    weeks = []
    for d in THURSDAYS:
        snap = all_days[(all_days["price_date"] == d) & (all_days["status"] == "traded")].reset_index(drop=True)
        print(f"{d}: ", end="")
        res = estimate(snap, rng, verbose=True)
        weeks.append(res.assign(date=d))
    weekly = pd.concat(weeks, ignore_index=True)
    weekly.to_csv(RESULTS / "fv_playstyle_thursdays_weekly.csv", index=False)

    s = summarize(weekly)
    s.to_csv(RESULTS / "fv_playstyle_thursdays_summary.csv", index=False)
    chart(s)

    cols = ["playstyle", "weeks_reported", "median_cards", "median_premium_pct", "min_premium_pct",
            "max_premium_pct", "weeks_ci_above_0", "weeks_ci_below_0", "weeks_holm_sig", "stable_premium"]
    for tier in ["plus", "regular"]:
        print(f"\n--- {tier} ---")
        print(s[s["tier"] == tier][cols].round(1).to_string(index=False))


if __name__ == "__main__":
    main()
