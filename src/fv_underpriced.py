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
  - Run on all cards and on cards worth 1,000+ coins (cheap cards sit near EA's price floor).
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
    feats = pd.read_parquet(FEATURES, columns=["card_id", "price_date", "ma7_log_price", "avg_price"])
    df = oof.merge(feats, on=["card_id", "price_date"], how="left")
    df = df[df["target_ret_7d"].notna()].copy()
    df["excess_ret_7d"] = df["target_ret_7d"] - df["target_ret_7d"].mean()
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


def evaluate(df, label, rng):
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

    rows = evaluate(df, "all", rng) + evaluate(df[df["avg_price"] >= 1000], "1,000+ coins", rng)
    res = pd.DataFrame(rows)
    res.to_csv(RESULTS / "fv_underpriced_results.csv", index=False)
    show = ["cards", "signal", "n_flagged", "flagged_mean_excess_ret_pct", "others_mean_excess_ret_pct",
            "diff_pct", "ci95_low_pct", "ci95_high_pct", "hit_rate_flagged_rose", "spearman_rho"]
    print("\nMost-underpriced 10% vs the rest: 7-day market-adjusted log return (percent)")
    print(res[show].round(3).to_string(index=False))

    # Decile chart for the LightGBM signal vs the reversal signal
    deciles = {}
    for sig in ["sig_lgbm", "sig_reversal"]:
        # Rank first: many cheap cards have a reversal signal of exactly 0 (price didn't move),
        # which makes plain quantile edges collide; ranking breaks the ties.
        d = pd.qcut(df[sig].rank(method="first"), 10, labels=range(1, 11))
        deciles[sig] = 100 * df.groupby(d, observed=True)["excess_ret_7d"].mean()
    dec = pd.DataFrame(deciles)
    dec.to_csv(RESULTS / "fv_underpriced_deciles.csv")

    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = np.arange(1, 11)
    ax.bar(x - 0.2, dec["sig_lgbm"], width=0.4, label="Below LightGBM fair value")
    ax.bar(x + 0.2, dec["sig_reversal"], width=0.4, label="Below own 7-day average (reversal)")
    ax.axhline(0, color="black", lw=0.8)
    ax.set(xticks=x, xlabel="Decile of signal (1 = most underpriced, 10 = most overpriced)",
           ylabel="Mean 7-day excess return (%)",
           title=f"Do underpriced cards rise? Snapshot {SNAPSHOT_DATE}, {len(df):,} cards")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "fv_underpriced_deciles.png", dpi=150)
    print("\nMean 7-day excess return by decile (%):")
    print(dec.round(2).to_string())
    print(f"\nSaved chart to {FIGURES / 'fv_underpriced_deciles.png'}")


if __name__ == "__main__":
    main()
