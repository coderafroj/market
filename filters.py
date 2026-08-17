"""
filters.py
----------
Screener page ke results ko filter karne ka saara logic yahan hai.

Design choice: har filter function ek list of dicts leta hai aur ek
FILTERED list of dicts return karta hai (input ko modify nahi karta,
naya list banata hai). Ye "pure functions" hain -- same input dega to
hamesha same output, koi side-effect nahi. Isse test karna aur debug
karna dono aasan hote hain.

Screener row ka expected shape (app.py isko banata hai):
    {
        "Symbol": str,
        "Name": str,
        "Sector": str | None,
        "Score %": float,
        "Price (₹)": float | None,
        "P/E": float | None,
        "ROE %": float | None,
        "Debt/Equity": float | None,
        "Rev Growth %": float | None,
        "Market Cap (raw)": float | None,   # raw rupee value, filtering ke liye
    }
"""

from __future__ import annotations
from typing import Optional


def filter_by_sector(rows: list[dict], sector: Optional[str]) -> list[dict]:
    """sector=None ya "All" pass karne pe koi filtering nahi hoti."""
    if not sector or sector == "All":
        return rows
    return [r for r in rows if (r.get("Sector") or "").strip() == sector]


def filter_by_score_range(rows: list[dict], min_pct: float = 0, max_pct: float = 100) -> list[dict]:
    """
    Quality Score % range filter. Example: min_pct=50 matlab sirf wo
    companies dikhao jinhone kam se kam 50% checks pass kiye.
    """
    return [r for r in rows if r.get("Score %") is not None and min_pct <= r["Score %"] <= max_pct]


def filter_by_numeric_range(rows: list[dict], field: str,
                             min_v: Optional[float] = None, max_v: Optional[float] = None) -> list[dict]:
    """
    Generic reusable range filter -- kisi bhi numeric field (P/E, ROE %,
    Debt/Equity, Rev Growth %, waghera) pe use kiya ja sakta hai.
    None values (missing data) filter se automatically excluded ho jaate
    hain -- hum "unknown" ko "matches range" nahi maante, taaki result
    list mein sirf confidently-matching companies aayein.

    min_v=None ya max_v=None matlab us taraf koi limit nahi hai.
    """
    result = []
    for r in rows:
        value = r.get(field)
        if value is None:
            continue
        if min_v is not None and value < min_v:
            continue
        if max_v is not None and value > max_v:
            continue
        result.append(r)
    return result


def apply_all_filters(rows: list[dict], *, sector: Optional[str] = None,
                       min_score_pct: float = 0, max_score_pct: float = 100,
                       pe_range: Optional[tuple[float, float]] = None,
                       roe_range: Optional[tuple[float, float]] = None,
                       de_max: Optional[float] = None,
                       mcap_range_cr: Optional[tuple[float, float]] = None) -> list[dict]:
    """
    Sabhi filters ko ek saath, sequence mein apply karta hai (AND logic --
    matlab row ko HAR filter pass karna padega tabhi wo final result mein
    rahega). Ye "filter pipeline" pattern hai: data ek funnel se guzarta
    hai, har stage pe non-matching rows chhant jaate hain.
    """
    result = rows
    result = filter_by_sector(result, sector)
    result = filter_by_score_range(result, min_score_pct, max_score_pct)

    if pe_range:
        result = filter_by_numeric_range(result, "P/E", pe_range[0], pe_range[1])
    if roe_range:
        result = filter_by_numeric_range(result, "ROE %", roe_range[0], roe_range[1])
    if de_max is not None:
        result = filter_by_numeric_range(result, "Debt/Equity", None, de_max)
    if mcap_range_cr:
        # Market Cap (raw) rupees mein store hota hai, UI Crore mein dikhata
        # hai -- isliye yahan Crore ko wapas rupees mein convert karte hain
        # (1 Crore = 1e7) taaki comparison sahi units mein ho.
        result = filter_by_numeric_range(
            result, "Market Cap (raw)",
            mcap_range_cr[0] * 1e7 if mcap_range_cr[0] is not None else None,
            mcap_range_cr[1] * 1e7 if mcap_range_cr[1] is not None else None,
        )

    return result


def unique_sectors(rows: list[dict]) -> list[str]:
    """Screen kiye gaye rows se unique sector names nikalta hai, dropdown ke liye."""
    sectors = {r.get("Sector") for r in rows if r.get("Sector")}
    return sorted(sectors)
