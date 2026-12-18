-- Data-quality check 1: overview of every table (read-only)

-- 1. Which tables actually exist in the live database (may differ from schema.sql)
SELECT name, type
FROM sqlite_master
WHERE type IN ('table', 'view')
ORDER BY name;

-- 2. Row counts per table
SELECT 'players' AS tbl, COUNT(*) AS n_rows FROM players
UNION ALL SELECT 'playstyles', COUNT(*) FROM playstyles
UNION ALL SELECT 'player_playstyles', COUNT(*) FROM player_playstyles
UNION ALL SELECT 'price_daily', COUNT(*) FROM price_daily
UNION ALL SELECT 'price_hourly', COUNT(*) FROM price_hourly
UNION ALL SELECT 'price_snapshots', COUNT(*) FROM price_snapshots
UNION ALL SELECT 'price_ranges', COUNT(*) FROM price_ranges
UNION ALL SELECT 'events', COUNT(*) FROM events
UNION ALL SELECT 'promo_effects', COUNT(*) FROM promo_effects;

-- 3. Date range and number of distinct cards in each price table
SELECT 'price_daily' AS tbl, MIN(price_date) AS first_day, MAX(price_date) AS last_day,
       COUNT(DISTINCT card_id) AS n_cards
FROM price_daily
UNION ALL
SELECT 'price_hourly', MIN(price_hour), MAX(price_hour), COUNT(DISTINCT card_id)
FROM price_hourly
UNION ALL
SELECT 'price_snapshots', MIN(snapshot_date), MAX(snapshot_date), COUNT(DISTINCT card_id)
FROM price_snapshots
UNION ALL
SELECT 'price_ranges', MIN(effective_date), MAX(effective_date), COUNT(DISTINCT card_id)
FROM price_ranges;
