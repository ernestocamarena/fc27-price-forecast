-- Data-quality check 2: when was each daily price scraped, and is any day partial? (read-only)

-- 1. How many cards have a price on each of the last 15 days,
--    and on how many of those rows the scrape happened ON that same day (= day not finished yet)
SELECT price_date,
       COUNT(*)                                               AS n_cards,
       SUM(date(scraped_at) = price_date)                     AS scraped_same_day,
       SUM(date(scraped_at) > price_date)                     AS scraped_after,
       SUM(date(scraped_at) < price_date)                     AS scraped_before
FROM price_daily
WHERE price_date >= '2026-11-26'
GROUP BY price_date
ORDER BY price_date;

-- 2. Which scrape runs wrote price_daily rows (one row per scrape date)
SELECT date(scraped_at) AS scrape_day,
       COUNT(*)          AS rows_written,
       COUNT(DISTINCT card_id) AS cards,
       MIN(price_date)   AS earliest_price_date,
       MAX(price_date)   AS latest_price_date
FROM price_daily
GROUP BY scrape_day
ORDER BY scrape_day;
