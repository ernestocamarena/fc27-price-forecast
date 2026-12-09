from datetime import date, datetime, timedelta

import requests

from db import get_connection
from parse_promo_calendar import PROMO_CALENDAR_URL, parse_promo_calendar
from scrape_players import HEADERS

BASE_TYPES = ("Gold Non Rare", "Silver Non Rare", "Bronze Non Rare")
WAVE_MIN_CARDS = 10                    # 10+ cards of one promo on one day = a pack wave
LAUNCH_DATE = date(2026, 9, 25)        # FC 27 worldwide launch
SCHEDULE_END = date(2027, 7, 31)       # end of the FC 27 season
RIVALS_RESET_TIME_UTC = "06:59"        # Thursday Rivals rewards (from the research doc)

EVENT_COLUMNS = ["event_date", "event_time_utc", "event_type", "event_name", "promo_key",
                 "status", "card_count", "announced_date", "source"]


def events_from_players(conn):
    """One event per promo per day its cards were added, read from the players table."""
    rows = conn.execute(f"""
        SELECT card_type, release_date, COUNT(*) AS cards
        FROM players
        WHERE card_type NOT IN {BASE_TYPES}
          AND release_date IS NOT NULL
        GROUP BY card_type, release_date
    """).fetchall()

    events = []
    for card_type, release_date, cards in rows:
        if card_type == "Team of the Week":
            event_type = "totw"
        elif cards >= WAVE_MIN_CARDS:
            event_type = "promo_wave"
        else:
            event_type = "promo_drop"
        events.append({
            "event_date": release_date, "event_time_utc": None, "event_type": event_type,
            "event_name": card_type, "promo_key": card_type, "status": "released",
            "card_count": cards, "announced_date": release_date, "source": "players",
        })
    return events


def fixed_schedule_events():
    """Launch day plus the weekly Thursday Rivals reset for the whole season."""
    known_from = LAUNCH_DATE.isoformat()
    events = [{
        "event_date": known_from, "event_time_utc": None, "event_type": "launch",
        "event_name": "FC 27 launch", "promo_key": None, "status": "released",
        "card_count": None, "announced_date": known_from, "source": "fixed_schedule",
    }]
    day = LAUNCH_DATE + timedelta(days=(3 - LAUNCH_DATE.weekday()) % 7)   # first Thursday (weekday 3)
    while day <= SCHEDULE_END:
        events.append({
            "event_date": day.isoformat(), "event_time_utc": RIVALS_RESET_TIME_UTC,
            "event_type": "rivals_reset", "event_name": "Rivals rewards reset", "promo_key": None,
            "status": "released", "card_count": None, "announced_date": known_from,
            "source": "fixed_schedule",
        })
        day += timedelta(days=7)
    return events


def replace_source(conn, source, events):
    """Delete one source's rows and insert its fresh ones (other sources are untouched)."""
    conn.execute("DELETE FROM events WHERE source = ?", (source,))
    placeholders = ", ".join(f":{c}" for c in EVENT_COLUMNS)
    conn.executemany(
        f"INSERT INTO events ({', '.join(EVENT_COLUMNS)}) VALUES ({placeholders})",
        events,
    )


def main():
    today = datetime.now().strftime("%Y-%m-%d")

    response = requests.get(PROMO_CALENDAR_URL, headers=HEADERS, timeout=30)
    response.raise_for_status()
    calendar_events, effects = parse_promo_calendar(response.text, today)
    for event in calendar_events:
        event.setdefault("event_time_utc", None)
        event.setdefault("card_count", None)

    conn = get_connection()
    with conn:   # one transaction: everything is replaced together, or nothing is
        player_events = events_from_players(conn)
        schedule_events = fixed_schedule_events()
        replace_source(conn, "players", player_events)
        replace_source(conn, "fixed_schedule", schedule_events)
        replace_source(conn, "promo_calendar", calendar_events)

        conn.execute("DELETE FROM promo_effects")
        conn.executemany(
            "INSERT INTO promo_effects (promo_key, card_group, day_offset, effect_pct) "
            "VALUES (:promo_key, :card_group, :day_offset, :effect_pct)",
            effects,
        )
    conn.close()

    print(f"Loaded {len(player_events)} events from players, "
          f"{len(schedule_events)} from the fixed schedule, "
          f"{len(calendar_events)} from the promo calendar, "
          f"and {len(effects)} promo effect points.")


if __name__ == "__main__":
    main()