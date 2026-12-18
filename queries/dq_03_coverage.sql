-- Data-quality check 3: which cards have prices, which never traded, which went extinct (read-only)

-- 1. Cards with vs. without any daily price, split by scrape tier
--    (daily tier = rating 82+ or any special card; weekly tier = everything else)
SELECT CASE WHEN p.rating >= 82
              OR p.card_type NOT IN ('Gold Non Rare', 'Silver Non Rare', 'Bronze Non Rare')
            THEN 'daily tier' ELSE 'weekly tier' END            AS tier,
       COUNT(*)                                                 AS cards,
       SUM(d.card_id IS NOT NULL)                               AS with_daily_prices,
       SUM(d.card_id IS NULL)                                   AS no_daily_prices
FROM players p
LEFT JOIN (SELECT DISTINCT card_id FROM price_daily) d ON d.card_id = p.card_id
GROUP BY tier;

-- 2. Cards that were scraped (have a snapshot) but have no daily history at all,
--    split by whether FUTBIN showed a console price on the snapshot
SELECT (s.price IS NOT NULL)   AS has_current_price,
       COUNT(DISTINCT s.card_id) AS cards
FROM price_snapshots s
WHERE s.card_id NOT IN (SELECT card_id FROM price_daily)
GROUP BY has_current_price;

-- 3. Suspicious price values in price_daily
SELECT SUM(avg_price <= 0)       AS zero_or_negative,
       SUM(avg_price < 150)      AS below_150_coins,   -- 150 is the lowest bin price on the market
       MIN(avg_price)            AS min_price,
       MAX(avg_price)            AS max_price
FROM price_daily;

-- 4. Where each card's series ends: number of cards whose last daily price falls on each date
SELECT last_date, COUNT(*) AS cards
FROM (SELECT card_id, MAX(price_date) AS last_date FROM price_daily GROUP BY card_id)
GROUP BY last_date
ORDER BY last_date;

-- 5. Gaps: cards with missing days between their first and last daily price
SELECT SUM(n_days < span_days)   AS cards_with_gaps,
       COUNT(*)                  AS cards_total,
       SUM(span_days - n_days)   AS missing_days_total
FROM (SELECT card_id,
             COUNT(*) AS n_days,
             CAST(julianday(MAX(price_date)) - julianday(MIN(price_date)) AS INTEGER) + 1 AS span_days
      FROM price_daily
      GROUP BY card_id);
