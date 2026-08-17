# ARCHITECTURE.md — Poora system deeply samjho (low-level)

Ye document batata hai ki har file **andar se kaise kaam karti hai** — sirf
"kya karti hai" nahi, balki "kaise karti hai" (algorithms, data structures,
formulas). README.md "kya hai / kaise use karein" cover karta hai; ye file
"internals" cover karti hai.

---

## 1. Poora data flow (bird's eye view)

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Yahoo Finance   │     │   NSE India       │     │  Google News    │
│  (yfinance lib)  │     │  (nsepython lib)  │     │  RSS (requests) │
└────────┬─────────┘     └────────┬─────────┘     └────────┬────────┘
         │                        │                         │
         └───────────┬────────────┴────────────┬────────────┘
                      ▼                         ▼
              data_fetcher.py            data_fetcher.py
           (overview, financials,      (get_google_news_rss)
            price history, news)
                      │                         │
                      ▼                         ▼
                metrics.py               news_engine.py
          (score_company, Graham    (normalize → dedupe → tag
              intrinsic value)       sentiment → tag topics)
                      │                         │
                      └───────────┬─────────────┘
                                   ▼
                             filters.py
                    (sector/score/PE/ROE/D-E/mcap filters
                     for screener; sentiment/topic/keyword
                     filters for news)
                                   │
                                   ▼
                                app.py
                    (Streamlit UI — renders everything,
                     wires up filter widgets to the
                     functions above)
```

Design principle: **UI (app.py) kabhi bhi seedha network call nahi karta.**
Har network/data operation `data_fetcher.py` mein hai. Har calculation
(scoring, sentiment, filtering) alag-alag pure-function files mein hai.
Isse testing aasan hai (jaisa upar humne bina Streamlit chalaye, seedhe
functions test kiye) aur agar kal ko koi field ya data source change ho,
sirf ek file edit karni padegi.

---

## 2. `utils.py` — building blocks

### `fmt_money(value)`
Indian numbering system convert karta hai:
- `value / 1e7` → Crore (kyunki 1 Crore = 1,00,00,000 = 10^7)
- `value / 1e5` → Lakh (1 Lakh = 1,00,000 = 10^5)

### `tokenize(text)` — text ko words ke set mein todna
Regex `[a-zA-Z0-9]+` use karta hai. Ye kaam karta hai character-by-character:
string ko scan karta hai, jahan bhi letters/digits ki lagatar sequence
milti hai, use ek "token" bana deta hai; baaki sab (spaces, punctuation,
emoji) discard ho jata hai.

```
Input:  "TCS's profit jumps 15%!"
Regex matches: ["TCS", "s", "profit", "jumps", "15"]
```
(Note: apostrophe `'s` alag token ban jata hai — ye ek simplification hai,
production NLP tokenizers isse better handle karte hain, par is scale ke
project ke liye ye kaafi hai.)

### `jaccard_similarity(set_a, set_b)`
Formula: `|A ∩ B| / |A ∪ B|`

```
A = {"tcs", "profit", "jumps", "15"}
B = {"tcs", "profit", "rises", "12"}

A ∩ B (common)  = {"tcs", "profit"}          → size 2
A ∪ B (all)     = {"tcs","profit","jumps","15","rises","12"}  → size 6

Jaccard = 2/6 = 0.333
```
0.333 < 0.6 threshold → algorithm inhe **duplicate nahi** manega (kyunki sirf
2 words common hain, baaki sab different). Ye technique O(1) per-pair-comparison
hai (set intersection Python mein hash-based, average O(min(len(A), len(B)))).

---

## 3. `data_fetcher.py` — network layer internals

### Caching (`_CACHE` dict)
```python
_CACHE = {}                    # key: (function_name, symbol) -> (timestamp, value)
_CACHE_TTL_SECONDS = 300       # 5 minutes
```
Streamlit ek **rerun-on-every-interaction** model follow karta hai — jaise
hi tum koi dropdown change karte ho, poora `app.py` script top-se-bottom
phir se chalta hai. Bina caching ke, ye matlab hota har click pe naya
network call. `_cache_get`/`_cache_set` isse rokte hain: agar last 5 minute
mein wahi symbol fetch hua hai, cached value return ho jata hai, network
call skip.

```python
def _cache_get(key):
    entry = _CACHE.get(key)
    if entry is None:
        return None
    ts, value = entry
    if time.time() - ts > _CACHE_TTL_SECONDS:   # stale check
        return None
    return value
```
Ye ek **manual TTL (time-to-live) cache** hai — production systems mein
Redis jaisa external cache use hota, yahan process-memory (Python dict)
kaafi hai kyunki Streamlit ek hi process mein chalta hai.

### `_pct(value)` — ratio ko percentage mein normalize karna
Yahoo Finance kai fields **decimal ratio** ke roop mein deta hai (e.g. ROE
`0.153` matlab 15.3%), UI mein hume percentage chahiye:
```python
def _pct(value):
    return round(float(value) * 100, 2)
```

### `_de_ratio(value)` — heuristic normalization
Yahoo Finance ka `debtToEquity` field kabhi ratio (`0.45`) format mein aata
hai, kabhi "percent-like" number (`45.2`) format mein — ye ticker-to-ticker
inconsistent hai (Yahoo ka apna data quality issue). Isliye ek heuristic:
```python
return round(v / 100, 2) if v > 5 else round(v, 2)
```
Logic: agar value 5 se zyada hai, wo shayad already "x100" scale mein hai
(kyunki real-world D/E ratio shaayad hi 5x se upar hota hai), to /100 karo.

### `get_google_news_rss(query)` — raw XML parsing (low-level)
```python
root = ET.fromstring(resp.content)          # poori XML string ko tree structure mein parse karta hai
items = root.findall("./channel/item")       # XPath jaisa query: <rss><channel> ke andar sab <item> dhoondo
```
`ElementTree` Python ka **built-in** XML parser hai (`xml.etree.ElementTree`)
— koi extra library install nahi karni padi. RSS feed ka structure:
```xml
<rss><channel>
  <item>
    <title>...</title>
    <link>...</link>
    <pubDate>...</pubDate>
    <source>...</source>
  </item>
  ...
</channel></rss>
```
Har `<item>` element ke andar `.find("title")` us item ke pehle `<title>`
child ko dhoondta hai aur uska `.text` (andar ka plain text) return karta hai.

---

## 4. `metrics.py` — scoring engine internals

`score_company()` ek **checklist pattern** follow karta hai:
```python
def check(label, condition, detail):
    passed = bool(condition)
    breakdown.append({...})     # audit trail — har decision record hota hai
    return 1 if passed else 0

score += check("ROE", roe >= 15, f"ROE = {roe}%")
```
Har check independent hai — agar ek metric missing hai (None), wo check
automatically **fail** ho jata hai (kyunki `None >= 15` False hai in Python
after the `roe is not None and` guard), par `breakdown` mein clearly likha
jata hai "data unavailable" — isse tumhe pata chalta hai ki score kam kyun
hai: company weak hai, ya sirf data missing hai.

`graham_intrinsic_value()` — seedha formula, koi optimization/ML nahi:
```
V = EPS × (8.5 + 2g)
```
`8.5` Graham ka assumed no-growth P/E multiple hai (1962 ke revised paper
se), `g` expected annual growth % hai. Simple algebra, calculator jaisa.

---

## 5. `news_engine.py` — rule-based NLP pipeline (detailed)

Ye poore project ka sabse "algorithmic" hissa hai. Step-by-step:

### Step A — Normalize
Yahoo aur Google RSS alag JSON/XML shapes dete hain. `_normalize_yahoo_item`
aur `_normalize_google_item` dono ko **same shape** mein convert karte hain:
`{title, link, publisher, published, source}`. Ye "adapter pattern" hai —
naya source add karna ho (kal ko Reuters RSS, Moneycontrol RSS, etc.) to
bas ek naya `_normalize_X_item()` function likho, baaki pipeline untouched.

### Step B — Deduplicate (Jaccard-based)
```python
for item in items:
    tokens = tokenize(item['title'])
    if any(jaccard_similarity(tokens, existing) >= 0.6 for existing in unique_token_sets):
        skip  # duplicate
    else:
        keep
```
Time complexity: O(n²) where n = number of headlines (~20-25 max), so
worst case ~600 comparisons — trivial for a computer, no performance
concern at this scale.

### Step C — Sentiment (lexicon/keyword counting)
```
score = |tokens ∩ POSITIVE_WORDS| - |tokens ∩ NEGATIVE_WORDS|
```
`POSITIVE_WORDS` aur `NEGATIVE_WORDS` (config.py) hand-curated sets hain —
finance-domain-specific words (jaise "profit", "surge", "downgrade",
"probe"). Ye **General Inquirer / Loughran-McDonald** jaise classic
finance-sentiment-lexicon approaches se inspired hai (academic finance NLP
mein decades se use hoti hai, ML se pehle bhi) — deterministic, explainable,
audit-able. Trade-off: sarcasm, negation ("not profitable"), context nahi
samajhta — ek proper transformer-based sentiment model isse better hoga,
par wo "AI" hai, jo explicitly avoid karne ko bola gaya tha.

### Step D — Topic tagging
Set intersection + substring match (multi-word phrases jaise "job cuts"
ke liye, kyunki tokenize() unhe 2 alag tokens mein tod deta hai):
```python
if tokens & keywords or any(kw in normalized_title for kw in keywords if " " in kw):
```

### Step E — Filtering
Simple sequential AND-filter — Python list comprehensions ki chain, koi
database/SQL involved nahi, sab in-memory Python lists pe operate karta hai.

---

## 6. `filters.py` — screener filter pipeline

Same "funnel" pattern jaisa news filtering mein:
```python
result = rows
result = filter_by_sector(result, sector)
result = filter_by_score_range(result, min, max)
result = filter_by_numeric_range(result, "P/E", lo, hi)
...
return result
```
Har filter function **pure** hai (no side effects, naya list return karta
hai). `filter_by_numeric_range` generic hai — same function `P/E`, `ROE %`,
`Debt/Equity`, kisi bhi numeric field pe kaam karta hai, field name string
ke roop mein pass karke (`r.get(field)` — Python dict dynamic key lookup).

Missing values (`None`) explicitly **exclude** hoti hain range filters se:
```python
if value is None:
    continue   # is row ko result mein include hi nahi karte
```
Design decision: agar data missing hai, hum use "matches" nahi maante —
taaki result list mein sirf confidently-matching companies rahe, false
positives na aayein.

## 6.5 `ranking.py` — Top Picks leaderboard (multi-key sort, not prediction)

`rank_top_picks()` do steps mein kaam karta hai:

**Step 1 — Quality floor:** `min_score_pct` (default 60) se neeche wali
companies list se hi hata di jaati hain (list comprehension filter).

**Step 2 — Multi-key sort:**
```python
def sort_key(r):
    score = r.get("Score %", 0)
    pe = r.get("P/E")
    pe_for_sort = pe if pe is not None and pe > 0 else math.inf
    return (-score, pe_for_sort)

ranked = sorted(eligible, key=sort_key)
```
Python `tuple` comparison **lexicographic** hoti hai — pehle first element
(`-score`) compare hota hai; agar wo equal hai tabhi second element (`pe_for_sort`)
dekha jata hai. Isliye:
- Primary sort: Score % (descending, `-score` se negate karke)
- Tie-breaker: P/E (ascending — lower P/E ko preference, jo Graham-style
  "cheaper relative to earnings" bias hai)
- Missing P/E (`None`) ko `math.inf` (infinity) treat kiya jata hai taaki wo
  hamesha list ke end mein jaye — missing data ko kabhi "best" nahi manna.

`sorted()` internally Python ka **Timsort** algorithm use karta hai —
O(n log n) time complexity, stable sort (equal keys ka relative order
preserve hota hai).

**Ye "prediction" kyun nahi hai:** Koi historical price data is calculation
mein input nahi hota, koi statistical model fit nahi hota. Ye sirf ek
sorting operation hai un numbers pe jo already, transparently calculate ho
chuke hain (`metrics.score_company()` se). Isliye ye "confidence score" ya
"probability of going up" jaisi cheez claim nahi karta — sirf "aaj in
metrics pe kaun best hai" batata hai.

---

## 7. `app.py` — Streamlit-specific internals

### Rerun model
Streamlit apps **stateless scripts** ki tarah likhe jaate hain — har user
interaction (button click, dropdown change) pe poora `app.py` top-to-bottom
phir se run hota hai. Isliye:
- `st.session_state` use hota hai cheezein persist karne ke liye (watchlist,
  screener results) — normal Python variables reset ho jaate reruns ke beech.
- Caching (`data_fetcher._CACHE`) zaroori hai taaki rerun pe wahi data phir
  se network se na aaye.

### Widget keys (`key=f"sent_{symbol}"`)
Jab same widget type (jaise `selectbox`) multiple jagah render hota hai
alag-alag context mein, Streamlit ko unique `key` chahiye taaki wo confuse
na ho ki kaunsa widget kaunsi state hold kar raha hai. Isliye symbol ko
key mein embed kiya gaya hai.

---

## 6.7 `db.py` — persistent watchlist (SQLite internals)

Watchlist pehle `st.session_state` (RAM) mein thi — app restart hote hi
gayab. Ab `sqlite3` (Python ka **built-in** module, koi install nahi
chahiye) use karke ek local file `stocklens.db` mein permanently save hoti
hai.

**Schema:**
```sql
CREATE TABLE IF NOT EXISTS watchlist (
    symbol TEXT PRIMARY KEY,   -- e.g. "TCS" — PRIMARY KEY khud duplicate rokta hai
    added_at REAL NOT NULL     -- unix timestamp (time.time())
)
```

**Parameterized queries (SQL injection se bachne ka tareeka):**
```python
conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol,))
```
`?` ek placeholder hai — SQLite driver `symbol` value ko safely substitute
karta hai, use kabhi SQL "code" ki tarah treat nahi karta. Agar iski jagah
f-string use karte (`f"...symbol = '{symbol}'"`), to koi malicious input
(jaise `TCS'; DROP TABLE watchlist; --`) poori table delete kar sakta tha —
ye **SQL injection** attack ka classic example hai. Rule: **user input ko
kabhi SQL string mein directly concatenate mat karo, hamesha `?` placeholders
use karo.**

**Context manager (`with sqlite3.connect(...) as conn:`)** — Python ka
"guaranteed cleanup" pattern. Chahe block ke andar error aaye ya na aaye,
`with` khatam hote hi connection automatically close ho jata hai (jaisa
`try/finally` manually likhne se hota, par cleaner syntax mein).

---

## 8. Extend karne ke liye starting points

- Naya data source add karna → `data_fetcher.py` mein ek naya function,
  phir usko jahan use karna hai wahan call karo (overview/news/screener).
- Naya sentiment word add karna → sirf `config.py` ke `POSITIVE_WORDS` /
  `NEGATIVE_WORDS` sets mein add karo, baaki code automatically pick karega.
- Naya filter add karna → `filters.py` mein ek naya `filter_by_X()` function,
  `apply_all_filters()` mein wire karo, `app.py` mein UI widget add karo.
