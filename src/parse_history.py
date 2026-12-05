import json
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

DAILY_SELECTOR = "div.price-graph-daily-tab div.highcharts-graph-wrapper.platform-ps-only"
HOURLY_SELECTOR = "div.price-graph-tab-2.full-width-mobile-box div.highcharts-graph-wrapper.platform-ps-only"


def read_series(soup, selector):
    """Return the [[timestamp_ms, price], ...] list stored in a graph's data-ps-data attribute."""
    graph = soup.select_one(selector)
    if graph is None or not graph.get("data-ps-data"):
        return []
    return json.loads(graph["data-ps-data"])


def parse_price_history(html, card_id):
    """Return (daily_rows, hourly_rows) of console prices from a FUTBIN main player page."""
    soup = BeautifulSoup(html, "html.parser")

    # Daily averages: FUTBIN stamps each day at UK midnight (23:00 or 00:00 UTC),
    # so shifting by 12 hours and taking the date gives the right calendar day either way
    daily = []
    for timestamp_ms, price in read_series(soup, DAILY_SELECTOR):
        moment = datetime.fromtimestamp(timestamp_ms / 1000, timezone.utc) + timedelta(hours=12)
        daily.append({
            "card_id": card_id,
            "price_date": moment.strftime("%Y-%m-%d"),
            "avg_price": int(round(price)),
        })

    # Hourly prices for the last ~2 weeks, kept as exact UTC times
    hourly = []
    for timestamp_ms, price in read_series(soup, HOURLY_SELECTOR):
        moment = datetime.fromtimestamp(timestamp_ms / 1000, timezone.utc)
        hourly.append({
            "card_id": card_id,
            "price_hour": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "price": int(round(price)),
        })

    return daily, hourly


if __name__ == "__main__":
    # Quick test: download Haaland's main page and print a summary (no database writes)
    import requests

    from scrape_players import HEADERS

    url = "https://www.futbin.com/27/player/1/erling-haaland"
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    daily, hourly = parse_price_history(response.text, 1)

    print(f"Daily averages: {len(daily)} days, {daily[0]['price_date']} to {daily[-1]['price_date']}")
    for row in daily[:3] + daily[-3:]:
        print("  ", row["price_date"], row["avg_price"])
    print(f"Hourly prices: {len(hourly)} hours, {hourly[0]['price_hour']} to {hourly[-1]['price_hour']}")
    for row in hourly[-3:]:
        print("  ", row["price_hour"], row["price"])