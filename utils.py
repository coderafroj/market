"""
utils.py
--------
Chhote, dependency-free helper functions jo poore project mein reuse hote hain.
Inhe alag file mein isliye rakha hai taaki metrics.py aur news_engine.py dono
inhe import kar sakein bina code duplicate kiye (DRY principle).

Is file mein do tarah ke helpers hain:
1. Number/money formatting (Indian numbering: Lakh/Crore)
2. Text processing primitives (normalize, tokenize, similarity) — inhe
   news_engine.py ke duplicate-news-remove karne wale logic mein use kiya
   gaya hai. Ye saara code "low-level" hai — koi external NLP library nahi,
   sirf Python ki built-in string/set operations.
"""

from __future__ import annotations
import re


# ---------------------------------------------------------------------------
# Money formatting (Indian convention: Lakh = 1,00,000, Crore = 1,00,00,000)
# ---------------------------------------------------------------------------

def fmt_money(value: float | int | None) -> str:
    """
    Ek raw number (rupees mein) ko Indian-style short form mein convert karta
    hai — Crore (Cr) ya Lakh (L). Formula seedha hai:
        1 Crore = 10,000,000 (1e7)
        1 Lakh  = 100,000    (1e5)
    Isliye value ko in constants se divide karke 2 decimal tak round karte hain.
    """
    if value is None:
        return "N/A"
    abs_v = abs(value)
    if abs_v >= 1e7:
        return f"₹{value/1e7:.2f} Cr"
    if abs_v >= 1e5:
        return f"₹{value/1e5:.2f} L"
    return f"₹{value:,.0f}"


# ---------------------------------------------------------------------------
# Text normalization + similarity (used for de-duplicating news headlines)
# ---------------------------------------------------------------------------

_WORD_RE = re.compile(r"[a-zA-Z0-9]+")


def normalize_text(text: str) -> str:
    """Lowercase + strip everything except letters/numbers/spaces."""
    if not text:
        return ""
    return text.lower().strip()


def tokenize(text: str) -> set[str]:
    """
    Text ko "words" (tokens) ke set mein todta hai.
    Regex [a-zA-Z0-9]+ matlab: sirf letters/digits ki lagataar strings ko
    ek token maano, baaki (punctuation, symbols) ignore karo.
    Set isliye return karte hain kyunki hume sirf "kaunse unique words hain"
    janna hai, order ya repeat count nahi — jaccard similarity ke liye yahi
    chahiye.

    Example: "RBI hikes repo rate by 25 bps!" ->
             {"rbi", "hikes", "repo", "rate", "by", "25", "bps"}
    """
    return set(_WORD_RE.findall(normalize_text(text)))


def jaccard_similarity(set_a: set, set_b: set) -> float:
    """
    Do sets kitne "similar" hain, ye measure karne ka classic formula:

        Jaccard(A, B) = |A ∩ B| / |A ∪ B|

    - Intersection (∩) = dono sets mein common elements
    - Union (∪)        = dono sets ke saare unique elements combined
    - Result 0.0 (bilkul alag) se 1.0 (identical sets) ke beech hota hai.

    News headlines ke liye: agar do headlines ke word-sets 60%+ overlap
    karte hain, hum unhe "same story, different source" maan lete hain aur
    duplicate hata dete hain. Isme koi ML model nahi hai — sirf set algebra.
    """
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union else 0.0
