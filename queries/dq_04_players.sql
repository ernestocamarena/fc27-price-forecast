-- Data-quality check 4: player attributes used as model features (read-only)

-- 1. Missing values per column (COUNT(col) skips NULLs, so COUNT(*) - COUNT(col) = number missing)
SELECT COUNT(*)                         AS cards,
       COUNT(*) - COUNT(rating)         AS no_rating,
       COUNT(*) - COUNT(position)       AS no_position,
       COUNT(*) - COUNT(card_type)      AS no_card_type,
       COUNT(*) - COUNT(league)         AS no_league,
       COUNT(*) - COUNT(nation)         AS no_nation,
       COUNT(*) - COUNT(pace)           AS no_pace,
       COUNT(*) - COUNT(physical)       AS no_physical,
       COUNT(*) - COUNT(skill_moves)    AS no_skill_moves,
       COUNT(*) - COUNT(weak_foot)      AS no_weak_foot,
       COUNT(*) - COUNT(release_date)   AS no_release_date
FROM players;

-- 2. Value ranges for the numeric columns
SELECT MIN(rating), MAX(rating), MIN(pace), MAX(pace), MIN(physical), MAX(physical),
       MIN(skill_moves), MAX(skill_moves), MIN(weak_foot), MAX(weak_foot),
       MIN(release_date), MAX(release_date)
FROM players;

-- 3. Positions and how many cards each
SELECT position, COUNT(*) AS cards FROM players GROUP BY position ORDER BY cards DESC;

-- 4. Card types: how many cards, how many still in the frozen price data is checked in Python
SELECT card_type, COUNT(*) AS cards, MIN(release_date) AS first_release, MAX(release_date) AS last_release
FROM players GROUP BY card_type ORDER BY cards DESC;

-- 5. Number of distinct leagues and nations (to decide how to encode them)
SELECT COUNT(DISTINCT league) AS leagues, COUNT(DISTINCT nation) AS nations, COUNT(DISTINCT club) AS clubs
FROM players;

-- 6. Example rows: one goalkeeper and one outfield card, to see what the face stats hold
SELECT * FROM players WHERE position = 'GK' AND rating >= 88 LIMIT 1;
SELECT * FROM players WHERE position = 'ST' AND rating >= 88 LIMIT 1;

-- 7. PlayStyles per card: count of regular (silver) and plus (gold)
SELECT tier, COUNT(*) AS rows, COUNT(DISTINCT card_id) AS cards
FROM player_playstyles GROUP BY tier;
