import argparse
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from db import get_connection, save_prices
from parse_history import parse_price_history
from parse_price import parse_console_price
from scrape_players import HEADERS, get_player_urls

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "logs"
FAILED_HTML_DIR = ROOT / "data" / "raw" / "failed_prices"

MIN_WAIT = 1.5
MAX_CONSECUTIVE_FAILS = 5

BASE_TYPES = ("Gold Non Rare", "Silver Non Rare", "Bronze Non Rare")

# Which cards each tier covers
TIER_QUERIES = {
    # High-rated base cards plus every special card: the ones that actually move
    "daily": f"""
        SELECT card_id FROM players
        WHERE rating >= 82 OR card_type NOT IN {BASE_TYPES}
    """,
    # Everything else, split into 7 slices by card_id; each night takes one slice,
    # so every weekly card is visited once a week
    "weekly": f"""
        SELECT card_id FROM players
        WHERE rating < 82 AND card_type IN {BASE_TYPES}
          AND card_id % 7 = :slice
    """,
    "all": "SELECT card_id FROM players",
}


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=4, max=60), reraise=True)
def fetch_main_page(url):
    """Download a player's main page (it holds the price box and the price graphs)."""
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.text


def main():
    parser = argparse.ArgumentParser(description="Scrape console prices from FUTBIN.")
    parser.add_argument("--tier", choices=TIER_QUERIES, default="daily", help="which cards to scrape")
    parser.add_argument("--limit", type=int, help="only process this many cards (for testing)")
    parser.add_argument("--refresh", action="store_true", help="re-scrape cards already done today")
    args = parser.parse_args()

    # One date for the whole run, even if it crosses midnight; exact times in UTC
    snapshot_date = datetime.now().strftime("%Y-%m-%d")

    LOG_DIR.mkdir(exist_ok=True)
    FAILED_HTML_DIR.mkdir(parents=True, exist_ok=True)
    fail_log = LOG_DIR / f"failed_prices_{snapshot_date}.txt"

    conn = get_connection()
    weekly_slice = datetime.now().weekday()  # Monday = 0 ... Sunday = 6
    tier_ids = {row[0] for row in conn.execute(TIER_QUERIES[args.tier], {"slice": weekly_slice})}

    if not args.refresh:
        done = {row[0] for row in conn.execute(
            "SELECT card_id FROM price_snapshots WHERE snapshot_date = ?", (snapshot_date,))}
        tier_ids -= done
        print(f"Skipping {len(done)} cards already scraped on {snapshot_date}")

    urls = get_player_urls()
    todo = sorted((cid, urls[cid]) for cid in tier_ids if cid in urls)
    if args.limit:
        todo = todo[: args.limit]
    label = f"{args.tier} (slice {weekly_slice})" if args.tier == "weekly" else args.tier
    print(f"Tier '{label}': {len(todo)} cards to scrape for {snapshot_date}")

    saved = failed = consecutive_fails = 0
    start = time.time()

    for i, (card_id, url) in enumerate(todo, start=1):
        html = None
        try:
            html = fetch_main_page(url)
            snapshot = parse_console_price(html, card_id)
            daily, hourly = parse_price_history(html, card_id)
            scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            save_prices(conn, snapshot, daily, hourly, snapshot_date, scraped_at)
            saved += 1
            consecutive_fails = 0
        except Exception as error:
            failed += 1
            consecutive_fails += 1
            with open(fail_log, "a", encoding="utf-8") as f:
                f.write(f"{card_id}\t{url}\t{type(error).__name__}: {error}\n")
            if html is not None:
                (FAILED_HTML_DIR / f"{card_id}.html").write_text(html, encoding="utf-8")
            if consecutive_fails >= MAX_CONSECUTIVE_FAILS:
                print(f"Stopping: {consecutive_fails} failures in a row. Check {fail_log}")
                break

        if i % 50 == 0 or i == len(todo):
            minutes = (time.time() - start) / 60
            print(f"{i}/{len(todo)} done | saved {saved} | failed {failed} | {minutes:.1f} min")

        time.sleep(MIN_WAIT + random.uniform(0, 1))

    conn.close()
    print(f"Finished. Saved {saved}, failed {failed}.")
    if failed:
        print(f"Failures are listed in {fail_log}")


if __name__ == "__main__":
    main()