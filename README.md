# EA FC 27 Ultimate Team: Card Fair Value and Promo Shocks

[![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![LightGBM](https://img.shields.io/badge/model-LightGBM%20%2B%20SHAP-orange)](https://lightgbm.readthedocs.io/)
[![SQLite](https://img.shields.io/badge/data-SQLite%20%2B%20Parquet-003B57?logo=sqlite&logoColor=white)](schema.sql)
[![Dashboard](https://img.shields.io/badge/dashboard-live-257de0)](https://ernestocamarena.github.io/fc27-price-forecast/)

**[Open the interactive dashboard →](https://ernestocamarena.github.io/fc27-price-forecast/)**

[![Dashboard preview](reports/figures/dashboard_preview.png)](https://ernestocamarena.github.io/fc27-price-forecast/)

## Project overview

EA FC 27's Ultimate Team mode has a player-driven transfer market where about 25,000 collectible player cards are bought and sold for in-game coins. I collected daily console prices for 15,853 traded cards from Sep 16 to Dec 10, 2026, stored them in a SQLite database, and used them to answer two questions:

1. **Fair value (machine learning).** Can a model predict what a card *should* cost from its attributes alone (rating, card type, league, nation, face stats, PlayStyles, age)? And do cards priced well below that value go on to rise?
2. **Promo shocks (statistics).** How do the weekly Friday promo releases move the prices of cards already on the market? And was FC 27's Thunderstruck promo different from FC 26's?

Every result is reported against a simple baseline, with out-of-sample scores and confidence intervals, including the results that came out negative.

## Key results

| Question | Finding |
|---|---|
| Can a model price a card from its attributes? | **Yes.** LightGBM's median pricing error is **7.4%** (R² 0.939), against 8.9% for the best simple baseline (average price by rating × card family). It had the lowest error in **10 of 10** weekly snapshots, 3.5 percentage points lower on average. |
| What drives a card's price? | **Card type** (which promo a card belongs to) has about twice the effect of rating (SHAP). League and nation come next. Adding the card's club did not help. |
| Do "underpriced" cards rise? | **Not reliably.** Over 9 weekly tests, cards rated 82+ that were priced furthest below fair value beat the rest of their group by just +0.3 points over the next 7 days (95% CI −4.1 to 4.7). A one-day test showed +8.4 points, but it didn't repeat. One side finding: 82+ cards trading below their own 7-day average kept *falling* (−14.7 points, all 9 weeks), which is momentum, not a bounce-back. |
| How do Friday promos move prices? | High-end prices fell **5% to 14%** from the Monday before each promo to the Monday after (10 promos). Icons & Heroes and older promo cards fell clearly behind base gold cards by **Wednesday**, before the Friday release (difference −8.2 and −10.0 points, 95% CIs exclude zero). By the following Monday the extra effect varied too much from promo to promo to tell apart from zero (−60 to +25 points). |
| Was FC 27's Thunderstruck different from FC 26's? | **Yes, about twice as severe.** 20 days after release, Icons & Heroes were down **44%** in FC 27 vs 21% in FC 26, and older promo cards **41%** vs 9%. Prices did not recover. FC 26's values fall outside FC 27's 95% CI on every key day. |

## Highlights

- **End-to-end pipeline**: scraper, then a normalized SQLite database (9 tables with keys, CHECK rules and upserts), then a frozen Parquet dataset, then a features table, then models, statistical tests and a dashboard.
- **SQL window functions** (`LAG`, `LEAD`, rolling `AVG`/`COUNT` over `ROWS BETWEEN 6 PRECEDING`) build the price features. Every SQL result was re-checked in pandas, with a maximum difference of 3.6e-15.
- **No look-ahead**: features use only information available that day. Every fair value comes from a model that never saw that card (5-fold cross-validation grouped by card). Market-wide features are lagged by one day.
- **Honest testing**: every result is compared with baselines and checked on several dates. Confidence intervals come from bootstrap resampling of cards or of events (whichever is the independent unit). Results that didn't hold up are reported as such.
- **External check**: this project's FC 27 Thunderstruck price path matches FUTBIN's own published numbers to within 0.9 points (Icons & Heroes) and 4.5 points (older promo cards).
- **Interactive dashboard**: one static page with hover tooltips, filters, a table view for every chart, and light and dark mode, built from the result files by a single script.

## Pipeline

```mermaid
flowchart LR
    A[FUTBIN<br/>player and price pages] -->|scrape_*.py, parse_*.py<br/>nightly, disabled since Dec 12| B[(SQLite<br/>data/fc27.db<br/>9 tables)]
    B -->|dq_*.sql, dq_check_*.py| C[Data-quality checks]
    B -->|freeze_data.py| D[price_daily_clean.parquet<br/>price_hourly_clean.parquet]
    D -->|features_price_windows.sql<br/>build_features.py| E[features_daily.parquet<br/>1.27M card-days x 82 columns]
    E --> F[Fair value<br/>fv_*.py<br/>baselines, ridge, LightGBM, SHAP]
    E --> G[Event study<br/>es_*.py<br/>DiD, bootstrap, FC 26 vs FC 27]
    F --> H[reports/*.csv<br/>reports/figures/*.png]
    G --> H
    H -->|build_dashboard.py| I[docs/index.html<br/>dashboard]
```

## Data

| | |
|---|---|
| **Source** | [FUTBIN](https://www.futbin.com/) card pages: daily average console price history, card attributes and PlayStyles. FUTBIN's promo calendar: promo dates and FC 26 promo price effects |
| **Window** | Daily prices Sep 16 to Dec 10, 2026 (86 days); hourly prices Nov 23 to Dec 10 |
| **Size** | 24,739 cards in the database; 15,853 traded cards and 1,267,592 card-days after cleaning; 201 market events |
| **Format** | SQLite database (`data/fc27.db`), then Parquet files (`data/processed/`) |
| **Collection** | Nightly Python scraper (`requests` + BeautifulSoup). Cards rated 82+ and all special cards were scraped every night; the rest in seven weekday groups, one per night |
| **Cleaning** | Each card's series ends on its last complete day. Cards that never traded are dropped; cards that stopped trading are kept and marked `extinct`. A no-sales day between two sales becomes a missing value (details in [`src/freeze_data.py`](src/freeze_data.py)) |
| **Columns** | See the **[data dictionary](DATA_DICTIONARY.md)** |
| **Access and licensing** | The data belongs to FUTBIN and EA and is **not redistributed**. The database and Parquet files are excluded from the repo (`.gitignore`). The code is MIT-licensed; the data is not |

## Methods

**Fair-value model** ([`src/fv_*.py`](src))
- One cross-section per snapshot day: every card that traded that day. Target: log price.
- Features: card attributes only, never the card's own price history, so the model answers "what should a card like this cost?"
- 5-fold `GroupKFold` by card; all scores are out-of-fold.
- Models, in increasing complexity:
  - overall mean;
  - mean by rating;
  - mean by rating × card family;
  - ridge regression (one-hot categories, rating as a category, penalty picked by cross-validation);
  - LightGBM (native categorical features; the number of trees is picked by early stopping on a held-out slice of each *training* fold).
- Interpretation: SHAP `TreeExplainer`.
- Robustness:
  - re-run on 4 different days and on every Thursday from Oct 1 to Dec 3. Thursday was chosen because it has almost no brand-new cards and comes before the Friday promo release;
  - a controlled test of adding `club` as a feature.
- Underpriced test:
  - flag the 10% of cards furthest below fair value, within each card group;
  - compare their next-7-day return with the rest of the group;
  - bootstrap 95% CI;
  - repeated over 9 non-overlapping weeks, with a t-test across weeks.
  - Compared against two other signals: the baseline's fair value, and short-term reversal (price below its own 7-day average).

**Promo event study** ([`src/es_*.py`](src))
- 10 Friday promo drops, Oct 2 to Dec 4. Window: day −3 to +3, measured from the Monday before (day −4). This is the widest window in which no day belongs to two promos.
- Cards: those rated 82+ and all special cards, if already trading before the event. Returns are capped at the 1st and 99th percentiles.
- Difference-in-differences: Icons & Heroes, and older promo cards, against base gold cards rated 82+. Because every Friday has a promo, there's no promo-free week to compare with, so the base gold cards serve as the reference market.
- Uncertainty: bootstrap over the 10 events, since cards in the same week move together, plus a t-test across events. These are **event studies and hypothesis tests, not A/B tests**: nothing was randomized.
- FC 26 vs FC 27:
  - Thunderstruck is compared with FUTBIN's published FC 26 path (same promo, same time of year);
  - the FC 27 path is first checked against FUTBIN's own FC 27 numbers;
  - FC 26 is only available as an average, so the test checks whether it falls inside FC 27's 95% CI.

## Results in detail

**Fair value, Nov 28, 2026 (15,639 cards, out-of-fold)**

| Model | R² | MAE (log) | Median % error |
|---|---|---|---|
| Baseline: overall mean | 0.000 | 1.096 | 89.2% |
| Baseline: mean by rating | 0.867 | 0.301 | 10.1% |
| Baseline: mean by rating × card family | 0.926 | 0.205 | 8.9% |
| Ridge regression | 0.928 | 0.220 | 10.8% |
| **LightGBM** | **0.939** | **0.185** | **7.4%** |

Ridge beats the baseline on R² but not on median error, and its median error was worse than the baseline's on 3 of 10 Thursdays. LightGBM had the lowest median error every week.

**Underpriced cards, 9 Thursdays (most underpriced 10% vs the rest of the group, 7-day return)**

| Card group | Weeks positive | Mean gap (pts) | 95% CI |
|---|---|---|---|
| All cards | 6 / 9 | +3.6 | −0.4 to 7.5 |
| 1,000+ coins | 6 / 9 | +7.4 | −2.5 to 17.3 |
| Rated 82+ | 5 / 9 | +0.3 | −4.1 to 4.7 |
| Bronze & silver (<75) | 8 / 9 | +5.4 | 1.7 to 9.2 |

The only consistent effect is in bronze and silver cards. These sit near EA's minimum listing price, so a card that is "cheap" can mostly only go up. For cards people actually play with, the fair-value gap doesn't predict next week's return.

**Promo event study and Thunderstruck**

![Price paths around Friday promo drops](reports/figures/es_paths.png)
![Thunderstruck FC 27 vs FC 26](reports/figures/es_thunderstruck.png)

All result tables are in [`reports/`](reports) and every chart is in [`reports/figures/`](reports/figures).

## Repository structure

```
├── schema.sql                 # database schema (9 tables)
├── DATA_DICTIONARY.md         # every table, file and column
├── requirements.txt
├── queries/                   # SQL: data-quality checks, feature windows, event lookups
├── src/
│   ├── scrape_*.py, parse_*.py, build_players.py, load_events.py, run_nightly.py   # data collection
│   ├── db.py, run_query.py    # database helpers (run_query opens the DB read-only)
│   ├── dq_check_*.py          # data-quality checks
│   ├── freeze_data.py         # clean and freeze the price data to Parquet
│   ├── build_features.py, check_features.py                                        # features table and its checks
│   ├── fv_*.py                # fair-value models, robustness and underpriced tests
│   ├── es_*.py                # promo event study and Thunderstruck comparison
│   └── build_dashboard.py, dashboard_template.html                                 # dashboard
├── reports/                   # result tables (CSV) and figures (PNG)
└── docs/index.html            # the dashboard (served by GitHub Pages)
```

## Requirements

- **Python 3.13**, with the packages in [`requirements.txt`](requirements.txt) (versions pinned to the ones that produced the results).
- Developed and run on **Windows 11**. The analysis code is plain Python and should run unchanged on macOS and Linux; only `run_nightly.bat` is Windows-specific.
- **8 GB RAM** is enough: the largest table is 1.27M rows × 82 columns. No GPU needed.
- **The data is not included** (see Data above). Without `data/fc27.db`, you can read the code, results and dashboard, but you can't re-run the pipeline.

## Installation and setup

**Windows (PowerShell)**
```powershell
git clone https://github.com/ernestocamarena/fc27-price-forecast.git
cd fc27-price-forecast
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux**
```bash
git clone https://github.com/ernestocamarena/fc27-price-forecast.git
cd fc27-price-forecast
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Docker:** not provided. The project has no services or system dependencies beyond Python, and it can't run without the private database, so a container would add little.

## Usage

With `data/fc27.db` in place, run the pipeline in this order from the project root. Each script prints proof that it worked (row counts, checks or metrics).

| Step | Command | Output |
|---|---|---|
| Data-quality checks | `python src/run_query.py queries/dq_01_overview.sql` (and `dq_02` to `dq_05`), `python src/dq_check_zeros.py` | Printed checks |
| Freeze the data | `python src/freeze_data.py` | `data/processed/price_*_clean.parquet` |
| Features | `python src/build_features.py`, then `python src/check_features.py` | `data/processed/features_daily.parquet` and checks |
| Fair value | `python src/fv_linear.py`, `python src/fv_lightgbm.py`, `python src/fv_underpriced.py` | Nov 28 results, SHAP, underpriced test |
| Robustness | `python src/fv_dates.py`, `python src/fv_thursdays.py`, `python src/fv_underpriced_thursdays.py`, `python src/fv_club_test.py` | Multi-date results (several minutes each) |
| Event study | `python src/es_promo_event_study.py`, `python src/es_thunderstruck.py` | Event-study results and figures |
| Dashboard | `python src/build_dashboard.py` | `docs/index.html` |

Example output (`fv_thursdays.py`):
```
2026-10-01: 14,640 cards  baseline R² 0.908  LightGBM R² 0.935
2026-10-08: 14,709 cards  baseline R² 0.930  LightGBM R² 0.945
...
LightGBM median-error improvement over the best baseline (percentage points):
2026-11-05    7.43
```

## Limitations

- **One season, about ten weeks.** The data stops on Dec 10 (see below), so seasonal promos such as Team of the Year aren't covered.
- **Every Friday has a promo.** There's no promo-free week to use as a control, so the event study measures promo-exposed cards *relative to* base gold cards, not the full effect on the market.
- **Only 10 events.** Effects that vary a lot from promo to promo are hard to separate from zero.
- **FC 26 is only available as FUTBIN's averaged path.** The FC 26 vs FC 27 comparison can't be a full two-sample test.
- **Missing information.** The `events` table has no record of which cards a promo targets, or of SBCs, Evolutions or patches, all of which also move prices. FUTBIN labels every base card "Non Rare", so rarity isn't captured.
- **Uneven coverage of cheaper cards.** Cards rated under 82 were priced through weekly groups; one weekday's group (6,253 cards) was lost when the Dec 7 run didn't happen.

## Data collection and ethics

The scraper ran each night on a home PC from Windows Task Scheduler. On **Dec 12, 2026**, FUTBIN started returning **HTTP 403 (Forbidden)** to every scripted request, from the very first request of the night. Looking back, the likely causes were the scraper's own volume and design:
- about 6,000 page requests a night, over roughly 5 hours;
- FUTBIN's sitemaps downloaded three times per run;
- automatic retries on 403 responses.

What I did:
- **Stopped immediately.** The nightly job is disabled, and no requests have been sent to FUTBIN since.
- **Did not get around the block.** No captcha solvers, fake browser identities, rotating IPs, or automation of EA's Web App or Companion App.
- **Asked for permission.** On Dec 16, 2026 I emailed FUTBIN explaining the student project and asking whether low-volume access would be acceptable. At the time of writing I'm waiting for a reply. Collection will resume only with their approval.
- **Froze the dataset** at each card's last complete day and published the analysis on that fixed window.
- **Don't redistribute the data.**

Lessons for next time: ask for permission before collecting, cache rather than re-download, back off on the first 403 instead of retrying, and keep the request rate well below what a person browsing would produce.

## Results and publications

- **Dashboard:** <https://ernestocamarena.github.io/fc27-price-forecast/> (source: [`docs/index.html`](docs/index.html))
- **Result tables and figures:** [`reports/`](reports)
- **Data dictionary:** [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md)

**Citation**
```bibtex
@misc{camarena2026fc27,
  author       = {Camarena, Ernesto},
  title        = {EA FC 27 Ultimate Team: Card Fair Value and Promo Shocks},
  year         = {2026},
  howpublished = {\url{https://github.com/ernestocamarena/fc27-price-forecast}}
}
```

## Contributing

This is a personal portfolio project, but issues and suggestions are welcome: open a GitHub issue describing the change. Conventions used throughout:
- small, single-purpose scripts with a docstring explaining the method;
- the database is only ever opened read-only by the analysis code;
- no look-ahead in features;
- every model compared against a baseline.

There's no unit-test suite. Correctness is checked by the data-quality and feature-check scripts (`dq_check_*.py`, `check_features.py`), which recompute results independently and print pass/fail.

## License and contact

- **Code:** [MIT License](LICENSE). The FUTBIN and EA data is not covered by this license and isn't included.
- **Author:** Ernesto Camarena, junior at the University of Illinois Urbana-Champaign (business and data science, statistics minor). GitHub: [@ernestocamarena](https://github.com/ernestocamarena)

## Acknowledgments and references

- **[FUTBIN](https://www.futbin.com/)** for the card and price data and the promo-calendar effects. This project isn't affiliated with or endorsed by FUTBIN or EA.
- EA SPORTS FC and Ultimate Team are trademarks of Electronic Arts Inc.
- Built with [pandas](https://pandas.pydata.org/), [scikit-learn](https://scikit-learn.org/), [LightGBM](https://lightgbm.readthedocs.io/), [SHAP](https://shap.readthedocs.io/), [SciPy](https://scipy.org/), [Matplotlib](https://matplotlib.org/) and [Plotly.js](https://plotly.com/javascript/).
- Method references:
  - MacKinlay, A. C. (1997). *Event Studies in Economics and Finance.* Journal of Economic Literature, 35(1).
  - Lundberg, S. M., and Lee, S.-I. (2017). *A Unified Approach to Interpreting Model Predictions.* NeurIPS.
  - Ke, G., et al. (2017). *LightGBM: A Highly Efficient Gradient Boosting Decision Tree.* NeurIPS.
