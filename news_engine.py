"""
news_engine.py
---------------
Ye file 2 free sources se company news uthati hai, unhe ek common format
mein normalize karti hai, duplicates hataati hai, aur bina kisi AI/ML
model ke -- sirf keyword-matching rules se -- har headline ko:
  (a) Positive / Negative / Neutral sentiment tag
  (b) Topic tags (Earnings, Regulatory/Legal, M&A, Management, etc.)
deti hai. Phir UI layer (app.py) is data ko filter karke dikha sakta hai.

=== Poora pipeline, step-by-step (low level) ===

  RAW NEWS (2 sources)
        |
        v
  [1] normalize_news_item()   -> dono sources ke alag-alag dict shapes ko
                                   ek common shape mein convert karta hai
        |
        v
  [2] deduplicate_news()      -> Jaccard similarity (utils.py) use karke
                                   same story ko doosri baar dikhne se rokta hai
        |
        v
  [3] tag_sentiment()         -> keyword counting (config.POSITIVE_WORDS /
                                   NEGATIVE_WORDS) se Positive/Negative/Neutral
        |
        v
  [4] tag_topics()            -> keyword matching (config.NEWS_TOPIC_KEYWORDS)
                                   se ek ya zyada topic labels
        |
        v
  [5] filter_news()           -> user ke chuni hui filters (sentiment, topic,
                                   free-text keyword) apply karta hai
        |
        v
  FINAL LIST -> Streamlit UI mein cards ke roop mein dikhta hai
"""

from __future__ import annotations
from typing import Optional

import data_fetcher as df_
from config import POSITIVE_WORDS, NEGATIVE_WORDS, NEWS_TOPIC_KEYWORDS
from utils import tokenize, jaccard_similarity, normalize_text


# ---------------------------------------------------------------------------
# STEP 1 -- Normalize: Yahoo aur Google RSS ka format alag hai, ek jaisa banao
# ---------------------------------------------------------------------------

def _normalize_yahoo_item(raw: dict) -> Optional[dict]:
    """Yahoo Finance ka news dict nested hota hai (content.title, etc.)."""
    content = raw.get("content", raw)  # kabhi flat, kabhi nested -- dono handle karo
    title = content.get("title") or raw.get("title")
    if not title:
        return None
    link = None
    click = content.get("clickThroughUrl")
    if isinstance(click, dict):
        link = click.get("url")
    link = link or raw.get("link")
    publisher = None
    provider = content.get("provider")
    if isinstance(provider, dict):
        publisher = provider.get("displayName")
    publisher = publisher or raw.get("publisher") or "Yahoo Finance"
    return {
        "title": title,
        "link": link,
        "publisher": publisher,
        "published": content.get("pubDate") or raw.get("providerPublishTime"),
        "source": "Yahoo Finance",
    }


def _normalize_google_item(raw: dict) -> Optional[dict]:
    """Google RSS items already come out flat from data_fetcher.get_google_news_rss()."""
    if not raw.get("title"):
        return None
    return {
        "title": raw["title"],
        "link": raw.get("link"),
        "publisher": raw.get("publisher", "Google News"),
        "published": raw.get("published"),
        "source": "Google News RSS",
    }


def fetch_all_news(symbol: str, company_name: str = "") -> list[dict]:
    """
    Dono sources se raw news fetch karke ek hi normalized list bana deta hai.
    company_name pass karna better results deta hai Google RSS ke liye
    (symbol se search karne se irrelevant results aa sakte hain).
    """
    combined = []

    yahoo_raw = df_.get_news(symbol, limit=10)
    for item in yahoo_raw:
        n = _normalize_yahoo_item(item)
        if n:
            combined.append(n)

    query = company_name or symbol
    google_raw = df_.get_google_news_rss(f"{query} stock NSE", limit=15)
    for item in google_raw:
        n = _normalize_google_item(item)
        if n:
            combined.append(n)

    return combined


# ---------------------------------------------------------------------------
# STEP 2 -- Deduplicate (same story, 2 different publishers/sources)
# ---------------------------------------------------------------------------

def deduplicate_news(items: list[dict], similarity_threshold: float = 0.6) -> list[dict]:
    """
    Algorithm (O(n^2) but n is small -- max ~25 headlines, so this is fine):

    1. Empty result list se shuru karo.
    2. Har naye headline ke liye, uske words ka set banao (tokenize).
    3. Result list mein already-added har headline se Jaccard similarity
       nikalo.
    4. Agar kisi se bhi similarity >= threshold (0.6 = 60% word overlap),
       to ise duplicate maan ke SKIP karo.
    5. Warna, ise result list mein add karo.

    Threshold 0.6 kyun? Do headlines jo same news story cover karte hain
    (jaise "TCS Q2 profit jumps 15%" aur "TCS reports 15% jump in Q2 net
    profit") unke words kaafi overlap karte hain (60%+), jabki genuinely
    different stories ka overlap kam hota hai. Ye ek heuristic hai -- chaho
    to threshold tweak kar sakte ho.
    """
    unique_items = []
    unique_token_sets = []

    for item in items:
        title = item.get("title", "")
        if not title:
            continue
        tokens = tokenize(title)

        is_duplicate = False
        for existing_tokens in unique_token_sets:
            if jaccard_similarity(tokens, existing_tokens) >= similarity_threshold:
                is_duplicate = True
                break

        if not is_duplicate:
            unique_items.append(item)
            unique_token_sets.append(tokens)

    return unique_items


# ---------------------------------------------------------------------------
# STEP 3 -- Rule-based sentiment tagging (NO AI/ML -- pure keyword counting)
# ---------------------------------------------------------------------------

def tag_sentiment(title: str) -> dict:
    """
    Lexicon-based sentiment scoring -- sabse simple, sabse explainable
    approach jo NLP mein exist karta hai. Koi model, koi training data,
    koi black-box nahi -- sirf ek formula:

        1. Headline ke words nikalo (tokenize)
        2. positive_count = kitne words config.POSITIVE_WORDS mein hain
        3. negative_count = kitne words config.NEGATIVE_WORDS mein hain
        4. score = positive_count - negative_count
        5. score > 0  -> "Positive"
           score < 0  -> "Negative"
           score == 0 -> "Neutral"

    Isko "explainable AI" nahi kehte -- ye AI hai hi nahi. Ye ek deterministic
    rule hai: same headline hamesha same result dega, kisi model ke
    training/weights pe depend nahi karta.
    """
    tokens = tokenize(title)
    matched_positive = tokens & POSITIVE_WORDS
    matched_negative = tokens & NEGATIVE_WORDS

    score = len(matched_positive) - len(matched_negative)
    if score > 0:
        label = "Positive"
    elif score < 0:
        label = "Negative"
    else:
        label = "Neutral"

    return {
        "sentiment": label,
        "sentiment_score": score,
        "matched_positive_words": sorted(matched_positive),
        "matched_negative_words": sorted(matched_negative),
    }


# ---------------------------------------------------------------------------
# STEP 4 -- Rule-based topic tagging
# ---------------------------------------------------------------------------

def tag_topics(title: str) -> list[str]:
    """
    Har topic (config.NEWS_TOPIC_KEYWORDS ki keys) ke liye check karta hai
    ki headline ke words us topic ki keyword-list se kuch overlap karte
    hain ya nahi. Overlap non-empty hone pe wo topic tag lag jata hai.
    Ek headline ke multiple topics ho sakte hain (e.g. "SEBI probes merger
    deal" -> Regulatory/Legal AND M&A / Deals dono).
    """
    tokens = tokenize(title)
    matched_topics = []
    for topic_name, keywords in NEWS_TOPIC_KEYWORDS.items():
        # keywords mein multi-word phrases bhi ho sakte hain (jaise "job cuts"),
        # isliye sirf token-set overlap na dekh ke, substring check bhi karte hain.
        normalized_title = normalize_text(title)
        if tokens & keywords or any(kw in normalized_title for kw in keywords if " " in kw):
            matched_topics.append(topic_name)
    return matched_topics


# ---------------------------------------------------------------------------
# STEP 5 -- Pipeline runner + filter function
# ---------------------------------------------------------------------------

def get_processed_news(symbol: str, company_name: str = "") -> list[dict]:
    """
    Full pipeline: fetch -> dedupe -> tag sentiment -> tag topics.
    Har item is final shape mein aata hai:
        {
          title, link, publisher, published, source,
          sentiment, sentiment_score, matched_positive_words, matched_negative_words,
          topics: [...]
        }
    """
    raw = fetch_all_news(symbol, company_name)
    deduped = deduplicate_news(raw)

    processed = []
    for item in deduped:
        sentiment_info = tag_sentiment(item["title"])
        topics = tag_topics(item["title"])
        processed.append({**item, **sentiment_info, "topics": topics})

    return processed


def filter_news(items: list[dict], sentiment: Optional[str] = None,
                 topic: Optional[str] = None, keyword: Optional[str] = None) -> list[dict]:
    """
    Simple AND-combined filter:
      - sentiment: "Positive" | "Negative" | "Neutral" | None (= no filter)
      - topic: one of config.NEWS_TOPIC_KEYWORDS keys | None
      - keyword: free-text substring match (case-insensitive) against the title
    """
    result = items
    if sentiment and sentiment != "All":
        result = [i for i in result if i["sentiment"] == sentiment]
    if topic and topic != "All":
        result = [i for i in result if topic in i.get("topics", [])]
    if keyword:
        kw = keyword.lower().strip()
        result = [i for i in result if kw in (i.get("title") or "").lower()]
    return result
