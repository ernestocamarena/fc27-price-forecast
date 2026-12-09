from datetime import datetime

from bs4 import BeautifulSoup

PROMO_CALENDAR_URL = "https://www.futbin.com/27/promo-calendar"


def pct_to_float(text):
    """'+14.6%' -> 14.6, '−3.0%' -> -3.0 (FUTBIN uses a real minus sign, not a hyphen)."""
    text = text.strip().replace("\u2212", "-").replace("%", "").replace("+", "")
    return float(text)


def day_label_to_offset(label):
    """'Day −7' -> -7, 'Release day' -> 0, 'Day +28' -> 28."""
    if label.strip().lower() == "release day":
        return 0
    return int(label.replace("Day", "").replace("\u2212", "-").replace("+", "").strip())


def parse_promo_calendar(html, today):
    """Return (event_rows, effect_rows) from FUTBIN's promo calendar page (console effects only)."""
    soup = BeautifulSoup(html, "html.parser")
    events, effects = [], []

    for marker in soup.select("button.promo-calendar-marker"):
        promo_key = marker["data-promo-event"]
        # aria-label looks like "TOTY, Fri 15 Jan 2027, projected: same weekday, a year later"
        name, date_text, status_text = [part.strip() for part in marker["aria-label"].split(",", 2)]
        event_date = datetime.strptime(date_text, "%a %d %b %Y").strftime("%Y-%m-%d")
        status = "released" if status_text.startswith("released") else "projected"
        events.append({
            "event_date": event_date,
            "event_type": "promo_calendar",
            "event_name": name,
            "promo_key": promo_key,
            "status": status,
            # A released promo was known on its release day; a projection is known from today on
            "announced_date": event_date if status == "released" else today,
            "source": "promo_calendar",
        })

    for row in soup.select("tr.promo-calendar-row"):
        promo_key = row["data-promo-event"]
        table = row.select_one("div.platform-ps-only table.promo-calendar-effect-table")
        if table is None:
            continue
        for line in table.select("tbody tr"):
            # e.g. "Older promo cards (FC 26)"; FUTBIN uses a non-breaking space, so swap it for a normal one.
            # The game stays in the name because a released promo also gets an "(FC 27)" row.
            card_group = line.select_one("th").get_text(strip=True).replace("\xa0", " ")
            for point in line.select(".promo-calendar-sparkline-point"):
                effects.append({
                    "promo_key": promo_key,
                    "card_group": card_group,
                    "day_offset": day_label_to_offset(point["data-day"]),
                    "effect_pct": pct_to_float(point["data-value"]),
                })

    return events, effects


if __name__ == "__main__":
    # Quick test: download the promo calendar and print what the parser finds (no database writes)
    import requests

    from scrape_players import HEADERS

    response = requests.get(PROMO_CALENDAR_URL, headers=HEADERS, timeout=30)
    response.raise_for_status()
    today = datetime.now().strftime("%Y-%m-%d")
    events, effects = parse_promo_calendar(response.text, today)

    print(f"{len(events)} promos:")
    for e in events:
        print(f"   {e['event_date']}  {e['event_name']:<20} {e['status']:<10} known from {e['announced_date']}")
    print(f"{len(effects)} effect points. Day +1 / +7 / +28 for each promo and card group:")
    for e in effects:
        if e["day_offset"] in (1, 7, 28):
            print(f"   {e['promo_key']:<16} {e['card_group']:<26} day {e['day_offset']:>2}: {e['effect_pct']:+.1f}%")