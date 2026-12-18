-- Data-quality check 5: what kinds of events exist, and when (read-only)

-- 1. Event types: how many, date range, and how many are projected (future, not yet happened)
SELECT event_type, source, status,
       COUNT(*)        AS events,
       MIN(event_date) AS first_date,
       MAX(event_date) AS last_date
FROM events
GROUP BY event_type, source, status
ORDER BY first_date;

-- 2. A few example rows of each type inside the price window
SELECT event_date, event_time_utc, event_type, event_name, promo_key, card_count, announced_date
FROM events
WHERE event_date BETWEEN '2026-11-15' AND '2026-12-10'
ORDER BY event_date;
