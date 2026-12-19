"""PlayStyle premium: how much more does an 82+ card cost with a given PlayStyle (regular or +),
holding rating, card type, position, league, nation and stats equal?

Run:  .venv\\Scripts\\python.exe src\\fv_playstyle_premium.py
Writes reports/fv_playstyle_premium.csv and reports/figures/fv_playstyle_premium.png

Design
  - Cards: rated 82+ and traded on the snapshot day (Nov 28). Cheaper cards sit near EA's price
    floor, and fv_playstyle_test.py showed PlayStyles only matter for these cards.
  - Model: ordinary least squares on log price. Linear on purpose: each coefficient reads directly as
    "% price difference for having this PlayStyle, other things equal" (premium = exp(coef) - 1).
  - Each PlayStyle enters as two 0/1 columns: has it as regular, has it as PlayStyle+.
    Both are compared with not having it at all.
  - Controls (held equal):
      rating           one dummy per rating point (top ratings with few cards share a bin)
      card_type, position, league, nation   dummies, values with <10 cards pooled into "Other"
      face stats       split into outfield and goalkeeper versions (as in fv_linear.py),
                       median-filled for the cards without stats, plus a stats_missing flag
      skill_moves, weak_foot, card_age_days
  - Uncertainty: 95% bootstrap CI over cards (2,000 resamples, refit each time).
    Bootstrap p-value = 2 x the smaller share of draws on either side of 0.
    Holm correction across all reported estimates, because ~50 tests would give a few
    false "significant" results by chance alone.
  - Reported only where 20+ cards have that PlayStyle at that tier; rarer ones stay in the model
    (if 5+ cards) so they don't get blamed on something else, but their estimates are too noisy to show.
  - This is association, not causation: cards with PlayStyle+ may differ in ways the controls miss.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fv_common import FACE_STATS, FIGURES, RESULTS, SEED, SNAPSHOT_DATE, load_snapshot, playstyle_columns

MIN_RATING = 82
N_BOOT = 2000
MIN_IN_MODEL = 5      # cards needed for a PlayStyle-tier column to enter the model
MIN_REPORTED = 20     # cards needed for its estimate to be reported
MIN_CATEGORY = 10     # category values with fewer cards are pooled into "Other"
TIERS = {1: "regular", 2: "plus"}


def pretty(col):
    return col[3:].replace("_", " ").title().replace("1V1", "1v1")


def rating_bins(r):
    """Top ratings are thin: pool every rating from the point where fewer than 20 cards are at or above it."""
    counts = r.value_counts().sort_index(ascending=False).cumsum()
    cap = counts[counts >= 20].index.max()
    return r.clip(upper=cap).astype(str)


def pooled(s):
    vc = s.value_counts()
    return s.where(s.map(vc) >= MIN_CATEGORY, "Other").astype(str)


def design_matrix(d):
    """Return X (DataFrame, with intercept) and the list of PlayStyle-tier columns in it."""
    parts = [pd.Series(1.0, index=d.index, name="intercept")]

    # Numeric controls; goalkeeper face stats are different stats, so they get their own columns
    num = pd.DataFrame(index=d.index)
    for s in FACE_STATS:
        filled = d[s].fillna(d[s].median())
        num[f"{s}_out"] = filled.where(d["is_gk"] == 0, 0)
        num[f"{s}_gk"] = filled.where(d["is_gk"] == 1, 0)
    for c in ["skill_moves", "weak_foot", "card_age_days", "stats_missing"]:
        num[c] = d[c].fillna(d[c].median())
    parts.append(num.astype(float))

    # Category dummies, first level dropped as the reference
    cats = pd.DataFrame({"rating": rating_bins(d["rating"]),
                         **{c: pooled(d[c]) for c in ["card_type", "position", "league", "nation"]}})
    parts.append(pd.get_dummies(cats, drop_first=True, dtype=float))

    # PlayStyle-tier dummies
    ps = pd.DataFrame(index=d.index)
    for col in playstyle_columns(d):
        for code, tier in TIERS.items():
            flag = (d[col] == code).astype(float)
            if flag.sum() >= MIN_IN_MODEL:
                ps[f"{col}|{tier}"] = flag
    parts.append(ps)
    return pd.concat(parts, axis=1), list(ps.columns)


def ols(X, y):
    return np.linalg.lstsq(X, y, rcond=None)[0]


def holm(p):
    """Holm-adjusted p-values (step-down Bonferroni)."""
    p = np.asarray(p)
    order = np.argsort(p)
    m = len(p)
    adj = np.maximum.accumulate((m - np.arange(m)) * p[order])
    out = np.empty(m)
    out[order] = np.minimum(adj, 1)
    return out


def chart(res):
    """Forest plot: % premium with 95% CI for every PlayStyle with a reported + estimate."""
    show = res[res["tier"] == "plus"].sort_values("premium_pct")["playstyle"].tolist()
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(show) + 1.6))
    for offset, tier, color in [(-0.17, "regular", "C0"), (0.17, "plus", "C1")]:
        t = res[(res["tier"] == tier)].set_index("playstyle").reindex(show)
        y = np.arange(len(show)) + offset
        ok = t["premium_pct"].notna().to_numpy()
        ax.errorbar(t["premium_pct"][ok], y[ok],
                    xerr=[(t["premium_pct"] - t["ci95_low_pct"])[ok], (t["ci95_high_pct"] - t["premium_pct"])[ok]],
                    fmt="o", ms=6, capsize=3, lw=1.6, color=color,
                    label="PlayStyle+" if tier == "plus" else "Regular PlayStyle")
        for yi, row in zip(y[ok], t[ok].itertuples()):
            if row.p_holm < 0.05:
                ax.annotate("*", (row.ci95_high_pct, yi), xytext=(4, -4), textcoords="offset points", fontsize=11)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_yticks(np.arange(len(show)), show)
    ax.set_xlabel("Price difference vs. not having the PlayStyle (%), other things equal")
    ax.set_title(f"PlayStyle premium, {MIN_RATING}+ cards ({SNAPSHOT_DATE})\n"
                 "95% bootstrap CI; * = significant after Holm correction", fontsize=10)
    ax.legend(loc="lower right", fontsize=9)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES / "fv_playstyle_premium.png", dpi=150)


def estimate(snap, rng, verbose=False):
    """Premium table for one snapshot (all traded cards that day; filtered to 82+ here)."""
    d = snap[snap["rating"] >= MIN_RATING].reset_index(drop=True)
    X, ps_cols = design_matrix(d)
    y = d["log_price"].to_numpy()
    Xv = X.to_numpy()

    beta = ols(Xv, y)
    resid = y - Xv @ beta
    if verbose:
        print(f"{len(d):,} cards rated {MIN_RATING}+, {X.shape[1]} columns "
              f"({len(ps_cols)} PlayStyle-tier columns), matrix rank {np.linalg.matrix_rank(Xv)}")
        print(f"In-sample R² of the regression: {1 - resid.var() / y.var():.3f}")

    idx = [X.columns.get_loc(c) for c in ps_cols]
    boots = np.empty((N_BOOT, len(idx)))
    for b in range(N_BOOT):
        s = rng.integers(0, len(d), len(d))
        boots[b] = ols(Xv[s], y[s])[idx]

    rows = []
    for j, c in enumerate(ps_cols):
        col, tier = c.split("|")
        n = int(X[c].sum())
        lo, hi = np.percentile(boots[:, j], [2.5, 97.5])
        # Floor at 1/N_BOOT: with 2,000 draws we can't resolve a p-value smaller than that
        p = min(1.0, max(1 / N_BOOT, 2 * min((boots[:, j] <= 0).mean(), (boots[:, j] >= 0).mean())))
        rows.append({"playstyle": pretty(col), "tier": tier, "n_cards": n, "coef_log": beta[idx[j]],
                     "premium_pct": 100 * np.expm1(beta[idx[j]]),
                     "ci95_low_pct": 100 * np.expm1(lo), "ci95_high_pct": 100 * np.expm1(hi), "p_boot": p})
    res = pd.DataFrame(rows)
    res = res[res["n_cards"] >= MIN_REPORTED].copy()
    res["p_holm"] = holm(res["p_boot"])
    return res.sort_values(["tier", "premium_pct"], ascending=[True, False]).reset_index(drop=True)


def main():
    rng = np.random.default_rng(SEED)
    print(f"Snapshot {SNAPSHOT_DATE}:")
    res = estimate(load_snapshot(), rng, verbose=True)
    res.to_csv(RESULTS / "fv_playstyle_premium.csv", index=False)
    chart(res)

    print(f"\nReported estimates: {len(res)} (PlayStyle-tier pairs with {MIN_REPORTED}+ cards)")
    show = ["playstyle", "n_cards", "premium_pct", "ci95_low_pct", "ci95_high_pct", "p_boot", "p_holm"]
    for tier in ["plus", "regular"]:
        print(f"\n--- {tier} ---")
        print(res[res["tier"] == tier][show].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
