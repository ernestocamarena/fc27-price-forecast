import re
import time
import xml.etree.ElementTree as ET

import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) fc27-price-forecast student project"
}
SITEMAP_INDEX = "https://www.futbin.com/sitemap_index.xml"
PLAYER_URL_PATTERN = re.compile(r"^https://www\.futbin\.com/27/player/(\d+)/([^/]+)/?$")


def fetch_xml(url):
    """Download an XML file and return it parsed."""
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return ET.fromstring(response.content)


def get_player_sitemaps():
    """Find every FC 27 player sitemap listed in FUTBIN's sitemap index."""
    root = fetch_xml(SITEMAP_INDEX)
    urls = [loc.text.strip() for loc in root.iterfind(".//{*}loc")]
    return [u for u in urls if "/27/player/" in u]


def get_player_urls():
    """Return {card_id: url} for every FC 27 player page, skipping /evolutions pages."""
    players = {}
    for sitemap_url in get_player_sitemaps():
        print(f"Reading {sitemap_url}")
        root = fetch_xml(sitemap_url)
        for loc in root.iterfind(".//{*}loc"):
            url = loc.text.strip()
            match = PLAYER_URL_PATTERN.match(url)
            if match:
                card_id = int(match.group(1))
                players[card_id] = url
        time.sleep(2)
    return players


if __name__ == "__main__":
    players = get_player_urls()
    print(f"Found {len(players)} player pages")
    for card_id, url in list(players.items())[:5]:
        print(card_id, url)