import sqlite3
import sys
from pathlib import Path

import pandas as pd

from db import DB_PATH

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FILE = ROOT / "queries" / "scratch.sql"

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 200)
pd.set_option("display.max_rows", 100)


def split_statements(sql):
    """Split a .sql file into separate statements, ignoring blank ones."""
    statements, current = [], ""
    for line in sql.splitlines(keepends=True):
        current += line
        if sqlite3.complete_statement(current):
            statements.append(current.strip())
            current = ""
    if current.strip():
        statements.append(current.strip())
    return [s for s in statements if s.strip().rstrip(";").strip() and not all(
        l.strip().startswith("--") or not l.strip() for l in s.splitlines())]


def main():
    sql_file = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FILE
    statements = split_statements(sql_file.read_text(encoding="utf-8"))

    # Read-only connection: queries here can look but can never change the database
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    for n, statement in enumerate(statements, start=1):
        first_line = next(l for l in statement.splitlines() if l.strip() and not l.strip().startswith("--"))
        print(f"\n--- Query {n}: {first_line.strip()[:80]}")
        try:
            print(pd.read_sql_query(statement, conn).to_string(index=False))
        except Exception as error:
            print(f"Error: {error}")
    conn.close()


if __name__ == "__main__":
    main()