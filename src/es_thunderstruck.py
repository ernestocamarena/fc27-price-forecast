"""Thunderstruck head-to-head: FC 27 (Nov 20, 2026) vs FC 26, using FUTBIN's promo_effects table.

Run:  .venv\\Scripts\\python.exe src\\es_thunderstruck.py
Writes reports/es_thunderstruck_paths.csv, reports/es_thunderstruck_summary.csv,
       reports/figures/es_thunderstruck.png

Steps
  1. Our own FC 27 path: daily-tier cards already trading on day -1 (Nov 19), split into the same
     two groups as FUTBIN ("Icons & Heroes", "Older promo cards"). Effect on day k =
     % price change from day -1, FUTBIN's convention. Days -7 to +20 (Nov 13 - Dec 10).
  2. Validation: compare our path with FUTBIN's stored FC 27 Thunderstruck row. FUTBIN does not
     publish its card list or averaging method, so both the mean (winsorized 1%/99%) and the
     median % change are checked, and the closer one is used. "Older promo cards" leaves out
     Team of the Week in-forms: with them included the gap to FUTBIN was 26.8 pts, without 7.9.
  3. FC 26 vs FC 27: FUTBIN gives FC 26 only as one averaged path (no card-level data), so a full
     test is not possible. Instead: 95% bootstrap CI of our FC 27 value (resampling cards), and
     whether the FC 26 value falls outside it, on days +1, +3, +7, +14, +20.
  Note: Thunderstruck week 2 (day +7) and PL Barclaysmen (day +14) fall inside the window, so
  later days mix several promos; the same is true of any FC 26 path this long.
"""
import sqlite3

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from db import DB_PATH
from fv_common import FEATURES, FIGURES, RESULTS, SEED

DAY0 = pd.Timestamp("2026-11-20")
FIRST, LAST = -7, 20
GROUPS = {"Icons & Heroes": ["icon", "hero"], "Older promo cards": ["promo"]}   # TOTW left out
KEY_DAYS = [1, 3, 7, 14, 20]
N_BOOT = 2000


def load_futbin():
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)   # read-only
    pe = pd.read_sql("SELECT card_group, day_offset, effect_pct FROM promo_effects "
                     "WHERE promo_key = 'thunderstruck'", con)
    con.close()
    pe["group"] = pe["card_group"].str.replace(r" \(FC 2[67]\)", "", regex=True)
    pe["game"] = pe["card_group"].str.extract(r"(FC 2[67])")[0]
    return pe


def our_card_changes():
    """Per card and day: % change vs day -1, for daily-tier special cards trading on day -1."""
    df = pd.read_parquet(FEATURES, columns=["card_id", "price_date", "status", "avg_price", "card_family"])
    df = df[(df["status"] == "traded") & (df["card_family"] != "base")]
    df["day"] = (df["price_date"] - DAY0).dt.days
    df = df[df["day"].between(FIRST, LAST)]
    ref = df[df["day"] == -1].set_index("card_id")["avg_price"]
    df = df[df["card_id"].isin(ref.index)].copy()
    df["pct"] = 100 * (df["avg_price"] / df["card_id"].map(ref) - 1)
    df["group"] = None
    for g, fams in GROUPS.items():
        df.loc[df["card_family"].isin(fams), "group"] = g
    return df.dropna(subset=["group"])


def winsor_mean(x):
    lo, hi = x.quantile([0.01, 0.99])
    return x.clip(lo, hi).mean()


def main():
    rng = np.random.default_rng(SEED)
    futbin = load_futbin()
    cards = our_card_changes()
    print("Cards trading on Nov 19 (day -1):", cards[cards.day == -1].groupby("group")["card_id"].nunique().to_dict())

    ours = (cards.groupby(["group", "day"])["pct"]
            .agg(ours_mean=winsor_mean, ours_median="median", n_cards="size").reset_index())
    fb = futbin.pivot_table(index=["group", "day_offset"], columns="game", values="effect_pct").reset_index()
    fb = fb.rename(columns={"day_offset": "day", "FC 26": "futbin_fc26", "FC 27": "futbin_fc27"})
    paths = fb.merge(ours, on=["group", "day"], how="outer").sort_values(["group", "day"])
    paths.to_csv(RESULTS / "es_thunderstruck_paths.csv", index=False)

    # Step 2: validation against FUTBIN's own FC 27 numbers
    print("\nValidation: our FC 27 path vs FUTBIN's stored FC 27 path, days -7 to +20")
    total_gap = {"ours_mean": 0.0, "ours_median": 0.0}
    both = paths.dropna(subset=["futbin_fc27", "ours_mean"])
    for g, sub in both.groupby("group"):
        for col in total_gap:
            mad = (sub[col] - sub["futbin_fc27"]).abs().mean()
            r = np.corrcoef(sub[col], sub["futbin_fc27"])[0, 1]
            print(f"  {g:18s} {col:12s} correlation {r:.3f}, mean absolute gap {mad:.1f} pts")
            total_gap[col] += mad
    stat = min(total_gap, key=total_gap.get)   # the one closer to FUTBIN across both groups
    print(f"  Closer match overall: {stat}; used below")
    agg = winsor_mean if stat == "ours_mean" else np.median

    # Step 3: FC 26 vs FC 27 on key days, with a bootstrap CI over cards
    rows = []
    for g in GROUPS:
        for d in KEY_DAYS:
            x = cards[(cards.group == g) & (cards.day == d)]["pct"]
            draws = [agg(pd.Series(rng.choice(x.to_numpy(), len(x)))) for _ in range(N_BOOT)]
            lo, hi = np.percentile(draws, [2.5, 97.5])
            p = paths[(paths.group == g) & (paths.day == d)].iloc[0]
            rows.append({"group": g, "day": d, "n_cards": len(x), "fc27_ours": agg(x), "ci95_low": lo, "ci95_high": hi,
                         "fc27_futbin": p.futbin_fc27, "fc26_futbin": p.futbin_fc26,
                         "fc26_outside_fc27_ci": bool(p.futbin_fc26 < lo or p.futbin_fc26 > hi)})
    summary = pd.DataFrame(rows)
    summary.to_csv(RESULTS / "es_thunderstruck_summary.csv", index=False)
    print("\nThunderstruck: % change since day -1. FC 27 (ours, 95% CI) vs FUTBIN FC 27 and FC 26")
    print(summary.round(1).to_string(index=False))

    # Chart: one panel per group
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    for ax, g in zip(axes, GROUPS):
        s = paths[paths.group == g]
        ax.plot(s.day, s.futbin_fc26, color="grey", lw=2, label="FC 26 (FUTBIN)")
        ax.plot(s.day, s.futbin_fc27, color="tab:orange", lw=2, ls="--", label="FC 27 (FUTBIN)")
        ax.plot(s.day, s[stat], color="tab:blue", lw=2, label=f"FC 27 (this project, {stat.split('_')[1]})")
        k = summary[summary.group == g]
        ax.errorbar(k.day, k.fc27_ours, yerr=[k.fc27_ours - k.ci95_low, k.ci95_high - k.fc27_ours],
                    fmt="none", ecolor="tab:blue", capsize=3)
        for d, lab in [(0, "TS wk 1"), (7, "TS wk 2"), (14, "PL Barclaysmen")]:
            ax.axvline(d, color="black", ls=":", lw=0.8)
            ax.text(d + 0.3, 0.97, lab, fontsize=8, va="top", transform=ax.get_xaxis_transform())
        ax.axhline(0, color="black", lw=0.8)
        ax.set(title=g, xlabel="Days since Thunderstruck release (day 0 = Nov 20, 2026 / FC 26 equivalent)")
    axes[0].set_ylabel("Price change since the day before release (%)")
    axes[0].legend(loc="lower left")
    fig.suptitle("Thunderstruck, FC 27 vs FC 26: existing special cards after the promo drops")
    fig.tight_layout()
    fig.savefig(FIGURES / "es_thunderstruck.png", dpi=150)
    print(f"\nSaved results to {RESULTS} and chart to {FIGURES}")


if __name__ == "__main__":
    main()
