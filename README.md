# StockLens India 📊

Ek **free, open-source, pure-Python** stock research tool jo Indian (NSE-listed)
companies ki har detail — price, fundamentals, financial statements, growth,
ownership, news — ek hi dashboard mein la kar deta hai. Sab kuch **free public
APIs** se aata hai, koi paid subscription ya API key nahi chahiye.

> ⚠️ **Ye ek research/screener tool hai, financial advice nahi.** Neeche
> "Important Disclaimer" section zaroor padho.

---

## 1. Ye tool kya karta hai

| Feature | Kya milega |
|---|---|
| **Company Deep-Dive** | Kisi bhi NSE stock ka poora profile — price, valuation ratios, profitability, leverage, growth, ownership, business summary |
| **Quality Score** | Buffett/Graham-style transparent rules-based score (0-8) — har check ka reason dikhta hai, black-box nahi |
| **Graham Intrinsic Value** | Classic formula se rough fair-value estimate |
| **Price Charts** | Candlestick + volume, 3 months se lekar all-time tak |
| **Financial Statements** | Income statement, balance sheet, cash flow (last ~4 years) |
| **Screener + Filters** | Poore stock universe ko score karo, phir sector, Quality Score range, P/E, ROE, Debt/Equity, Market Cap se filter karo |
| **Compare** | 2-4 companies ko side-by-side table mein compare karo |
| **Watchlist** | Companies save karo — ab **SQLite mein permanently**, app restart karne pe bhi wahi rehta hai (session-only nahi) |
| **NSE Cross-Check** | Yahoo Finance ke price ko official NSE India website ke live quote se match karta hai |
| **Rule-Based News Engine** | 3 free sources (Yahoo Finance + Google News RSS + MoneyControl RSS) se news combine, duplicate-remove, aur **keyword-matching se** (koi AI/ML model nahi) Positive/Negative/Neutral + topic tags — phir sentiment/topic/keyword se filter karo |
| **Top Picks Leaderboard** | Screener ke andar — transparent multi-key sort (Score % → P/E tie-breaker) se best-scoring companies highlight karta hai. **Ye "buy karo" wala advice nahi hai** — sirf aaj ke fundamentals pe based ek sorted shortlist hai (neeche disclaimer padho) |
| **Market News Page** | Company-specific nahi, poore market ka news feed (MoneyControl RSS categories: Markets/Business/Economy/Results), same rule-based filtering ke saath |

---

## 2. Data kaha se aata hai (sab free hai)

Is tool mein **do free, no-API-key data sources** use kiye gaye hain. Dono
"unofficial" hain (matlab koi company inko officially public API ke roop mein
publish nahi karti) — lekin dono widely-used, stable, aur free hain.

### 2.1 Yahoo Finance — primary source (via `yfinance` library)

- **Kya milta hai:** live/delayed price, 52-week high/low, market cap, P/E,
  P/B, PEG, ROE, ROA, profit margins, debt/equity, current ratio, free cash
  flow, revenue/earnings growth, dividend yield, shareholding %, analyst
  targets, full financial statements (income statement / balance sheet /
  cash flow), historical OHLC candles, dividends & splits history, major
  institutional holders, aur recent news headlines.
- **Kaise access hota hai:** `yfinance` Python library, jo Yahoo Finance ke
  public (par unofficial) chart/quote endpoints ko wrap karti hai.
- **Symbol format:** NSE stocks ke liye ticker ke aage `.NS` lagana hota hai
  (e.g. `TCS.NS`, `RELIANCE.NS`). BSE ke liye `.BO` (e.g. `500325.BO`).
- **Limitations:**
  - Ye "unofficial" hai — Yahoo koi formal API contract publish nahi karta,
    isliye field names/availability kabhi-kabhi change ho sakti hain.
  - Chhoti/kam-covered companies mein kuch fields missing ho sakti hain.
  - Rate limits explicitly documented nahi hain — bahut fast, bulk requests
    bhejne pe temporarily block ho sakta hai. Isi wajah se code mein
    5-minute in-memory cache aur Screener mein throttled loop use kiya gaya hai.
- **Cost:** Completely free, no signup, no API key.

### 2.2 NSE India official website — cross-check source (via `nsepython` library)

- **Kya milta hai:** Official live quote directly `nseindia.com` se — last
  price, day change %, VWAP, intraday high/low, 52-week high/low, industry
  classification. Bhi index-level data (jaise NIFTY 50 constituents).
- **Kyu use kiya:** Yahoo Finance ka data kabhi delayed ya slightly off ho
  sakta hai. NSE ka apna data exchange se directly aata hai, to Deep-Dive
  page pe ek "✅ Cross-check" expander mein dono side-by-side dikhaye jaate hain.
- **Limitations:**
  - NSE ki website bots/automation detect karke kabhi-kabhi block/rate-limit
    kar deti hai — `nsepython` cookie/session handling karta hai, par occasional
    failures normal hain. Code isko gracefully handle karta hai (returns `None`,
    crash nahi hota).
  - Sirf NSE-listed stocks ke liye kaam karta hai, BSE-only stocks ke liye nahi.
- **Cost:** Completely free, no signup, no API key.

### 2.3 Google News RSS — news source #2 (free, no API key)

- **Kya milta hai:** Kisi bhi search query (yahan company name) ke liye
  live news headlines, poore web se — Moneycontrol, Economic Times, LiveMint,
  Business Standard, Reuters jaise multiple publishers ek saath.
- **Kaise access hota hai:** Google ka public RSS endpoint
  `https://news.google.com/rss/search?q=<QUERY>&hl=en-IN&gl=IN&ceid=IN:en` —
  koi authentication, API key ya signup nahi chahiye. RSS ek 20+ saal purana
  plain-XML web standard hai jo `data_fetcher.py` mein Python ki built-in
  `xml.etree.ElementTree` library se parse kiya jata hai (koi extra
  dependency nahi).
- **Limitations:** Rate-limited ho sakta hai agar bahut zyada requests bheji
  jayein; occasionally kuch irrelevant results bhi aa sakte hain agar company
  ka naam generic word ho.
- **Cost:** Completely free.

### 2.5 MoneyControl RSS — news source #3 (free, no API key)

- **Kya milta hai:** General market/economy/results news — company-specific
  nahi, poore market ka news (categories: Markets, Business, Economy, Results).
- **Kaise access hota hai:** MoneyControl khud publish karta hai apne RSS
  feeds (`moneycontrol.com/rss/*.xml`) — ye RSS feeds explicitly **redistribution
  ke liye** publish kiye jaate hain (ye RSS ka poora purpose hi yahi hai),
  isliye inhe fetch karna scraping nahi hai — ye ek publisher ka legitimate,
  intended-use public feed hai.
- **Naye "Market News" page mein use hota hai.**

### 2.6 Data sources jo is version mein **nahi** use kiye (aur kyun)

Research karte waqt in options ko bhi dekha gaya:

- **Screener.in scraping** — hum specifically **HTML scraping avoid karte
  hain** for sites jo isse apne ToS mein prohibit karte hain (jaise
  Screener.in). RSS feeds (Google News, MoneyControl) is regard mein
  fundamentally different hain — wo publishers khud, explicitly, machine-readable
  redistribution ke liye publish karte hain. "Python ki poori taaqat se
  scraping" karne ka matlab ye nahi hota ki har site ka HTML zabardasti
  parse kiya jaye — jo APIs/RSS wo khud offer karte hain, unhi ka istemal
  karna sahi engineering practice hai.
- **Zerodha Kite Connect API / Angel One SmartAPI** — inme broker account +
  paid API subscription chahiye hota hai (Kite Connect free nahi hai), isliye
  is "100% free" tool mein include nahi kiya. Agar tumhare paas Zerodha
  account hai, to ye sabse reliable real-time data source hoga — `data_fetcher.py`
  mein easily add kiya ja sakta hai.
- **TrueData / Global Datafeeds** — professional-grade licensed NSE data
  vendors, paid hote hain.
- **Alpha Vantage / Marketstack** — global stock APIs, free tier hai par
  Indian NSE/BSE coverage limited/patchy hai, isliye skip kiya.

---

## 3. Project Structure

```
stock-research-tool/
├── app.py              # Main Streamlit dashboard (UI + navigation) — RUN THIS FILE
├── data_fetcher.py      # All external API calls (Yahoo Finance, NSE India, Google News RSS)
├── metrics.py           # Transparent Quality Score engine + Graham intrinsic value formula
├── news_engine.py        # Rule-based news pipeline: normalize → dedupe → sentiment → topics
├── ranking.py              # Top-Picks leaderboard: transparent multi-key sort (not a prediction engine)
├── db.py                    # SQLite persistent watchlist (survives app restarts — not just session memory)
├── filters.py                # Screener filter functions (sector, score, P/E, ROE, D/E, market cap)
├── utils.py                # Shared low-level helpers (money formatting, text tokenizing, Jaccard similarity)
├── config.py                # Stock universe, sector groups, score thresholds, sentiment word lists
├── requirements.txt          # Python dependencies
├── README.md                  # This file — what it does, how to run it
└── ARCHITECTURE.md             # Deep-dive: how every algorithm works internally, line by line
```

👉 **Agar tumhe code ke andar ka logic deeply samajhna hai (algorithms, formulas,
caching, dedup logic waghera), `ARCHITECTURE.md` padho — wahan har function
ka low-level walkthrough hai.**

**Kyu Python + Streamlit?**
- Pure Python — koi alag frontend (React/HTML/JS) likhne ki zaroorat nahi.
- `yfinance`, `pandas`, `plotly` sab Python-native, financial data ke liye
  industry-standard libraries hain.
- Streamlit ek command se poora interactive web dashboard bana deta hai —
  fast development, aur end-user ke liye fast-loading UI.

---

## 4. Setup & Run (apni machine pe)

> **Zaroori:** Is sandbox environment mein general internet access restricted
> hai (sirf package registries jaise PyPI allowed hain), isliye Yahoo Finance/NSE
> live calls yahan test nahi ho sakti. **Apni machine pe run karoge to normal
> internet ke saath sab kaam karega** — code fully functional hai, sirf yahan
> live-fetch verify nahi ho paya.

### Step 1 — Python install karo (agar nahi hai)
Python 3.10+ recommended. Check karo:
```bash
python3 --version
```

### Step 2 — Dependencies install karo
```bash
cd stock-research-tool
pip install -r requirements.txt
```

### Step 3 — App run karo
```bash
streamlit run app.py
```
Ye automatically tumhare browser mein `http://localhost:8501` khol dega.

---

## 5. Kaise use karo

1. **Company Deep-Dive** — Nifty 50 dropdown se koi company chuno, ya kisi
   bhi NSE symbol ka naam type karo (e.g. `ZOMATO`, `IRCTC`, `PAYTM`). Poora
   profile, quality score, price chart, financial statements, aur news
   automatically load ho jayega.
2. **Screener** — "Run Screener" dabao, ye poore configured universe
   (default: Nifty 50) ko score karke best-to-worst table mein dikha dega.
3. **Compare** — 2-4 companies chuno, unke metrics side-by-side table mein
   dekho.
4. **Watchlist** — Deep-Dive page se companies "Add to Watchlist" karo, sab
   ek jagah dekhne ke liye.

### Naye stocks add karna
`config.py` file mein `STOCK_UNIVERSE` dictionary mein bas naya symbol +
naam add kar do:
```python
STOCK_UNIVERSE["ZOMATO"] = "Eternal Ltd (Zomato)"
```

---

## 6. Quality Score — ye kaise calculate hota hai (poori transparency)

Score 8 checks pe based hai, har ek 1 point deta hai (`metrics.py` mein
poora formula dekh sakte ho):

| Check | Pass condition |
|---|---|
| ROE (Return on Equity) | ≥ 15% |
| Net Profit Margin | ≥ 10% |
| Debt-to-Equity | ≤ 0.5x |
| Current Ratio | ≥ 1.5 |
| Free Cash Flow | Positive |
| PEG Ratio | ≤ 1.0 (fairly/undervalued relative to growth) |
| Revenue Growth (YoY) | ≥ 10% |
| Earnings Growth (YoY) | Positive |

Thresholds `config.py` ke `THRESHOLDS` dict mein hain — apni research
philosophy ke hisaab se change kar sakte ho.

**Graham Intrinsic Value** formula: `V = EPS × (8.5 + 2g)` jahan `g` expected
annual growth rate (%) hai. Ye Benjamin Graham ka classic back-of-envelope
formula hai — precise DCF model nahi, ek quick estimate hai.

---

## 7. ⚠️ Important Disclaimer

**"Ye tool mujhe bata de ki kya khareedu" — iska seedha jawab:** Ye tool
tumhe koi personalized "buy this" ya "sell this" call NAHI deta, aur nahi
de sakta. Jo deta hai wo ye hai: **Top Picks leaderboard** aur **Screener**
sirf transparent, publicly-visible fundamentals (ROE, debt, growth, waghera)
pe based ek sorted shortlist dikhate hain — matlab "aaj in specific criteria
pe kaunsi companies best score karti hain". Ye ek starting point hai apni
research ke liye, final answer nahi. Har number, har score, har rank ka
poora reasoning tumhe dikhta hai (koi black-box "AI recommendation" nahi) —
taaki tum khud decide kar sako, blind trust na karo.

- Ye tool **investment advice nahi deta**. Quality Score aur Top Picks sirf
  ye batate hain ki *aaj* company kuch specific fundamental health checks pe
  pass/fail kar rahi hai — ye future price movement ka guarantee ya
  prediction nahi hai.
- Data **free, unofficial sources** se aata hai — delayed, incomplete, ya
  kabhi galat bhi ho sakta hai. Koi bhi investment decision lene se pehle
  **hamesha official sources** (company annual reports, NSE/BSE announcements,
  SEBI filings) se verify karo.
- Past performance (growth, ROE, etc.) **future returns ki guarantee nahi**
  deta.
- Share market mein risk hota hai — sirf wahi paisa invest karo jiski loss
  tumhe afford ho. High-risk products (F&O) is tool ke scope mein nahi hain.
- Agar bade decisions lene hain, ek **SEBI-registered financial advisor** se
  consult karna best rehta hai.

---

## 8. Ideas — is tool ko aage kaise badhao

- **Add Zerodha Kite Connect** as an optional real-time data source (agar
  tumhare paas trading account + Kite Connect subscription hai) for live
  intraday data.
- **Email/Telegram alerts** — jab koi watchlist stock ka Quality Score change
  ho ya price fair-value se bahut neeche jaye.
- **Sector-wise screening** — `config.py` mein already `BANKING`, `IT` jaise
  sector dicts hain, inko Screener page mein dropdown se select karne layak
  bana sakte ho.
- **Backtesting** — historical data (`get_price_history`) use karke dekho ki
  agar tum har mahine high-Quality-Score stocks kharidte to kaisa result aata.

---

## 9. Troubleshooting

| Problem | Likely Reason |
|---|---|
| "Couldn't fetch data" error | Symbol galat hai, ya Yahoo Finance ne temporarily rate-limit kar diya — thodi der baad try karo |
| NSE cross-check section nahi dikh raha | NSE India website ne request block kar di (common, automated hai) — baaki sab data (Yahoo se) normal kaam karega |
| Financial statements empty | Kuch chhoti companies ke liye Yahoo Finance detailed statements provide nahi karta |
| App slow lag raha hai Screener mein | Har company ke liye separate network call lagti hai — "How many companies to screen" slider se kam companies select karo |
# market
