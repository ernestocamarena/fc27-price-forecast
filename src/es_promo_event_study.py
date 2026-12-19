"""Promo shock event study: how do prices move around the 10 big Friday promo drops (Oct 2 - Dec 4)?

Run:  .venv\\Scripts\\python.exe src\\es_promo_event_study.py
Writes reports/es_paths.csv, reports/es_did_by_day.csv, reports/es_did_by_event.csv,
       reports/figures/es_paths.png, reports/figures/es_did.png

Design (each choice agreed before running)
  - Cards: the daily tier (rated 82+ or any special card): unbroken prices to Dec 10 and the
    cards that new promo cards actually compete with.
  - Events: the 10 Friday promo drops from Oct 2 to Dec 4. Launch (Sep 25) is left out: no clean
    "before" period. Day 0 = the Friday of the drop.
  - Window: day -3 (Tuesday) to day +3 (Monday). A promo drops every Friday, so this is the
    widest window where no day belongs to two events. Reference price = day -4 (Monday).
  - Return: log(price on day k) - log(price on day -4), per card, in percentage points.
    Only cards that traded on day -4 (so brand-new cards are excluded). Returns are winsorized
    at the 1st/99th percentile of each event-day so a handful of extreme cards cannot dominate.
  - Groups: affected = "Icons & Heroes" and "Older promo cards" (event promo cards; Team of the
    Week in-forms are left out); comparison = base gold cards rated 82+. Same split as FUTBIN's
    promo_effects table. Leaving TOTW out was chosen because it reproduces FUTBIN's FC 27
    Thunderstruck numbers far better (average gap 7.9 vs 26.8 pts; see es_thunderstruck.py).
  - Difference-in-differences (per event, per day): affected-group mean return minus
    comparison-group mean return. Because every Friday has a promo there is no "quiet" week,
    so the comparison group plays the role of the normal market.
  - Uncertainty: cards in the same week move together, so the unit of resampling is the event.
    95% CI from a bootstrap over the 10 events (2,000 draws); t-test across events at day +3.
    These are event studies and hypothesis tests, not A/B tests: nothing was randomized.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from fv_common import FEATURES, FIGURES, RESULTS, SEED

EVENTS = {   # Friday of the drop: headline promo(s) that week
    "2026-10-02": "Destined for Glory wk 2",
    "2026-10-09": "Future Stars",
    "2026-10-16": "Future Stars wk 2",
    "2026-10-23": "Ultimate Scream",
    "2026-10-30": "Ultimate Scream wk 2",
    "2026-11-06": "Road to the Knockouts",
    "2026-11-13": "Hall of FUT Unleashed",
    "2026-11-20": "Thunderstruck",
    "2026-11-27": "Thunderstruck wk 2",
    "2026-12-04": "PL Barclaysmen",
}
REF_DAY, FIRST_DAY, LAST_DAY = -4, -3, 3
GROUPS = ["Icons & Heroes", "Older promo cards", "Base gold 82+ (comparison)"]
AFFECTED = GROUPS[:2]
CONTROL = GROUPS[2]
N_BOOT = 2000


def card_group(df):
    return np.select([df["card_family"].isin(["icon", "hero"]),
                      df["card_family"] == "promo",          # TOTW in-forms fall to "other"
                      (df["card_family"] == "base") & (df["rating"] >= 82)],
                     GROUPS, default="other")


def event_returns(prices, day0):
    """Long table: card, group, day, return vs day -4 (pct points), for one event."""
    day0 = pd.Timestamp(day0)
    ref = prices[prices["price_date"] == day0 + pd.Timedelta(days=REF_DAY)].set_index("card_id")["log_price"]
    win = prices[(prices["price_date"] >= day0 + pd.Timedelta(days=FIRST_DAY)) &
                 (prices["price_date"] <= day0 + pd.Timedelta(days=LAST_DAY))].copy()
    win = win[win["card_id"].isin(ref.index)]                     # traded on the reference day
    win["day"] = (win["price_date"] - day0).dt.days
    win["ret"] = 100 * (win["log_price"] - win["card_id"].map(ref))
    lo = win.groupby("day")["ret"].transform(lambda x: x.quantile(0.01))
    hi = win.groupby("day")["ret"].transform(lambda x: x.quantile(0.99))
    win["ret"] = win["ret"].clip(lo, hi)
    return win[["card_id", "group", "day", "ret"]]


def boot_ci(per_event, rng):
    """95% CI of the mean across events, resampling events."""
    x = per_event.to_numpy()
    draws = [rng.choice(x, len(x)).mean() for _ in range(N_BOOT)]
    return np.percentile(draws, [2.5, 97.5])


def main():
    rng = np.random.default_rng(SEED)
    df = pd.read_parquet(FEATURES, columns=["card_id", "price_date", "status", "log_price", "rating", "card_family"])
    df = df[(df["status"] == "traded") & ((df["rating"] >= 82) | (df["card_family"] != "base"))]
    df["group"] = card_group(df)
    df = df[df["group"] != "other"]
    print(f"Daily-tier cards in the study: {df['card_id'].nunique():,}")

    # Group mean return per event and day
    paths = []
    for day0, name in EVENTS.items():
        r = event_returns(df, day0)
        g = r.groupby(["group", "day"])["ret"].agg(mean_ret_pct="mean", n_cards="size").reset_index()
        g.insert(0, "event", name)
        g.insert(0, "event_date", day0)
        paths.append(g)
    paths = pd.concat(paths, ignore_index=True)
    paths.to_csv(RESULTS / "es_paths.csv", index=False)

    n = paths[paths.day == 0].pivot(index="event", columns="group", values="n_cards")
    print("\nCards per group on day 0 (each event):")
    print(n.reindex(EVENTS.values())[GROUPS].to_string())

    # Difference-in-differences per event and day: affected minus comparison
    wide = paths.pivot_table(index=["event_date", "event", "day"], columns="group", values="mean_ret_pct").reset_index()
    did_rows, by_day = [], []
    for grp in AFFECTED:
        wide[f"did_{grp}"] = wide[grp] - wide[CONTROL]
        for day, sub in wide.groupby("day"):
            for col, label in [(grp, f"{grp}: raw"), (CONTROL, f"{CONTROL}: raw"), (f"did_{grp}", f"{grp}: DiD")]:
                lo, hi = boot_ci(sub[col], rng)
                by_day.append({"series": label, "day": day, "mean_pct": sub[col].mean(), "ci95_low": lo, "ci95_high": hi})
        at3 = wide[wide.day == LAST_DAY][["event_date", "event", f"did_{grp}"]].rename(columns={f"did_{grp}": "did_day3_pct"})
        pre = wide[wide.day == -1][["event_date", f"did_{grp}"]].rename(columns={f"did_{grp}": "did_day_minus1_pct"})
        did_rows.append(at3.merge(pre, on="event_date").assign(group=grp))
    by_day = pd.DataFrame(by_day).drop_duplicates(["series", "day"])
    by_day.to_csv(RESULTS / "es_did_by_day.csv", index=False)
    by_event = pd.concat(did_rows, ignore_index=True)
    by_event.to_csv(RESULTS / "es_did_by_event.csv", index=False)

    print("\nAverage return since Monday (day -4), pct points, mean of 10 events [95% CI over events]:")
    show = by_day.copy()
    show["value"] = show.apply(lambda r: f"{r.mean_pct:+.1f} [{r.ci95_low:+.1f}, {r.ci95_high:+.1f}]", axis=1)
    print(show.pivot(index="day", columns="series", values="value").to_string())

    print("\nHypothesis tests across the 10 events (H0: no difference vs the comparison group)")
    for grp in AFFECTED:
        e = by_event[by_event.group == grp]
        for col, label in [("did_day_minus1_pct", "by Thursday (day -1)"), ("did_day3_pct", "by Monday after (day +3)")]:
            t = stats.ttest_1samp(e[col], 0)
            print(f"  {grp:18s} {label:26s} mean {e[col].mean():+6.2f} pts, "
                  f"{(e[col] < 0).sum()}/10 events negative, t = {t.statistic:+.2f}, p = {t.pvalue:.3f}")
    print("\nPer-event DiD at day +3 (pct points):")
    print(by_event.pivot(index="event", columns="group", values="did_day3_pct")
          .reindex(EVENTS.values()).round(1).to_string())

    # Chart 1: raw average paths for the three groups
    FIGURES.mkdir(parents=True, exist_ok=True)
    days = np.arange(FIRST_DAY, LAST_DAY + 1)
    fig, ax = plt.subplots(figsize=(8, 5))
    for grp in GROUPS:
        s = by_day[by_day.series == f"{grp}: raw"].set_index("day").reindex(days)
        ax.plot(days, s.mean_pct, marker="o", label=grp)
        ax.fill_between(days, s.ci95_low, s.ci95_high, alpha=0.15)
    ax.axvline(0, color="grey", ls="--", lw=1)
    ax.axhline(0, color="black", lw=0.8)
    ax.set(xticks=days, xticklabels=["Tue\n-3", "Wed\n-2", "Thu\n-1", "Fri\n0 (drop)", "Sat\n+1", "Sun\n+2", "Mon\n+3"],
           ylabel="Price change since Monday before (%, log points)",
           title="Prices around 10 Friday promo drops (Oct 2 - Dec 4, 2026)\nmean of events, 95% CI over events")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "es_paths.png", dpi=150)

    # Chart 2: difference-in-differences
    fig, ax = plt.subplots(figsize=(8, 5))
    for grp in AFFECTED:
        s = by_day[by_day.series == f"{grp}: DiD"].set_index("day").reindex(days)
        ax.plot(days, s.mean_pct, marker="o", label=f"{grp} minus base gold 82+")
        ax.fill_between(days, s.ci95_low, s.ci95_high, alpha=0.15)
    ax.axvline(0, color="grey", ls="--", lw=1)
    ax.axhline(0, color="black", lw=0.8)
    ax.set(xticks=days, xticklabels=["Tue\n-3", "Wed\n-2", "Thu\n-1", "Fri\n0 (drop)", "Sat\n+1", "Sun\n+2", "Mon\n+3"],
           ylabel="Extra price change vs comparison group (pct points)",
           title="Difference-in-differences: promo-exposed cards vs base gold 82+\nmean of 10 events, 95% CI over events")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "es_did.png", dpi=150)
    print(f"\nSaved results to {RESULTS} and charts to {FIGURES}")


if __name__ == "__main__":
    main()
