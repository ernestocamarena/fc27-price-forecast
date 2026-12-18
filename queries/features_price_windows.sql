-- Price features per card per day, built with SQL window functions.
-- Runs on an in-memory copy of price_daily_clean (table "daily"), never on fc27.db.
--
-- How the window works: PARTITION BY card_id restarts the calculation for every card,
-- ORDER BY price_date walks through that card's days in order. Every card's days are
-- consecutive (checked in dq_03), so "1 row back" always means "1 day back".
--
-- Backward-looking columns (LAG, rows PRECEDING) only use today and earlier: safe as features.
-- Forward-looking columns (LEAD) look into the future: they are TARGETS only, never features.

SELECT
    card_id,
    price_date,
    log_price,

    -- Days since this card's first sale (1 = first day in the clean data)
    ROW_NUMBER() OVER w                                      AS days_on_market,

    -- Yesterday's and last week's price, and the returns since then
    LAG(log_price, 1) OVER w                                 AS log_price_lag1,
    log_price - LAG(log_price, 1) OVER w                     AS ret_1d,
    log_price - LAG(log_price, 7) OVER w                     AS ret_7d,

    -- 7-day moving average of log price (today + 6 days before); AVG skips missing days
    AVG(log_price) OVER (w ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)   AS ma7_log_price,

    -- How many of the last 7 days had sales (a liquidity signal)
    COUNT(log_price) OVER (w ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS traded_days_7d,

    -- TARGETS: future log returns 1, 3 and 7 days ahead (NULL past the card's last day)
    LEAD(log_price, 1) OVER w - log_price                    AS target_ret_1d,
    LEAD(log_price, 3) OVER w - log_price                    AS target_ret_3d,
    LEAD(log_price, 7) OVER w - log_price                    AS target_ret_7d

FROM daily
WINDOW w AS (PARTITION BY card_id ORDER BY price_date)
ORDER BY card_id, price_date;
