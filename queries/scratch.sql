-- 1. How many cards are saved so far?
SELECT COUNT(*) AS cards_saved
FROM players;

-- 2. Cards with a missing field (should return nothing)
SELECT card_id, player_name, league, club, nation, skill_moves, weak_foot, release_date
FROM players
WHERE league IS NULL OR club IS NULL OR nation IS NULL
   OR skill_moves IS NULL OR weak_foot IS NULL OR release_date IS NULL;

-- 3. How many cards of each type
SELECT card_type, COUNT(*) AS cards
FROM players
GROUP BY card_type
ORDER BY cards DESC;

-- 4. Each card's playstyle count, split by tier
SELECT p.card_id,
       p.player_name,
       p.rating,
       COUNT(pp.playstyle)                               AS total_playstyles,
       SUM(CASE WHEN pp.tier = 'gold' THEN 1 ELSE 0 END) AS gold_playstyles
FROM players p
LEFT JOIN player_playstyles pp ON pp.card_id = p.card_id
GROUP BY p.card_id
ORDER BY p.rating DESC
LIMIT 20;


SELECT
    CASE
        WHEN rating >= 82
          OR card_type NOT IN ('Gold Non Rare', 'Silver Non Rare', 'Bronze Non Rare')
        THEN 'daily'
        ELSE 'weekly'
    END AS tier,
    COUNT(*) AS cards
FROM players
GROUP BY tier;