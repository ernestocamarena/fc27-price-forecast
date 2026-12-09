 -- 
CREATE TABLE IF NOT EXISTS players (
    card_id        INTEGER PRIMARY KEY,
    player_name    TEXT NOT NULL,
    rating         INTEGER,
    position       TEXT,
    card_type      TEXT,
    league         TEXT,
    nation         TEXT,
    club           TEXT,
    pace           INTEGER,
    shooting       INTEGER,
    passing        INTEGER,
    dribbling      INTEGER,
    defending      INTEGER,
    physical       INTEGER,
    skill_moves    INTEGER,
    weak_foot      INTEGER,
    release_date   TEXT
);

CREATE TABLE IF NOT EXISTS playstyles (
    name      TEXT PRIMARY KEY,
    category  TEXT NOT NULL
);

INSERT OR IGNORE INTO playstyles (name, category) VALUES
    ('Acrobatics', 'Scoring'),
    ('Chip Shot', 'Scoring'),
    ('Dead Ball', 'Scoring'),
    ('Finesse Shot', 'Scoring'),
    ('Gamechanger', 'Scoring'),
    ('Low Driven Shot', 'Scoring'),
    ('Power Shot', 'Scoring'),
    ('Precision Header', 'Scoring'),
    ('Incisive Pass', 'Passing'),
    ('Inventive', 'Passing'),
    ('Long Ball Pass', 'Passing'),
    ('Pinged Pass', 'Passing'),
    ('Tiki Taka', 'Passing'),
    ('Whipped Pass', 'Passing'),
    ('First Touch', 'Ball Control'),
    ('Press Proven', 'Ball Control'),
    ('Rapid', 'Ball Control'),
    ('Technical', 'Ball Control'),
    ('Trickster', 'Ball Control'),
    ('Aerial Fortress', 'Defending'),
    ('Anticipate', 'Defending'),
    ('Block', 'Defending'),
    ('Intercept', 'Defending'),
    ('Jockey', 'Defending'),
    ('Slide Tackle', 'Defending'),
    ('Bruiser', 'Physical'),
    ('Enforcer', 'Physical'),
    ('Long Throw', 'Physical'),
    ('Quick Step', 'Physical'),
    ('Relentless', 'Physical'),
    ('1v1 Close Down', 'Goalkeeper'),
    ('Cross Claimer', 'Goalkeeper'),
    ('Deflector', 'Goalkeeper'),
    ('Far Reach', 'Goalkeeper'),
    ('Far Throw', 'Goalkeeper'),
    ('Footwork', 'Goalkeeper');

CREATE TABLE IF NOT EXISTS player_playstyles (
    card_id    INTEGER NOT NULL,
    playstyle  TEXT NOT NULL,
    tier       TEXT NOT NULL CHECK (tier IN ('silver', 'gold')),
    PRIMARY KEY (card_id, playstyle),
    FOREIGN KEY (card_id)   REFERENCES players(card_id),
    FOREIGN KEY (playstyle) REFERENCES playstyles(name)
);

CREATE TABLE IF NOT EXISTS price_snapshots (
    card_id        INTEGER NOT NULL,
    snapshot_date  TEXT NOT NULL,
    price          INTEGER,
    scraped_at     TEXT NOT NULL,
    PRIMARY KEY (card_id, snapshot_date),
    FOREIGN KEY (card_id) REFERENCES players(card_id)
);

CREATE TABLE IF NOT EXISTS events (
    event_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    event_date      TEXT NOT NULL,
    event_time_utc  TEXT,
    event_type      TEXT NOT NULL,
    event_name      TEXT NOT NULL,
    promo_key       TEXT,
    status          TEXT NOT NULL DEFAULT 'released'
                    CHECK (status IN ('released', 'projected')),
    card_count      INTEGER,
    announced_date  TEXT,
    source          TEXT NOT NULL,
    affects_league  TEXT,
    affects_nation  TEXT,
    min_rating      INTEGER,
    UNIQUE (event_date, event_type, event_name)
);

CREATE TABLE IF NOT EXISTS promo_effects (
    promo_key   TEXT NOT NULL,
    card_group  TEXT NOT NULL,
    day_offset  INTEGER NOT NULL,
    effect_pct  REAL NOT NULL,
    PRIMARY KEY (promo_key, card_group, day_offset)
);

CREATE TABLE IF NOT EXISTS price_ranges (
    card_id        INTEGER NOT NULL,
    effective_date TEXT NOT NULL,
    min_price      INTEGER,
    max_price      INTEGER,
    PRIMARY KEY (card_id, effective_date)
);

CREATE INDEX IF NOT EXISTS idx_snap_date ON price_snapshots(snapshot_date);


CREATE TABLE IF NOT EXISTS price_daily (
    card_id     INTEGER NOT NULL,
    price_date  TEXT NOT NULL,
    avg_price   INTEGER NOT NULL,
    scraped_at  TEXT NOT NULL,
    PRIMARY KEY (card_id, price_date),
    FOREIGN KEY (card_id) REFERENCES players(card_id)
);

CREATE TABLE IF NOT EXISTS price_hourly (
    card_id     INTEGER NOT NULL,
    price_hour  TEXT NOT NULL,
    price       INTEGER NOT NULL,
    PRIMARY KEY (card_id, price_hour),
    FOREIGN KEY (card_id) REFERENCES players(card_id)
);

CREATE INDEX IF NOT EXISTS idx_daily_date ON price_daily(price_date);