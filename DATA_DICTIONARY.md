# Data dictionary

Every table and file this project uses, column by column, plus the card groups and measures the analyses rely on.

**Where the data lives.** The raw database (`data/fc27.db`, about 515 MB) and the processed files (`data/processed/*.parquet`) are not committed to the repo because of their size. The result files in `reports/` and the dashboard in `docs/` are committed.

**Data window.** Daily prices from Sep 16 to Dec 10, 2026; hourly prices from Nov 23 to Dec 10, 2026. Collection stopped on Dec 12, 2026, when FUTBIN began returning HTTP 403 to scripted requests (see the README).

**Prices** are FUTBIN's console prices, in coins (FUT's in-game currency).

---

## 1. Raw database: `data/fc27.db` (SQLite)

Schema: [`schema.sql`](schema.sql). There are nine tables. The analysis scripts open the database read-only.

| Table | Rows | One row is | Key |
|---|---|---|---|
| `players` | 24,739 | one card | `card_id` |
| `playstyles` | 36 | one PlayStyle | `name` |
| `player_playstyles` | 29,044 | one PlayStyle on one card | `card_id`, `playstyle` |
| `price_daily` | 1,458,258 | one card on one day | `card_id`, `price_date` |
| `price_hourly` | 5,225,557 | one card in one hour | `card_id`, `price_hour` |
| `price_snapshots` | 32,408 | one card on one scrape day | `card_id`, `snapshot_date` |
| `price_ranges` | 30,071 | one card's EA price limits from a given date | `card_id`, `effective_date` |
| `events` | 201 | one market event | `event_id` |
| `promo_effects` | 560 | one promo, card group and day | `promo_key`, `card_group`, `day_offset` |

### `players`

Each in-game version of a player is a separate card. For example, a player's base card and their promo card have different `card_id`s.

| Column | Type | Meaning |
|---|---|---|
| `card_id` | integer | FUTBIN's card ID (primary key) |
| `player_name` | text | Player name |
| `rating` | integer | Overall rating, 47 to 95 in the priced data |
| `position` | text | Main position; 12 values (ST, CB, CM, GK, ...) |
| `card_type` | text | Card version; 41 values. The base cards are `Gold/Silver/Bronze Non Rare`. Every other value is a promo or special version (`Team of the Week`, `FUT Champions`, `Base Icon`, `Thunderstruck`, ...) |
| `league`, `nation`, `club` | text | League (66 values), nationality (169), club (703). Icons and Heroes have the placeholder clubs `EA FC ICONS` and `HERO` |
| `pace`, `shooting`, `passing`, `dribbling`, `defending`, `physical` | integer | The six face stats. **For goalkeepers these six columns hold the six goalkeeping stats** (diving, handling, kicking, reflexes, speed, positioning). 341 cards have none, mostly Icons |
| `skill_moves`, `weak_foot` | integer | Star ratings, 1 to 5 |
| `release_date` | text (date) | FUTBIN's listing date. Base cards show August dates, before the market opened, so the features use the later of this date and Sep 16 |

**Known gap:** FUTBIN labels every base card "Non Rare", so the rare/non-rare distinction isn't captured.

### `playstyles` and `player_playstyles`

| Column | Type | Meaning |
|---|---|---|
| `playstyles.name` | text | PlayStyle name (primary key), for example `Finesse Shot` |
| `playstyles.category` | text | Scoring, Passing, Ball Control, Defending, Physical or Goalkeeper |
| `player_playstyles.card_id` | integer | Card (foreign key to `players`) |
| `player_playstyles.playstyle` | text | PlayStyle (foreign key to `playstyles`) |
| `player_playstyles.tier` | text | `silver` = regular PlayStyle, `gold` = PlayStyle+ (the stronger version) |

### `price_daily` (main price series)

| Column | Type | Meaning |
|---|---|---|
| `card_id` | integer | Card |
| `price_date` | text (date) | Day |
| `avg_price` | integer | FUTBIN's average console price that day. **0 means no sales that day.** |
| `scraped_at` | text (UTC time) | When the row was last downloaded. Each card's full history was re-downloaded on every visit |

Cards rated 82+ and every special card (the "daily tier") were scraped every night. All other cards were split into seven groups, one scraped each weekday. The Dec 7 run never happened (most likely the PC was asleep), so that weekday's group (6,253 cards) never got prices. Each card's series ends between Dec 5 and Dec 10, on the day before its last scrape. A check against the hourly data confirmed that each card's last day is a complete day: daily and hourly averages agree within 5% on 99.2% of rows, final days included.

### `price_hourly`

| Column | Type | Meaning |
|---|---|---|
| `card_id` | integer | Card |
| `price_hour` | text (UTC time) | Hour |
| `price` | integer | Console price that hour (0 = no sales) |

Covers Nov 23 to Dec 11, 13:00 UTC. Dec 11 is incomplete and is dropped in the processed file.

### `price_snapshots` and `price_ranges`

| Column | Type | Meaning |
|---|---|---|
| `price_snapshots.snapshot_date` | text (date) | Scrape day (from Dec 5; Dec 7 missing) |
| `price_snapshots.price` | integer | Lowest listed price on the transfer market at scrape time |
| `price_snapshots.scraped_at` | text (UTC time) | Scrape time |
| `price_ranges.effective_date` | text (date) | Date the limits were recorded (from Dec 5) |
| `price_ranges.min_price`, `max_price` | integer | EA's allowed minimum and maximum listing price for the card |

These two tables cover only Dec 5 to 11 and are not used in the analyses.

### `events`

| Column | Type | Meaning |
|---|---|---|
| `event_id` | integer | Row ID |
| `event_date` | text (date) | Day the event happened |
| `event_time_utc` | text | Release time (not filled) |
| `event_type` | text | `promo_wave` (47), `promo_drop` (89), `totw` (13), `rivals_reset` (44), `promo_calendar` (7), `launch` (1) |
| `event_name` | text | For example `Thunderstruck`, `Future Stars` |
| `promo_key` | text | Short promo name |
| `status` | text | `released` or `projected` (a future date FUTBIN estimated) |
| `card_count` | integer | Number of new cards in the release |
| `announced_date` | text (date) | First day the event was known; for released events this is the event date |
| `source` | text | `players` = derived from the release dates of new cards; `fixed_schedule` = launch and weekly Rivals reward resets (Thursdays); `promo_calendar` = FUTBIN's promo calendar page |
| `affects_league`, `affects_nation`, `min_rating` | text / integer | Which cards a promo targets. **Empty for every row**, so the event study groups cards by card type instead |

`promo_wave` is a large weekly promo release (27 of the 40 between Sep 16 and Dec 10 fell on a Friday). `promo_drop` is a smaller mid-week addition. `totw` is the Wednesday Team of the Week release.

Not recorded: SBCs (squad-building challenges), Evolutions and game patches.

### `promo_effects`

Copied from FUTBIN's promo calendar page (its PlayStation table). Covers seven FC 26 promos, plus FC 27 Thunderstruck.

| Column | Type | Meaning |
|---|---|---|
| `promo_key` | text | `thunderstruck`, `toty`, `tots`, `futties`, `futbirthday`, `greatsofthegame`, `winterwildcards` |
| `card_group` | text | `Icons & Heroes (FC 26)`, `Older promo cards (FC 26)`, and the same two labels with `(FC 27)` for Thunderstruck |
| `day_offset` | integer | Days from release: −7 to +28 for FC 26 and −7 to +20 for FC 27 |
| `effect_pct` | real | FUTBIN's average % price change compared with the day before release |

FUTBIN doesn't publish which cards are in each group or how it averages them. Our own calculation matches its FC 27 Thunderstruck path to within 0.9 points (Icons & Heroes) and 4.5 points (older promo cards). See [`src/es_thunderstruck.py`](src/es_thunderstruck.py).

---

## 2. Processed files: `data/processed/` (built by the `src/` scripts)

### `price_daily_clean.parquet`

Built by [`src/freeze_data.py`](src/freeze_data.py): 1,267,592 rows and 15,853 cards, Sep 16 to Dec 10.

The cleaning rules:
- Cards that never traded are dropped (2,633).
- Zero prices before a card's first sale are dropped.
- A zero between two sales becomes a missing value, with `status = no_sales` (2,128 rows).
- Zeros after a card's last sale are kept as `status = extinct`. These are 806 rows on 15 cards that stopped trading; they're kept, not dropped.

| Column | Type | Meaning |
|---|---|---|
| `card_id` | integer | Card |
| `price_date` | date | Day |
| `avg_price` | float | Daily average price; missing on `no_sales` and `extinct` days |
| `status` | text | `traded`, `no_sales` or `extinct` |
| `is_extinct` | boolean | True on `extinct` rows |
| `series_end` | date | The card's last day in the data (Dec 5 to Dec 10) |

### `price_hourly_clean.parquet`

5,172,514 rows and 15,757 cards, Nov 23 00:00 to Dec 10 23:00 UTC. Only cards in the daily file are kept, and zero prices become missing values.

| Column | Type | Meaning |
|---|---|---|
| `card_id` | integer | Card |
| `price_hour` | timestamp (UTC) | Hour |
| `price` | float | Price that hour |

### `features_daily.parquet` (one row per card per day)

Built by [`src/build_features.py`](src/build_features.py) and [`queries/features_price_windows.sql`](queries/features_price_windows.sql): 1,267,592 rows and 82 columns.

**Leakage rule:** every feature uses only information from that day or earlier. Columns that start with `target_` look into the future and are outcomes only.

| Column | Type | Missing | Meaning |
|---|---|---|---|
| `card_id`, `price_date`, `status`, `avg_price` | | | As in `price_daily_clean` |
| `log_price` | float | 0.2% | Natural log of `avg_price`. This is what the fair-value model predicts |
| `target_ret_1d`, `target_ret_3d`, `target_ret_7d` | float | 1.5 / 4.0 / 9.0% | **Outcomes.** Future log return 1, 3 and 7 days ahead (`LEAD`). Missing in the last days of each card's series |
| `days_on_market` | integer | 0% | Day number in the card's series (1 = first traded day) |
| `log_price_lag1` | float | 1.5% | Yesterday's log price |
| `ret_1d`, `ret_7d` | float | 1.5 / 9.0% | Log return over the past 1 and 7 days |
| `ma7_log_price` | float | 0.1% | 7-day moving average of log price, including today |
| `traded_days_7d` | integer | 0% | Days with sales in the last 7, 0 to 7 (a liquidity signal) |
| `vol_7d` | float | 4.0% | Standard deviation of `ret_1d` over the last 7 days (needs at least 3) |
| `is_extinct`, `series_end` | | | As in `price_daily_clean` |
| `market_ret_1d_lag1`, `market_ret_7d_lag1` | float | 2.2 / 9.1% | Whole-market return up to **yesterday**. This is the trimmed mean (5th–95th percentile) of daily returns over the 4,856 cards observed through Dec 10 |
| `days_since_release_event` | integer | 0% | Days since the last promo wave, promo drop or Team of the Week |
| `days_since_promo_wave` | integer | 0% | Days since the last promo wave |
| `days_since_rivals_reset` | float | 17.2% | Days since the last Thursday Rivals reward reset; missing before the first reset |
| `cards_released_7d` | float | 0% | New cards released in the last 7 days, today included (a supply signal) |
| `day_of_week` | integer | 0% | Monday = 0 to Sunday = 6 |
| `days_since_launch` | integer | 0% | Days since the Sep 25 launch; negative values are the early-access days before launch |
| `rating` … `weak_foot` | | 0 to 1.5% | Card attributes copied from `players` (face stats are missing for 1.5% of rows) |
| `is_gk` | 0/1 | 0% | Goalkeeper |
| `stats_missing` | 0/1 | 0% | The card has no face stats |
| `is_base` | 0/1 | 0% | Base card (`Gold/Silver/Bronze Non Rare`) |
| `card_family` | text | 0% | `base`, `icon`, `hero`, `totw` or `promo` (every other special card) |
| `ps_<name>` (36 columns) | 0/1/2 | 0% | One column per PlayStyle: 0 = none, 1 = regular, 2 = PlayStyle+ |
| `n_playstyles`, `n_playstyles_plus` | integer | 0% | Number of PlayStyles and of PlayStyles+ on the card |
| `card_age_days` | integer | 0% | Days since the card could first be bought: the later of `release_date` and Sep 16 |

---

## 3. Card groups and measures used in the analyses

| Term | Definition |
|---|---|
| **Daily tier** | Cards rated 82+ plus every special (non-base) card; these were scraped every night. Used in the event study |
| **Rated 82+** | `rating >= 82`: roughly the cards people actually play with |
| **1,000+ coins** | `avg_price >= 1000` on the snapshot day |
| **Bronze & silver** | `rating < 75` |
| **Icons & Heroes** | `card_family` is `icon` or `hero` |
| **Older promo cards** | `card_family = promo` and already trading before the event. Team of the Week cards are left out so the group matches FUTBIN's |
| **Base gold 82+** | `card_family = base` and `rating >= 82`; the comparison group in the event study |
| **Fair value** | Out-of-fold prediction of `log_price` from card attributes only. Each card is predicted by a model that never saw it (5-fold cross-validation grouped by `card_id`) |
| **Median % error** | Median of the absolute percentage error, \|e^(predicted − actual) − 1\| |
| **Underpriced** | In the bottom 10% of `log_price − fair value` within the card group on the snapshot day |
| **7-day excess return** | `target_ret_7d` minus the card group's average `target_ret_7d` that day |
| **Event day 0** | The Friday of a promo drop. The event-study window runs from day −3 to +3, measured from day −4 (the Monday before) |
| **DiD (difference-in-differences)** | The affected group's average return minus the comparison group's, on the same event and day |

## 4. Result files: `reports/`

| File | Made by | Contents |
|---|---|---|
| `fv_linear_results.csv`, `fv_lightgbm_results.csv` | `fv_linear.py`, `fv_lightgbm.py` | Baseline, ridge and LightGBM scores on Nov 28 (R², MAE and RMSE on log price, median % error) |
| `fv_linear_coefficients.csv`, `fv_shap_importance.csv` | same | Ridge coefficients; mean \|SHAP\| for each feature |
| `fv_dates_results.csv`, `fv_thursdays_results.csv` | `fv_dates.py`, `fv_thursdays.py` | The same scores on 4 snapshot days and on 10 Thursdays |
| `fv_club_test.csv` | `fv_club_test.py` | LightGBM with vs without `club` |
| `fv_underpriced_results.csv`, `fv_underpriced_deciles.csv` | `fv_underpriced.py` | Underpriced test on Nov 28, by card group and signal, with deciles |
| `fv_underpriced_thursdays_weekly.csv`, `_summary.csv` | `fv_underpriced_thursdays.py` | The underpriced test on 9 Thursdays, plus a summary across weeks |
| `es_paths.csv`, `es_did_by_day.csv`, `es_did_by_event.csv` | `es_promo_event_study.py` | Event-study paths, DiD by day with 95% CIs, and DiD per event |
| `es_thunderstruck_paths.csv`, `es_thunderstruck_summary.csv` | `es_thunderstruck.py` | FC 27 vs FC 26 Thunderstruck paths, and key days with 95% CIs |
