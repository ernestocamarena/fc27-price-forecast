import sqlite3
from pathlib import Path

from db import DB_PATH
from parse_player import parse_player_page

ROOT = Path(__file__).resolve().parent.parent
FAILED_HTML_DIR = ROOT / "data" / "raw" / "failed"

# Read-only: this script only looks, it never changes the database
conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
known = {row[0] for row in conn.execute("SELECT name FROM playstyles")}
conn.close()

for html_file in sorted(FAILED_HTML_DIR.glob("*.html")):
    card_id = int(html_file.stem)
    player, playstyles = parse_player_page(html_file.read_text(encoding="utf-8"), card_id)
    unknown = [p["playstyle"] for p in playstyles if p["playstyle"] not in known]
    print(f"{card_id} {player['player_name']} ({player['position']}, {player['card_type']})")
    print(f"   playstyles: {[p['playstyle'] + ' ' + p['tier'] for p in playstyles]}")
    print(f"   NOT in playstyles table: {unknown}")