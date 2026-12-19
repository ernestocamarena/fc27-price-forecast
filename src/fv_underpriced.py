"""Fair-value step 3: do cards priced well below fair value actually rise over the next 7 days?

Run:  .venv\\Scripts\\python.exe src\\fv_underpriced.py   (after fv_lightgbm.py)
Writes reports/fv_underpriced_results.csv, reports/fv_underpriced_deciles.csv,
       reports/figures/fv_underpriced_deciles.png

Method
  - Residual = actual log price - out-of-fold fair value. Very negative = "underpriced".
  - Underpriced group = the 10% of cards with the most negative residual on the snapshot day.
  - Outcome = 7-day forward log return, market-adjusted: minus the average 7-day return of all
    cards in the snapshot, so a market-wide move does not count as the signal working.
  - Hypothesis test: is the underpriced group's mean excess return different from everyone
    else's? 95% bootstrap confidence interval (resampling cards, 2,000 draws).
  - Three signals compared on the same cards:
      LightGBM residual, baseline residual (mean by rating x family), and plain short-term
      reversal (today's log price - own 7-day moving average). If LightGBM does no better than
      reversal, the "fair value" signal is mostly "cheap today, bounces back".
  - Run on four card groups:
      all cards; cards worth 1,000+ coins (cheap cards sit near EA's price floor);
      cards rated 82+ (the cards people actually play with); and, as a contrast,
      bronze and silver cards (rated under 75), which may only add noise.
  - Market adjustment is done within each group (minus that group's own average 7-day return),
    because high-rated cards move differently from the market as a whole.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from fv_common import FEATURES, FIGURES, RESULTS, ROOT, SEED, SNAPSHOT_DATE

N_BOOT = 2000
TOP_SHARE = 0.10


def load():
    oof = pd.read_parquet(ROOT / "data" / "processed" / "fv_oof_lightgbm.parquet")
    feats = pd.read_parquet(FEATURES, columns=["card_id", "price_date", "ma7_log_price", "avg_price", "rating"])
    df = oof.merge(feats, on=["card_id", "price_date"], how="left")
    df = df[df["target_ret_7d"].notna()].copy()
    df["sig_lgbm"] = df["log_price"] - df["pred_lgbm"]
    df["sig_baseline"] = df["log_price"] - df["pred_baseline"]
    df["sig_reversal"] = df["log_price"] - df["ma7_log_price"]
    return df


def bootstrap_diff(flag, outcome, rng):
    """Mean outcome of flagged cards minus mean of the rest, with a 95% bootstrap CI."""
    a, b = outcome[flag], outcome[~flag]
    point = a.mean() - b.mean()
    draws = [rng.choice(a, len(a)).mean() - rng.choice(b, len(b)).mean() for _ in range(N_BOOT)]
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return point, lo, hi


SIGNALS = {"sig_lgbm": "Below LightGBM fair value",
           "sig_baseline": "Below baseline (rating x family)",
           "sig_reversal": "Below own 7-day average (reversal)"}


def groups(df):
    """The card groups to test. Each is market-adjusted against its own average."""
    return {"All cards": df,
            "1,000+ coins": df[df["avg_price"] >= 1000],
            "Rated 82+": df[df["rating"] >= 82],
            "Bronze & silver (<75)": df[df["rating"] < 75]}


def evaluate(df, label, rng):
    df = df.copy()
    df["excess_ret_7d"] = df["target_ret_7d"] - df["target_ret_7d"].mean()
    rows = []
    for sig in ["sig_lgbm", "sig_baseline", "sig_reversal"]:
        cutoff = df[sig].quantile(TOP_SHARE)
        flag = (df[sig] <= cutoff).to_numpy()
        out = df["excess_ret_7d"].to_numpy()
        point, lo, hi = bootstrap_diff(flag, out, rng)
        rho, p = spearmanr(df[sig], df["excess_ret_7d"])
        rows.append({"cards": label, "signal": sig, "n_cards": len(df), "n_flagged": int(flag.sum()),
                     "flagged_mean_excess_ret_pct": 100 * out[flag].mean(),
                     "others_mean_excess_ret_pct": 100 * out[~flag].mean(),
                     "diff_pct": 100 * point, "ci95_low_pct": 100 * lo, "ci95_high_pct": 100 * hi,
                     "hit_rate_flagged_rose": (df.loc[flag, "target_ret_7d"] > 0).mean(),
                     "spearman_rho": rho, "spearman_p": p})
    return rows


def main():
    rng = np.random.default_rng(SEED)
    df = load()
    print(f"Snapshot {SNAPSHOT_DATE}: {len(df):,} cards with a 7-day forward price")

    rows = []
    for label, sub in groups(df).items():
        rows += evaluate(sub, label, rng)
    res = pd.DataFrame(rows)
    res.to_csv(RESULTS / "fv_underpriced_results.csv", index=False)
    show = ["cards", "signal", "n_flagged", "flagged_mean_excess_ret_pct", "others_mean_excess_ret_pct",
            "diff_pct", "ci95_low_pct", "ci95_high_pct", "hit_rate_flagged_rose", "spearman_rho"]
    print("\nMost-underpriced 10% vs the rest: 7-day market-adjusted log return (percent)")
    print(res[show].round(3).to_string(index=False))

    # Decile chart: one panel per card group, three signals side by side
    dec_rows = []
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.5), sharex=True)
    x = np.arange(1, 11)
    for ax, (label, sub) in zip(axes.flat, groups(df).items()):
        sub = sub.copy()
        sub["excess_ret_7d"] = sub["target_ret_7d"] - sub["target_ret_7d"].mean()
        for i, (sig, name) in enumerate(SIGNALS.items()):
            # Rank first: many cheap cards have a reversal signal of exactly 0 (price didn't move),
            # which makes plain quantile edges collide; ranking breaks the ties.
            d = pd.qcut(sub[sig].rank(method="first"), 10, labels=range(1, 11))
            means = 100 * sub.groupby(d, observed=True)["excess_ret_7d"].mean()
            dec_rows += [{"cards": label, "signal": sig, "decile": k, "mean_excess_ret_pct": v}
                         for k, v in means.items()]
            ax.bar(x + (i - 1) * 0.27, means.to_numpy(), width=0.27, label=name)
        ax.axhline(0, color="black", lw=0.8)
        ax.set(xticks=x, title=f"{label} ({len(sub):,} cards)", ylabel="Mean 7-day excess return (%)")
    for ax in axes[1]:
        ax.set_xlabel("Decile of signal (1 = most underpriced, 10 = most overpriced)")
    handles, names = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, names, loc="lower center", ncol=3, frameon=False)
    fig.suptitle(f"Do underpriced cards rise over the next 7 days? Snapshot {SNAPSHOT_DATE}")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(FIGURES / "fv_underpriced_deciles.png", dpi=150)

    dec = pd.DataFrame(dec_rows)
    dec.to_csv(RESULTS / "fv_underpriced_deciles.csv", index=False)
    print("\nMean 7-day excess return of decile 1 (most underpriced) by group and signal (%):")
    print(dec[dec.decile == 1].pivot(index="cards", columns="signal", values="mean_excess_ret_pct")
          .round(2).to_string())
    print(f"\nSaved chart to {FIGURES / 'fv_underpriced_deciles.png'}")


if __name__ == "__main__":
    main()
