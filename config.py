"""
config.py
---------
Static configuration: a starter universe of NSE-listed companies (symbol -> name),
grouped loosely by sector, plus threshold constants used by the scoring engine.

You can freely add more symbols to NIFTY_50 / STOCK_UNIVERSE below.
NSE symbols must be suffixed with ".NS" when passed to yfinance (e.g. "TCS.NS").
BSE symbols use ".BO" (e.g. "500325.BO" for Reliance on BSE).
"""

# A reasonably broad starter universe (NIFTY 50 constituents as of this writing).
# Format: "SYMBOL": "Company Name"
NIFTY_50 = {
    "RELIANCE": "Reliance Industries Ltd",
    "TCS": "Tata Consultancy Services Ltd",
    "HDFCBANK": "HDFC Bank Ltd",
    "ICICIBANK": "ICICI Bank Ltd",
    "INFY": "Infosys Ltd",
    "HINDUNILVR": "Hindustan Unilever Ltd",
    "ITC": "ITC Ltd",
    "SBIN": "State Bank of India",
    "BHARTIARTL": "Bharti Airtel Ltd",
    "KOTAKBANK": "Kotak Mahindra Bank Ltd",
    "LT": "Larsen & Toubro Ltd",
    "AXISBANK": "Axis Bank Ltd",
    "ASIANPAINT": "Asian Paints Ltd",
    "MARUTI": "Maruti Suzuki India Ltd",
    "SUNPHARMA": "Sun Pharmaceutical Industries Ltd",
    "TITAN": "Titan Company Ltd",
    "ULTRACEMCO": "UltraTech Cement Ltd",
    "WIPRO": "Wipro Ltd",
    "NESTLEIND": "Nestle India Ltd",
    "ONGC": "Oil & Natural Gas Corporation Ltd",
    "NTPC": "NTPC Ltd",
    "POWERGRID": "Power Grid Corporation of India Ltd",
    "M&M": "Mahindra & Mahindra Ltd",
    "TATAMOTORS": "Tata Motors Ltd",
    "TATASTEEL": "Tata Steel Ltd",
    "ADANIENT": "Adani Enterprises Ltd",
    "ADANIPORTS": "Adani Ports and SEZ Ltd",
    "BAJFINANCE": "Bajaj Finance Ltd",
    "BAJAJFINSV": "Bajaj Finserv Ltd",
    "HCLTECH": "HCL Technologies Ltd",
    "INDUSINDBK": "IndusInd Bank Ltd",
    "JSWSTEEL": "JSW Steel Ltd",
    "COALINDIA": "Coal India Ltd",
    "GRASIM": "Grasim Industries Ltd",
    "TECHM": "Tech Mahindra Ltd",
    "DRREDDY": "Dr Reddy's Laboratories Ltd",
    "CIPLA": "Cipla Ltd",
    "DIVISLAB": "Divi's Laboratories Ltd",
    "EICHERMOT": "Eicher Motors Ltd",
    "HEROMOTOCO": "Hero MotoCorp Ltd",
    "BRITANNIA": "Britannia Industries Ltd",
    "SHRIRAMFIN": "Shriram Finance Ltd",
    "APOLLOHOSP": "Apollo Hospitals Enterprise Ltd",
    "BPCL": "Bharat Petroleum Corporation Ltd",
    "SBILIFE": "SBI Life Insurance Company Ltd",
    "HDFCLIFE": "HDFC Life Insurance Company Ltd",
    "UPL": "UPL Ltd",
    "BAJAJ-AUTO": "Bajaj Auto Ltd",
    "TATACONSUM": "Tata Consumer Products Ltd",
    "LTIM": "LTIMindtree Ltd",
    "HINDALCO": "Hindalco Industries Ltd",
}

# You can add sector-specific extra watchlists like this:
BANKING = {
    "HDFCBANK": "HDFC Bank Ltd",
    "ICICIBANK": "ICICI Bank Ltd",
    "SBIN": "State Bank of India",
    "KOTAKBANK": "Kotak Mahindra Bank Ltd",
    "AXISBANK": "Axis Bank Ltd",
    "INDUSINDBK": "IndusInd Bank Ltd",
    "BANKBARODA": "Bank of Baroda",
    "PNB": "Punjab National Bank",
}

IT = {
    "TCS": "Tata Consultancy Services Ltd",
    "INFY": "Infosys Ltd",
    "HCLTECH": "HCL Technologies Ltd",
    "WIPRO": "Wipro Ltd",
    "TECHM": "Tech Mahindra Ltd",
    "LTIM": "LTIMindtree Ltd",
}

# Master universe used by the "Screen all" feature. Kept modest by default
# so a full screen finishes in reasonable time on the free Yahoo Finance
# endpoint (which has no official rate-limit docs, so we self-throttle).
STOCK_UNIVERSE = NIFTY_50

# --- Scoring thresholds (used in metrics.py) ---
# These are commonly cited rule-of-thumb ranges (Buffett/Graham-style
# quality screens), not guarantees of future performance.
THRESHOLDS = {
    "roe_good": 15.0,          # ROE % considered strong
    "roce_good": 15.0,         # ROCE % considered strong
    "debt_to_equity_safe": 0.5,  # Below this is considered low-leverage
    "pe_cheap_multiple": 1.0,  # PEG <= 1 considered fairly/undervalued
    "profit_margin_good": 10.0,  # Net margin % considered healthy
    "current_ratio_safe": 1.5,   # Liquidity comfort zone
    "revenue_growth_good": 10.0,  # YoY revenue growth % considered healthy
}

# ---------------------------------------------------------------------------
# RULE-BASED NEWS FILTERING (no AI/ML model — pure keyword matching)
# ---------------------------------------------------------------------------
# news_engine.py in dono lists ko use karke har headline ko score karta hai:
#   score = (kitne positive words match hue) - (kitne negative words match hue)
# Ye ek classic "lexicon-based" / "bag-of-words" sentiment technique hai,
# jo NLP mein ML/AI se pehle (aur aaj bhi lightweight use-cases mein) use
# hoti hai. Deterministic hai — same input hamesha same output dega.
POSITIVE_WORDS = {
    "profit", "growth", "surge", "rally", "gain", "gains", "beat", "beats",
    "record", "high", "strong", "upgrade", "upgraded", "bullish", "expansion",
    "expand", "wins", "win", "award", "awarded", "approval", "approved",
    "launch", "launches", "partnership", "deal", "acquire", "acquisition",
    "boost", "boosts", "rise", "rises", "rising", "outperform", "positive",
    "milestone", "success", "successful", "jump", "jumps", "soar", "soars",
    "dividend", "buyback", "expand", "improve", "improves", "improved",
}

NEGATIVE_WORDS = {
    "loss", "losses", "fall", "falls", "falling", "drop", "drops", "decline",
    "declines", "plunge", "plunges", "crash", "crashes", "downgrade",
    "downgraded", "bearish", "weak", "weakness", "miss", "misses", "missed",
    "fraud", "scam", "probe", "investigation", "lawsuit", "penalty", "fine",
    "fined", "layoff", "layoffs", "job cuts", "shutdown", "shut", "closure",
    "resign", "resigns", "resignation", "default", "debt", "bankruptcy",
    "recall", "ban", "banned", "scrutiny", "raid", "concern", "concerns",
    "cut", "cuts", "slash", "slashes", "warning", "warns", "sell-off",
    "selloff", "underperform", "negative", "slump", "slumps",
}

# Topic tags: agar headline mein in words mein se koi match kare, us topic
# ka tag lag jata hai. Ek headline ke multiple tags ho sakte hain.
NEWS_TOPIC_KEYWORDS = {
    "Earnings": {"earnings", "profit", "revenue", "quarterly", "q1", "q2",
                 "q3", "q4", "results", "ebitda", "margin", "net income"},
    "Regulatory/Legal": {"sebi", "rbi", "probe", "investigation", "lawsuit",
                          "penalty", "fine", "fined", "regulatory", "compliance",
                          "court", "ban", "banned", "scrutiny", "raid"},
    "M&A / Deals": {"acquire", "acquisition", "merger", "deal", "stake",
                     "partnership", "joint venture", "jv", "buyout"},
    "Management": {"ceo", "cfo", "resign", "resigns", "resignation",
                    "appoint", "appointed", "board", "director"},
    "Dividend/Buyback": {"dividend", "buyback", "bonus issue", "stock split"},
    "Expansion": {"expansion", "expand", "launch", "launches", "new plant",
                   "capacity", "factory", "invest", "investment"},
}

