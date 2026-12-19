-- Event study, step 1: what promo events and FC 26 promo effects do we have? (read-only)

-- Query 1: every big promo wave and calendar promo inside the price window, with its scope columns
SELECT event_date, strftime('%w', event_date) AS weekday_0sun, event_time_utc, event_type,
       event_name, promo_key, card_count, announced_date, affects_league, affects_nation, min_rating
FROM events
WHERE status = 'released'
  AND event_type IN ('promo_wave', 'promo_calendar', 'launch')
  AND event_date BETWEEN '2026-09-16' AND '2026-12-10'
ORDER BY event_date;

-- Query 2: how often the scope columns are filled, by event type
SELECT event_type, COUNT(*) AS n_events,
       SUM(promo_key IS NOT NULL) AS has_promo_key,
       SUM(card_count IS NOT NULL) AS has_card_count,
       SUM(affects_league IS NOT NULL) AS has_league,
       SUM(affects_nation IS NOT NULL) AS has_nation,
       SUM(min_rating IS NOT NULL) AS has_min_rating
FROM events
GROUP BY event_type;

-- Query 3: promo_effects coverage: one row per promo and card group
SELECT promo_key, card_group, COUNT(*) AS n_days,
       MIN(day_offset) AS first_day, MAX(day_offset) AS last_day,
       ROUND(MIN(effect_pct), 1) AS min_effect, ROUND(MAX(effect_pct), 1) AS max_effect
FROM promo_effects
GROUP BY promo_key, card_group
ORDER BY promo_key, card_group;

-- Query 4: a sample of the day-by-day path for one promo
SELECT promo_key, card_group, day_offset, effect_pct
FROM promo_effects
WHERE promo_key = (SELECT MIN(promo_key) FROM promo_effects)
  AND day_offset BETWEEN -3 AND 7
ORDER BY card_group, day_offset;
