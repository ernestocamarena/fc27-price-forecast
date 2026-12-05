import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "fc27.db"
SCHEMA_PATH = ROOT / "schema.sql"

PLAYER_COLUMNS = [
    "card_id", "player_name", "rating", "position", "card_type",
    "league", "nation", "club",
    "pace", "shooting", "passing", "dribbling", "defending", "physical",
    "skill_moves", "weak_foot", "release_date",
]


def get_connection():
    """Open a connection to the project database (creates the file if missing)."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables from schema.sql. Safe to run repeatedly."""
    with get_connection() as conn:
        conn.executescript(SCHEMA_PATH.read_text())
    print(f"Database ready at {DB_PATH}")


def save_player(conn, player, playstyles):
    """Insert or update one card and replace its playstyles, all-or-nothing."""
    columns = ", ".join(PLAYER_COLUMNS)
    placeholders = ", ".join(f":{c}" for c in PLAYER_COLUMNS)
    updates = ", ".join(f"{c} = excluded.{c}" for c in PLAYER_COLUMNS if c != "card_id")

    with conn:
        conn.execute(
            f"INSERT INTO players ({columns}) VALUES ({placeholders}) "
            f"ON CONFLICT(card_id) DO UPDATE SET {updates}",
            player,
        )
        conn.execute("DELETE FROM player_playstyles WHERE card_id = ?", (player["card_id"],))
        conn.executemany(
            "INSERT INTO player_playstyles (card_id, playstyle, tier) "
            "VALUES (:card_id, :playstyle, :tier)",
            playstyles,
        )


if __name__ == "__main__":
    init_db()