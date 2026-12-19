"""Do rarer PlayStyles carry bigger premiums?

Run:  .venv\\Scripts\\python.exe src\\fv_playstyle_rarity.py   (after fv_playstyle_thursdays.py)
Writes reports/fv_playstyle_rarity.csv, reports/fv_playstyle_rarity_weekly.csv
       and reports/figures/fv_playstyle_rarity.png

Design
  - Rarity = share of that Thursday's 82+ cards that have the PlayStyle at that tier
    (e.g. Bruiser+ on ~2% of 82+ cards, regular Technical on ~25%).
  - Premium = the regression premium from fv_playstyle_thursdays.py (other things held equal).
  - One point per PlayStyle-tier pair: median share and median premium over the 10 Thursdays.
    Only pairs reported there (20+ cards that week) are used.
  - Spearman rank correlation, run separately for PlayStyle+ and regular PlayStyles:
    + PlayStyles are both rarer and pricier than regular ones, so pooling the tiers would show
    a "rarity effect" even if rarity didn't matter within a tier.
  - Rule set before running: rarity "matters" in a tier if the correlation is negative
    (rarer = bigger premium) with p < 0.05. Also checked week by week.
  - The correlation can't separate rarity from usefulness: EA may give PlayStyle+ sparingly
    exactly where it is strongest, so a link would still not prove scarcity drives price.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from fv_common import FEATURES, FIGURES, RESULTS
from fv_playstyle_premium import MIN_RATING


def cards_per_week(dates):
    """Number of traded 82+ cards on each Thursday (the denominator of the share)."""
    df = pd.read_parquet(FEATURES, columns=["price_date", "status", "rating"])
    df["price_date"] = df["price_date"].astype(str).str[:10]   # same "YYYY-MM-DD" text as the CSV dates
    df = df[df["price_date"].isin(dates) & (df["status"] == "traded") & (df["rating"] >= MIN_RATING)]
    return df.groupby("price_date").size().rename("n_82plus")


def correlate(points, label):
    rho, p = spearmanr(points["share_pct"], points["premium_pct"])
    return {"scope": label, "n_playstyles": len(points), "spearman_rho": rho, "p_value": p}


def chart(pairs, overall):
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    for tier, color, name in [("regular", "C0", "Regular PlayStyle"), ("plus", "C1", "PlayStyle+")]:
        t = pairs[pairs["tier"] == tier]
        ax.vlines(t["share_pct"], t["min_premium_pct"], t["max_premium_pct"], color=color, alpha=0.25, lw=2)
        ax.scatter(t["share_pct"], t["premium_pct"], s=45, color=color, edgecolor="white", lw=1.5, zorder=3,
                   label=f"{name}: Spearman ρ = {overall.loc[tier, 'spearman_rho']:+.2f} "
                         f"(p = {overall.loc[tier, 'p_value']:.2f}, n = {overall.loc[tier, 'n_playstyles']})")
    # Label the + points only, to keep it readable; nudge the crowded ones apart (offsets in points)
    nudge = {"Rapid": (5, 5, "left"), "Intercept": (-5, 0, "right"), "Anticipate": (22, 10, "left"),
             "Technical": (0, 10, "center"), "Low Driven Shot": (5, -11, "left"), "Finesse Shot": (5, 5, "left")}
    for r in pairs[pairs["tier"] == "plus"].itertuples():
        dx, dy, ha = nudge.get(r.playstyle, (5, 3, "left"))
        leader = dict(arrowstyle="-", color="0.5", lw=0.6) if abs(dx) > 10 else None   # line when far from dot
        ax.annotate(r.playstyle, (r.share_pct, r.premium_pct), xytext=(dx, dy), textcoords="offset points",
                    fontsize=7.5, ha=ha, va="center", arrowprops=leader)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xscale("log")
    ax.set_xticks([1, 2, 3, 5, 10, 20, 30], ["1%", "2%", "3%", "5%", "10%", "20%", "30%"])
    ax.xaxis.set_minor_formatter(plt.NullFormatter())
    ax.set_xlabel(f"Rarity: share of {MIN_RATING}+ cards with the PlayStyle at that tier (log scale, median week)")
    ax.set_ylabel("Premium, other things equal (%, median week)")
    ax.set_title("Do rarer PlayStyles carry bigger premiums? 10 Thursdays, Oct 1 to Dec 3\n"
                 "Dot = median week, line = weekly min to max. Negative ρ = rarer pays more", fontsize=10)
    ax.legend(loc="upper right", fontsize=8.5)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES / "fv_playstyle_rarity.png", dpi=150)


def main():
    weekly = pd.read_csv(RESULTS / "fv_playstyle_thursdays_weekly.csv")
    n82 = cards_per_week(weekly["date"].unique())
    weekly = weekly.join(n82, on="date")
    weekly["share_pct"] = 100 * weekly["n_cards"] / weekly["n_82plus"]
    print("82+ cards per Thursday:", n82.to_dict())

    # One point per PlayStyle-tier: medians over the weeks it was reported
    pairs = (weekly.groupby(["playstyle", "tier"])
             .agg(weeks=("date", "nunique"), share_pct=("share_pct", "median"),
                  premium_pct=("premium_pct", "median"), min_premium_pct=("premium_pct", "min"),
                  max_premium_pct=("premium_pct", "max"))
             .reset_index())

    overall = pd.DataFrame([correlate(pairs[pairs["tier"] == t], t) for t in ["plus", "regular"]]
                           + [correlate(pairs, "both tiers pooled (confounded by tier)")])
    by_week = pd.DataFrame([{**correlate(g, tier), "date": d}
                            for (d, tier), g in weekly.groupby(["date", "tier"])])
    overall.to_csv(RESULTS / "fv_playstyle_rarity.csv", index=False)
    by_week.to_csv(RESULTS / "fv_playstyle_rarity_weekly.csv", index=False)
    chart(pairs, overall.set_index("scope"))

    print("\nSpearman correlation, rarity share vs premium (negative = rarer pays more):")
    print(overall.round(3).to_string(index=False))
    print("\nWeek by week:")
    print(by_week.pivot(index="date", columns="scope", values="spearman_rho").round(2).to_string())
    print("\nPlayStyle+ points (median week):")
    print(pairs[pairs["tier"] == "plus"].sort_values("share_pct")[["playstyle", "share_pct", "premium_pct"]]
          .round(1).to_string(index=False))


if __name__ == "__main__":
    main()
