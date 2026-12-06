import re

from bs4 import BeautifulSoup


def coins_to_int(text):
    """'28,500' -> 28500, '1.2M' -> 1200000, '45K' -> 45000, anything else -> None."""
    text = (text or "").strip().upper().replace(",", "")
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([KM]?)", text)
    if not match:
        return None
    number, suffix = float(match.group(1)), match.group(2)
    multiplier = {"": 1, "K": 1_000, "M": 1_000_000}[suffix]
    value = int(round(number * multiplier))
    return value if value > 0 else None


def parse_console_price(html, card_id):
    """Return the console price, EA's price range and FUTBIN's recent prices for one card."""
    soup = BeautifulSoup(html, "html.parser")

    # FUTBIN puts console and PC in separate boxes; console is marked "platform-ps-only"
    box = soup.select_one(f'div.price-box.platform-ps-only[data-id="{card_id}"]')
    if box is None:
        # No console market for this card (e.g. an untradeable reward version): record no price
        return {"card_id": card_id, "price": None, "min_price": None, "max_price": None, "recent_prices": []}
    lowest = box.select_one(".lowest-price-1")
    price = coins_to_int(lowest.get_text()) if lowest else None

    range_match = re.search(r"Price Range:\s*([\d,]+)\s*-\s*([\d,]+)", box.get_text(" ", strip=True))
    min_price = coins_to_int(range_match.group(1)) if range_match else None
    max_price = coins_to_int(range_match.group(2)) if range_match else None

    graph = box.select_one(".price-box-background-graph")
    recent = graph.get("data-recent-prices", "") if graph else ""
    recent_prices = [coins_to_int(p) for p in recent.split(",") if p.strip()]

    return {
        "card_id": card_id,
        "price": price,
        "min_price": min_price,
        "max_price": max_price,
        "recent_prices": recent_prices,
    }


if __name__ == "__main__":
    # Quick test: download Haaland's page and print his console price (no database writes)
    from pprint import pprint

    import requests

    from scrape_players import HEADERS

    url = "https://www.futbin.com/27/player/1/erling-haaland/stats"
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    pprint(parse_console_price(response.text, 1), sort_dicts=False)