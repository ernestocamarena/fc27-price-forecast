SELECT event_type,
       source,
       COUNT(*)        AS events,
       MIN(event_date) AS first_date,
       MAX(event_date) AS last_date
FROM events
GROUP BY event_type, source
ORDER BY first_date;