import re
from datetime import datetime

from bs4 import BeautifulSoup

# FUTBIN's spelling -> the spelling in your playstyles table
PLAYSTYLE_NAME_FIXES = {
    "Acrobatic": "Acrobatics",
    "Rush Out": "1v1 Close Down",
    "FootWork": "Footwork",
}


def to_int(text):
    """'3' -> 3, '' or None -> None."""
    text = (text or "").strip()
    return int(text) if text.isdigit() else None


def parse_player_page(html, card_id):
    """Read one FUTBIN /stats page and return (player_row, playstyle_rows)."""
    soup = BeautifulSoup(html, "html.parser")

    # The main card on the page (other versions of the player also appear further down)
    card = soup.select_one(f'div.player-card-wrapper[data-id="{card_id}"]')
    if card is None:
        raise ValueError(f"Main card not found for card_id {card_id}")

    # Heading like "FC 27 Gold Non Rare - Erling Haaland"
    heading = soup.find("h2", string=re.compile(r"^FC 27 .+ - "))
    if heading is None:
        raise ValueError(f"Card type heading not found for card_id {card_id}")
    card_type, player_name = heading.get_text(strip=True).replace("FC 27 ", "", 1).split(" - ", 1)

    # Six face stats in card order (PAC SHO PAS DRI DEF PHY; for keepers DIV HAN KIC REF SPD POS)
    face_stats = [to_int(n.get_text()) for n in card.select(".playercard-27-stat-number")][:6]
    face_stats += [None] * (6 - len(face_stats))

    # Weak foot is the first info item that holds the little foot icon
    weak_foot = None
    for item in card.select(".playercard-27-extra-info-basic-item"):
        if item.select_one(".playercard-27-foot-svg"):
            weak_foot = to_int(item.get_text())
            break

    def link_text(pattern):
        for a in soup.find_all("a", href=re.compile(pattern)):
            text = a.get_text(strip=True)
            if text:
                return text
        return None

    added = soup.find(string=re.compile(r"Player card added:"))
    release_date = None
    if added:
        day_month_year = added.split(":", 1)[1].strip()
        release_date = datetime.strptime(day_month_year, "%d-%m-%Y").strftime("%Y-%m-%d")

    player = {
        "card_id": card_id,
        "player_name": player_name,
        "rating": to_int(card.select_one(".playercard-27-rating").get_text()),
        "position": card.select_one(".playercard-27-position").get_text(strip=True),
        "card_type": card_type,
        "league": link_text(r"^/27/players\?league=\d+$"),
        "nation": link_text(r"^/27/players\?nation=\d+$"),
        "club": link_text(r"^/27/players\?club=\d+$"),
        "pace": face_stats[0],
        "shooting": face_stats[1],
        "passing": face_stats[2],
        "dribbling": face_stats[3],
        "defending": face_stats[4],
        "physical": face_stats[5],
        "skill_moves": to_int(card.select_one(".playercard-27-right-skills").get_text()),
        "weak_foot": weak_foot,
        "release_date": release_date,
    }

    # Playstyles: the grid lists all 36; the player's own have the "active" class,
    # and PlayStyle+ (gold) icons live in a "/plus/" image folder
    playstyles = []
    grid = soup.select_one(".playstyles-overview-grid")
    if grid:
        for icon in grid.select("a.playStyle-table-icon.active"):
            name = icon.get_text(strip=True)
            name = PLAYSTYLE_NAME_FIXES.get(name, name)
            is_plus = "%2Fplus%2F" in icon.img.get("src", "")
            playstyles.append({
                "card_id": card_id,
                "playstyle": name,
                "tier": "gold" if is_plus else "silver",
            })

    return player, playstyles


if __name__ == "__main__":
    # Quick test: download Haaland's stats page and print what the parser finds
    from pprint import pprint

    import requests

    from scrape_players import HEADERS

    url = "https://www.futbin.com/27/player/1/erling-haaland/stats"
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    player, playstyles = parse_player_page(response.text, 1)
    pprint(player, sort_dicts=False)
    pprint(playstyles)