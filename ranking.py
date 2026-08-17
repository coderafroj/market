"""
ranking.py
----------
Screener ke results ko "Top Picks" leaderboard mein rank karne ka logic.

BOHOT ZAROORI BAAT (padho, code samajhne se pehle):
Ye module koi price-prediction ya "future mein ye stock badhega" wala kaam
NAHI karta. Ye sirf ek **multi-key sort** hai — jo companies tumhare configured
transparent criteria (metrics.py ka Quality Score) pe *aaj* sabse zyada
checks pass karti hain, unhe upar dikhata hai. Ye ek library book ko author
ke naam se sort karne jaisa hai — koi "prediction", koi "AI judgement" nahi,
sirf deterministic comparison.

=== Algorithm: Multi-key stable sort ===

Har row do keys se compare hoti hai:
  1. PRIMARY KEY   -> Score % (jitna zyada, utna upar)
  2. TIE-BREAKER    -> jab 2 companies ka Score % SAME ho, unhe P/E se todo
                        (lower P/E = "cheaper" pe pehle, ek Graham-style bias)

Python ka built-in `sorted()` **Timsort** algorithm use karta hai (O(n log n)),
jo "stable" hota hai — matlab agar 2 items ki dono keys equal hain, unka
original relative order preserved rehta hai. Hum isko manually tuple-key
ke through 2 criteria pe sort karne ke liye use karte hain:

    sorted(rows, key=lambda r: (-score, pe_or_infinity))

`-score` isliye taaki descending order mile (Python sort by default
ascending hota hai; negative karne se "highest score first" ban jata hai).
`pe_or_infinity` — agar P/E missing hai (None), use "infinity" treat karte
hain taaki wo list ke end mein chala jaye (missing data ko "best" nahi
maanna chahiye).
"""

from __future__ import annotations
import math


def rank_top_picks(rows: list[dict], top_n: int = 5, min_score_pct: float = 60.0) -> list[dict]:
    """
    rows: Screener se aaye hue dicts (Symbol, Name, Score %, P/E, ...)
    min_score_pct: Isse kam score wali companies leaderboard mein hi nahi
                    aayengi — ye ek quality floor hai (default 60%: kam se
                    kam 60% checks pass hone chahiye).
    top_n: Kitni companies dikhani hain.

    Returns: sorted list, best-first, saath mein har item mein "Rank" key
             add ho jati hai (1, 2, 3, ...).
    """
    # Step 1: quality floor apply karo — sirf min_score_pct se upar wali rakho
    eligible = [r for r in rows if r.get("Score %") is not None and r["Score %"] >= min_score_pct]

    # Step 2: multi-key sort
    def sort_key(r):
        score = r.get("Score %", 0)
        pe = r.get("P/E")
        pe_for_sort = pe if pe is not None and pe > 0 else math.inf  # missing/invalid P/E => sabse peeche
        return (-score, pe_for_sort)  # primary: score descending, secondary: P/E ascending

    ranked = sorted(eligible, key=sort_key)

    # Step 3: top_n kaato aur Rank number add karo
    top = ranked[:top_n]
    for i, item in enumerate(top, start=1):
        item["Rank"] = i

    return top


def explain_ranking(item: dict) -> str:
    """Har top-pick ke liye ek human-readable, fully-traceable explanation string."""
    return (
        f"#{item.get('Rank')} {item.get('Symbol')} — "
        f"Score {item.get('Score %')}% (primary sort key), "
        f"P/E {item.get('P/E', 'N/A')} (tie-breaker, lower preferred)."
    )
