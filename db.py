"""
db.py
-----
Persistent storage layer using SQLite — Python ki built-in `sqlite3` module
se (koi external database install nahi karni padti, ek hi .db file mein
sab kuch save ho jata hai).

Pehle watchlist sirf `st.session_state` mein thi — matlab app restart hote
hi gayab ho jati thi. Ab yahan disk pe permanently save hoti hai.

=== SQL ke basics jo yahan use ho rahe hain (low-level explanation) ===

1. CREATE TABLE IF NOT EXISTS — table banao agar pehle se nahi hai
2. INSERT OR IGNORE — row add karo, agar already exists (duplicate) to
   silently skip kar do (crash mat karo)
3. DELETE FROM ... WHERE — matching row(s) hatao
4. SELECT ... FROM ... ORDER BY — data padho, sorted order mein

Har function apna khud ka connection kholta aur band karta hai (`with
sqlite3.connect(...) as conn:`) — ye Python ka context-manager pattern hai,
guarantee karta hai ki connection properly close ho, chahe error aaye ya na aaye.
"""

from __future__ import annotations
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).parent / "stocklens.db"


def init_db():
    """
    App start hote hi ek baar call hota hai. Table schema:

        watchlist
        ---------
        symbol      TEXT PRIMARY KEY   -- e.g. "TCS" (PRIMARY KEY = duplicate
                                            symbol dobara insert nahi ho sakta)
        added_at    REAL               -- unix timestamp (time.time()) jab add hua

    PRIMARY KEY ka matlab: database khud ensure karta hai ki same symbol
    do baar table mein na ho — humein khud duplicate-check code likhne ki
    zaroorat nahi (database engine ye guarantee free mein deta hai).
    """
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS watchlist (
                symbol TEXT PRIMARY KEY,
                added_at REAL NOT NULL
            )
        """)
        conn.commit()


def add_symbol(symbol: str):
    symbol = symbol.strip().upper()
    with sqlite3.connect(DB_PATH) as conn:
        # "INSERT OR IGNORE": agar symbol already table mein hai (PRIMARY KEY
        # clash), SQLite silently ignore kar dega is insert ko — koi exception
        # nahi aayegi, koi duplicate row bhi nahi banegi.
        conn.execute(
            "INSERT OR IGNORE INTO watchlist (symbol, added_at) VALUES (?, ?)",
            (symbol, time.time()),
        )
        conn.commit()


def remove_symbol(symbol: str):
    symbol = symbol.strip().upper()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol,))
        conn.commit()


def get_all_symbols() -> list[str]:
    """Sabse naye-added symbol sabse upar (added_at DESC = descending, sabse bada number pehle)."""
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute("SELECT symbol FROM watchlist ORDER BY added_at DESC")
        return [row[0] for row in cursor.fetchall()]


def is_in_watchlist(symbol: str) -> bool:
    symbol = symbol.strip().upper()
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute("SELECT 1 FROM watchlist WHERE symbol = ?", (symbol,))
        return cursor.fetchone() is not None


# ---------------------------------------------------------------------------
# Why parameterized queries (the "?" placeholders) instead of f-strings?
# ---------------------------------------------------------------------------
# NEVER write: conn.execute(f"DELETE FROM watchlist WHERE symbol = '{symbol}'")
# Ye SQL INJECTION ka classic attack surface hai — agar symbol mein koi
# malicious string ho (e.g. "TCS'; DROP TABLE watchlist; --"), to poori
# table delete ho sakti hai. "?" placeholders use karne pe SQLite khud
# value ko safely escape karta hai — value kabhi SQL code ki tarah treat
# nahi hoti, hamesha plain data ki tarah treat hoti hai. Isliye upar har
# query mein `(symbol,)` tuple `?` ke saath pass kiya gaya hai, string
# concatenation kabhi nahi.
