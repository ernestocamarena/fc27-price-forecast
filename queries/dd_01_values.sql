-- Data dictionary lookups (read-only)

-- Query 1: where event rows came from, by event type
SELECT source, event_type, COUNT(*) AS n_rows
FROM events
GROUP BY source, event_type
ORDER BY source, event_type;

-- Query 2: card types, most common first, with how many cards each
SELECT card_type, COUNT(*) AS n_cards
FROM players
GROUP BY card_type
ORDER BY n_cards DESC
LIMIT 15;

-- Query 3: how many distinct card types and positions exist
SELECT COUNT(DISTINCT card_type) AS n_card_types, COUNT(DISTINCT position) AS n_positions
FROM players;
