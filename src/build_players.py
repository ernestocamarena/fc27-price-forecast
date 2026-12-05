import argparse
import random
import time
from datetime import datetime
from pathlib import Path

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from db import get_connection, save_player
from parse_player import parse_player_page
from scrape_players import HEADERS, get_player_urls

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "logs"
FAILED_HTML_DIR = ROOT / "data" / "raw" / "failed"

MIN_WAIT = 1.5             # seconds between pages
MAX_CONSECUTIVE_FAILS = 5  # stop if this many cards in a row fail (probably blocked)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=2, min=4, max=60), reraise=True)
def fetch_stats_page(url):
    """Download a player's /stats page, retrying up to 3 times with growing waits."""
    response = requests.get(url + "/stats", headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.text


def already_saved_ids(conn):
    """card_ids already in the players table, so a restarted run can skip them."""
    return {row[0] for row in conn.execute("SELECT card_id FROM players")}


def main():
    parser = argparse.ArgumentParser(description="Build the players table from FUTBIN.")
    parser.add_argument("--limit", type=int, help="only process this many cards (for testing)")
    parser.add_argument("--refresh", action="store_true", help="re-scrape cards already saved")
    args = parser.parse_args()

    LOG_DIR.mkdir(exist_ok=True)
    FAILED_HTML_DIR.mkdir(parents=True, exist_ok=True)
    fail_log = LOG_DIR / f"failed_players_{datetime.now():%Y-%m-%d}.txt"

    conn = get_connection()
    urls = get_player_urls()

    if not args.refresh:
        done = already_saved_ids(conn)
        urls = {cid: url for cid, url in urls.items() if cid not in done}
        print(f"Skipping {len(done)} cards already saved")

    todo = sorted(urls.items())
    if args.limit:
        todo = todo[: args.limit]
    print(f"Cards to process: {len(todo)}")

    saved = failed = consecutive_fails = 0
    start = time.time()

    for i, (card_id, url) in enumerate(todo, start=1):
        html = None
        try:
            html = fetch_stats_page(url)
            player, playstyles = parse_player_page(html, card_id)
            save_player(conn, player, playstyles)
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