import requests

from db import get_connection, save_player
from parse_player import parse_player_page
from scrape_players import HEADERS

url = "https://www.futbin.com/27/player/1/erling-haaland/stats"
response = requests.get(url, headers=HEADERS, timeout=30)
response.raise_for_status()

player, playstyles = parse_player_page(response.text, 1)

conn = get_connection()
save_player(conn, player, playstyles)
conn.close()

print(f"Saved {player['player_name']} with {len(playstyles)} playstyles")