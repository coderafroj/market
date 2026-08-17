"""
data_fetcher.py
----------------
All external data calls live in this file. Two free, no-API-key sources are used:

1. Yahoo Finance (via the `yfinance` library)
   - Primary source for: live/delayed price, historical OHLC candles,
     company financial statements (income statement, balance sheet, cash flow),
     key ratios/fundamentals, dividends, splits, analyst targets.
   - Indian equities are addressed as "<NSESYMBOL>.NS" (NSE) or "<BSECODE>.BO" (BSE).
   - No API key needed. Unofficial endpoint (Yahoo does not publish a formal
     public API contract) — treat it as best-effort, and expect occasional
     missing fields for smaller/less-covered companies.

2. NSE India (via the `nsepython` library)
   - Scrapes NSE's own public website endpoints (www.nseindia.com).
   - Used here for: official live quote snapshot, 52-week high/low,
     today's OHLC as reported by the exchange itself, and index data
     (e.g. NIFTY 50 constituent list/levels).
   - No API key needed, but NSE's website can rate-limit or block requests
     that look automated; nsepython handles the cookie/session dance for you,
     but occasional failures/timeouts are normal — this module catches and
     degrades gracefully rather than crashing the whole app.

Every public function returns a plain dict so the Streamlit layer never has
to know which underlying library produced the data.
"""

from __future__ import annotations
import time
import logging
from typing import Optional
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import pandas as pd
import requests
import yfinance as yf

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("data_fetcher")

# Simple in-memory cache so repeated lookups in one Streamlit session don't
# re-hit the network every rerun (Streamlit reruns the whole script on every
# widget interaction). Keyed by (function_name, symbol).
_CACHE: dict = {}
_CACHE_TTL_SECONDS = 300  # 5 minutes


def _cache_get(key):
    entry = _CACHE.get(key)
    if entry is None:
        return None
    ts, value = entry
    if time.time() - ts > _CACHE_TTL_SECONDS:
        return None
    return value


def _cache_set(key, value):
    _CACHE[key] = (time.time(), value)


def to_yf_symbol(nse_symbol: str) -> str:
    """Convert a bare NSE symbol like 'TCS' into the yfinance ticker 'TCS.NS'."""
    nse_symbol = nse_symbol.strip().upper()
    if nse_symbol.endswith(".NS") or nse_symbol.endswith(".BO"):
        return nse_symbol
    return f"{nse_symbol}.NS"


# ---------------------------------------------------------------------------
# Yahoo Finance (yfinance) helpers
# ---------------------------------------------------------------------------

def get_company_overview(nse_symbol: str) -> dict:
    """
    Company profile + key fundamental snapshot from Yahoo Finance.
    Returns a dict with price, valuation, profitability, leverage and
    growth fields. Missing data comes back as None rather than raising.
    """
    cache_key = ("overview", nse_symbol)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    ticker = to_yf_symbol(nse_symbol)
    result = {"symbol": nse_symbol.upper(), "yf_symbol": ticker, "source": "Yahoo Finance"}

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}

        result.update({
            "name": info.get("longName") or info.get("shortName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "website": info.get("website"),
            "summary": info.get("longBusinessSummary"),
            "employees": info.get("fullTimeEmployees"),

            # Price
            "current_price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "previous_close": info.get("previousClose"),
            "day_high": info.get("dayHigh"),
            "day_low": info.get("dayLow"),
            "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
            "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
            "market_cap": info.get("marketCap"),
            "currency": info.get("currency", "INR"),

            # Valuation
            "pe_ratio_ttm": info.get("trailingPE"),
            "pe_ratio_forward": info.get("forwardPE"),
            "pb_ratio": info.get("priceToBook"),
            "peg_ratio": info.get("pegRatio") or info.get("trailingPegRatio"),
            "ev_to_ebitda": info.get("enterpriseToEbitda"),

            # Profitability
            "roe_pct": _pct(info.get("returnOnEquity")),
            "roa_pct": _pct(info.get("returnOnAssets")),
            "net_profit_margin_pct": _pct(info.get("profitMargins")),
            "operating_margin_pct": _pct(info.get("operatingMargins")),
            "gross_margin_pct": _pct(info.get("grossMargins")),

            # Leverage / liquidity
            "debt_to_equity": _de_ratio(info.get("debtToEquity")),
            "current_ratio": info.get("currentRatio"),
            "quick_ratio": info.get("quickRatio"),
            "free_cashflow": info.get("freeCashflow"),
            "total_cash": info.get("totalCash"),
            "total_debt": info.get("totalDebt"),

            # Growth
            "revenue_growth_pct": _pct(info.get("revenueGrowth")),
            "earnings_growth_pct": _pct(info.get("earningsGrowth")),
            "eps_ttm": info.get("trailingEps"),
            "eps_forward": info.get("forwardEps"),

            # Dividends
            "dividend_yield_pct": _pct(info.get("dividendYield")),
            "payout_ratio_pct": _pct(info.get("payoutRatio")),

            # Ownership / shares
            "shares_outstanding": info.get("sharesOutstanding"),
            "held_by_insiders_pct": _pct(info.get("heldPercentInsiders")),
            "held_by_institutions_pct": _pct(info.get("heldPercentInstitutions")),

            # Analyst view (Yahoo aggregated)
            "analyst_target_mean": info.get("targetMeanPrice"),
            "analyst_recommendation": info.get("recommendationKey"),
            "number_of_analysts": info.get("numberOfAnalystOpinions"),
        })
    except Exception as e:
        logger.warning(f"yfinance overview failed for {ticker}: {e}")
        result["error"] = str(e)

    _cache_set(cache_key, result)
    return result


def get_price_history(nse_symbol: str, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
    """
    Historical OHLCV candles from Yahoo Finance.
    period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max
    interval: 1d, 1wk, 1mo
    """
    ticker = to_yf_symbol(nse_symbol)
    try:
        t = yf.Ticker(ticker)
        hist = t.history(period=period, interval=interval)
        return hist
    except Exception as e:
        logger.warning(f"yfinance history failed for {ticker}: {e}")
        return pd.DataFrame()


def get_financial_statements(nse_symbol: str) -> dict:
    """
    Annual income statement, balance sheet and cash flow statement
    (last ~4 years, as provided by Yahoo Finance).
    """
    ticker = to_yf_symbol(nse_symbol)
    out = {"income_statement": pd.DataFrame(), "balance_sheet": pd.DataFrame(), "cash_flow": pd.DataFrame()}
    try:
        t = yf.Ticker(ticker)
        out["income_statement"] = t.financials if t.financials is not None else pd.DataFrame()
        out["balance_sheet"] = t.balance_sheet if t.balance_sheet is not None else pd.DataFrame()
        out["cash_flow"] = t.cashflow if t.cashflow is not None else pd.DataFrame()
    except Exception as e:
        logger.warning(f"yfinance statements failed for {ticker}: {e}")
    return out


def get_dividends_and_splits(nse_symbol: str) -> dict:
    ticker = to_yf_symbol(nse_symbol)
    try:
        t = yf.Ticker(ticker)
        return {
            "dividends": t.dividends if t.dividends is not None else pd.Series(dtype=float),
            "splits": t.splits if t.splits is not None else pd.Series(dtype=float),
        }
    except Exception as e:
        logger.warning(f"yfinance dividends/splits failed for {ticker}: {e}")
        return {"dividends": pd.Series(dtype=float), "splits": pd.Series(dtype=float)}


def get_major_holders(nse_symbol: str) -> dict:
    ticker = to_yf_symbol(nse_symbol)
    out = {"institutional_holders": pd.DataFrame(), "mutualfund_holders": pd.DataFrame()}
    try:
        t = yf.Ticker(ticker)
        out["institutional_holders"] = t.institutional_holders if t.institutional_holders is not None else pd.DataFrame()
        out["mutualfund_holders"] = t.mutualfund_holders if t.mutualfund_holders is not None else pd.DataFrame()
    except Exception as e:
        logger.warning(f"yfinance holders failed for {ticker}: {e}")
    return out


def get_news(nse_symbol: str, limit: int = 8) -> list:
    """
    News source #1: Yahoo Finance's own news feed for the ticker.
    Returns Yahoo's raw structure (list of dicts) — normalized later in
    news_engine.py so both sources look identical to the rest of the app.
    """
    ticker = to_yf_symbol(nse_symbol)
    try:
        t = yf.Ticker(ticker)
        news = t.news or []
        return news[:limit]
    except Exception as e:
        logger.warning(f"yfinance news failed for {ticker}: {e}")
        return []


def get_google_news_rss(query: str, limit: int = 15) -> list:
    """
    News source #2: Google News RSS search feed.
    Free, no API key, no signup — Google publishes a public RSS endpoint at
        https://news.google.com/rss/search?q=<QUERY>&hl=en-IN&gl=IN&ceid=IN:en
    for ANY search query. We use the company name as the query so we get
    news from many publishers (Moneycontrol, Economic Times, LiveMint,
    Business Standard, Reuters, etc.) in one call, not just Yahoo's feed.

    Why RSS instead of a "News API"? RSS (Really Simple Syndication) is a
    plain-XML format websites have published for 20+ years for feed readers.
    It needs no authentication — we just GET the URL and parse the XML that
    comes back. This function shows that "low level" parsing step explicitly
    (using Python's built-in xml.etree, no extra library needed).
    """
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
    try:
        resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()

        # --- Parse the raw XML by hand ---
        # An RSS feed's structure looks like:
        # <rss><channel><item><title>...</title><link>...</link>
        #   <pubDate>...</pubDate><source>...</source></item> ... </channel></rss>
        root = ET.fromstring(resp.content)
        items = root.findall("./channel/item")

        results = []
        for item in items[:limit]:
            title_el = item.find("title")
            link_el = item.find("link")
            date_el = item.find("pubDate")
            source_el = item.find("source")
            results.append({
                "title": title_el.text if title_el is not None else None,
                "link": link_el.text if link_el is not None else None,
                "published": date_el.text if date_el is not None else None,
                "publisher": source_el.text if source_el is not None else "Google News",
                "source": "Google News RSS",
            })
        return results
    except Exception as e:
        logger.warning(f"Google News RSS failed for query '{query}': {e}")
        return []


# A note on "scraping" vs RSS/APIs:
# Sites like Screener.in expose their financial data pages for human browsing
# only — pulling their HTML programmatically would go against their Terms of
# Service, so it's intentionally NOT done here. RSS feeds below, in contrast,
# are explicitly published by these sites FOR programmatic redistribution
# (that is literally what RSS/Atom feeds are for) — so pulling them is the
# legitimate, ToS-respecting way to get "many sources" of data.

MONEYCONTROL_RSS_FEEDS = {
    "Markets": "https://www.moneycontrol.com/rss/marketreports.xml",
    "Business": "https://www.moneycontrol.com/rss/business.xml",
    "Economy": "https://www.moneycontrol.com/rss/economy.xml",
    "Results": "https://www.moneycontrol.com/rss/results.xml",
}


def get_moneycontrol_rss(category: str = "Markets", limit: int = 20) -> list:
    """
    News source #3: MoneyControl's public RSS feeds — general market/economy
    news (not company-specific search like Google News RSS above). Same
    parsing technique as get_google_news_rss(): plain XML, built-in parser,
    no API key. Useful for a general "Market News" page rather than a single
    company's news.
    """
    url = MONEYCONTROL_RSS_FEEDS.get(category, MONEYCONTROL_RSS_FEEDS["Markets"])
    try:
        resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        items = root.findall("./channel/item")

        results = []
        for item in items[:limit]:
            title_el = item.find("title")
            link_el = item.find("link")
            date_el = item.find("pubDate")
            results.append({
                "title": title_el.text if title_el is not None else None,
                "link": link_el.text if link_el is not None else None,
                "published": date_el.text if date_el is not None else None,
                "publisher": "MoneyControl",
                "source": f"MoneyControl RSS ({category})",
            })
        return results
    except Exception as e:
        logger.warning(f"MoneyControl RSS failed for category '{category}': {e}")
        return []


# ---------------------------------------------------------------------------
# NSE India (nsepython) helpers — official exchange website data
# ---------------------------------------------------------------------------

def get_nse_live_quote(nse_symbol: str) -> Optional[dict]:
    """
    Official NSE quote snapshot (nseindia.com), independent of Yahoo Finance.
    Useful as a cross-check on price/52-week range since it comes straight
    from the exchange. Returns None if NSE's site blocks/rate-limits the
    request (this happens intermittently and is expected).
    """
    cache_key = ("nse_quote", nse_symbol)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        from nsepython import nse_eq
        data = nse_eq(nse_symbol.strip().upper())
        if not data:
            return None
        price_info = data.get("priceInfo", {})
        result = {
            "symbol": nse_symbol.upper(),
            "source": "NSE India (official)",
            "last_price": price_info.get("lastPrice"),
            "change": price_info.get("change"),
            "pct_change": price_info.get("pChange"),
            "open": price_info.get("open"),
            "close": price_info.get("close"),
            "vwap": price_info.get("vwap"),
            "intraday_high": (price_info.get("intraDayHighLow") or {}).get("max"),
            "intraday_low": (price_info.get("intraDayHighLow") or {}).get("min"),
            "week_52_high": (price_info.get("weekHighLow") or {}).get("max"),
            "week_52_low": (price_info.get("weekHighLow") or {}).get("min"),
            "industry": (data.get("industryInfo") or {}).get("industry"),
        }
        _cache_set(cache_key, result)
        return result
    except Exception as e:
        logger.warning(f"nsepython live quote failed for {nse_symbol}: {e}")
        return None


def get_nifty50_index_snapshot() -> Optional[pd.DataFrame]:
    """Live NIFTY 50 constituent snapshot straight from NSE's own index page."""
    try:
        from nsepython import nse_get_index_quote
        data = nse_get_index_quote("NIFTY 50")
        if not data:
            return None
        return pd.DataFrame(data)
    except Exception as e:
        logger.warning(f"nsepython index snapshot failed: {e}")
        return None


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _pct(value):
    """yfinance often returns ratios like 0.153 meaning 15.3% — normalize to %."""
    if value is None:
        return None
    try:
        return round(float(value) * 100, 2)
    except (TypeError, ValueError):
        return None


def _de_ratio(value):
    """yfinance reports debtToEquity as a percentage-like number (e.g. 45.2 meaning 0.452x) for many tickers."""
    if value is None:
        return None
    try:
        v = float(value)
        # Heuristic: yfinance sometimes already returns it as a ratio (e.g. 0.45)
        # and sometimes as "percent" (e.g. 45.2). Normalize to a plain ratio (x).
        return round(v / 100, 2) if v > 5 else round(v, 2)
    except (TypeError, ValueError):
        return None
