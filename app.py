"""
app.py
------
Streamlit dashboard — the single entry point for the whole tool.

Run with:
    streamlit run app.py

Pages (left sidebar):
  1. Company Deep-Dive   — search any NSE symbol, see everything about it
  2. Screener            — score the whole starter universe, sort by Quality Score
  3. Compare              — side-by-side comparison of up to 4 companies
  4. Watchlist            — save companies to revisit later (session-only by default)
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import data_fetcher as df_
import metrics
import filters as flt
import news_engine as ne
import ranking
import db
from utils import fmt_money
from config import STOCK_UNIVERSE, THRESHOLDS, NEWS_TOPIC_KEYWORDS

st.set_page_config(page_title="StockLens India", page_icon="📊", layout="wide")

# Ek baar app start hote hi SQLite table ready kar do (agar pehle se nahi hai).
db.init_db()

# ---------------------------------------------------------------------------
# Session state init
# ---------------------------------------------------------------------------
# Watchlist ab session_state mein NAHI, seedha SQLite (db.py) mein persist
# hoti hai — matlab app band karke dobara kholne pe bhi watchlist waisi ki
# waisi milegi. session_state ka istemal ab sirf Screener ke results cache
# karne ke liye hota hai (wo intentionally temporary hai, restart pe reset
# hona theek hai — fresh data fetch honi chahiye).

def add_to_watchlist(symbol: str):
    db.add_symbol(symbol)


def remove_from_watchlist(symbol: str):
    db.remove_symbol(symbol)


def get_watchlist() -> list[str]:
    return db.get_all_symbols()


# ---------------------------------------------------------------------------
# Shared UI helpers
# ---------------------------------------------------------------------------

def render_disclaimer():
    st.caption(
        "⚠️ Educational research tool only — not investment advice. Data comes from free, "
        "unofficial public sources (Yahoo Finance, NSE India website) and may be delayed, "
        "incomplete, or occasionally wrong. Always verify with official sources before "
        "investing, and consider consulting a SEBI-registered advisor."
    )


def metric_tile(label, value, help_text=None):
    st.metric(label, value if value is not None else "N/A", help=help_text)


def render_overview(overview: dict):
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.subheader(f"{overview.get('name') or overview.get('symbol')}")
        st.caption(f"{overview.get('sector') or '—'} · {overview.get('industry') or '—'}")
    with col2:
        price = overview.get("current_price")
        prev = overview.get("previous_close")
        delta = None
        if price is not None and prev:
            delta = f"{price - prev:+.2f} ({(price-prev)/prev*100:+.2f}%)"
        metric_tile("Current Price (₹)", price, "Last traded price, Yahoo Finance (delayed).")
        st.caption(delta or "")
    with col3:
        mc = overview.get("market_cap")
        mc_str = f"₹{mc/1e7:,.0f} Cr" if mc else "N/A"
        metric_tile("Market Cap", mc_str)

    st.divider()

    # --- Cross-check against official NSE quote if available ---
    nse_quote = df_.get_nse_live_quote(overview.get("symbol", ""))
    if nse_quote:
        with st.expander("✅ Cross-check: Official NSE India live quote"):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("NSE Last Price", nse_quote.get("last_price"))
            c2.metric("Day Change %", nse_quote.get("pct_change"))
            c3.metric("52W High", nse_quote.get("week_52_high"))
            c4.metric("52W Low", nse_quote.get("week_52_low"))
            st.caption("Source: NSE India official website (via nsepython) — independent of Yahoo Finance above.")

    st.markdown("#### Valuation")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("P/E (TTM)", overview.get("pe_ratio_ttm"))
    c2.metric("P/B", overview.get("pb_ratio"))
    c3.metric("PEG", overview.get("peg_ratio"))
    c4.metric("EV/EBITDA", overview.get("ev_to_ebitda"))

    st.markdown("#### Profitability")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("ROE %", overview.get("roe_pct"))
    c2.metric("ROA %", overview.get("roa_pct"))
    c3.metric("Net Margin %", overview.get("net_profit_margin_pct"))
    c4.metric("Operating Margin %", overview.get("operating_margin_pct"))

    st.markdown("#### Leverage & Liquidity")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Debt/Equity", overview.get("debt_to_equity"))
    c2.metric("Current Ratio", overview.get("current_ratio"))
    c3.metric("Quick Ratio", overview.get("quick_ratio"))
    fcf = overview.get("free_cashflow")
    c4.metric("Free Cash Flow", f"₹{fcf/1e7:,.1f} Cr" if fcf else "N/A")

    st.markdown("#### Growth & Dividends")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Revenue Growth % (YoY)", overview.get("revenue_growth_pct"))
    c2.metric("Earnings Growth % (YoY)", overview.get("earnings_growth_pct"))
    c3.metric("Dividend Yield %", overview.get("dividend_yield_pct"))
    c4.metric("Payout Ratio %", overview.get("payout_ratio_pct"))

    st.markdown("#### Ownership")
    c1, c2, c3 = st.columns(3)
    c1.metric("Insider Holding %", overview.get("held_by_insiders_pct"))
    c2.metric("Institutional Holding %", overview.get("held_by_institutions_pct"))
    c3.metric("Shares Outstanding", f"{overview.get('shares_outstanding'):,}" if overview.get("shares_outstanding") else "N/A")

    if overview.get("summary"):
        with st.expander("📄 Business Summary"):
            st.write(overview["summary"])


def render_score(overview: dict):
    result = metrics.score_company(overview)
    st.markdown("### 🎯 Quality Score (rules-based, fully transparent)")
    st.progress(result["percentage"] / 100)
    st.write(f"**{result['score']} / {result['max_score']}** checks passed ({result['percentage']}%)")

    for item in result["breakdown"]:
        icon = "✅" if item["passed"] else "❌"
        st.write(f"{icon} **{item['check']}** — {item['detail']}")

    eps = overview.get("eps_ttm")
    growth = overview.get("earnings_growth_pct")
    intrinsic = metrics.graham_intrinsic_value(eps, None, growth)
    if intrinsic:
        price = overview.get("current_price")
        st.markdown("### 📐 Graham Intrinsic Value Estimate")
        c1, c2, c3 = st.columns(3)
        c1.metric("Estimated Intrinsic Value (₹)", intrinsic)
        c2.metric("Current Price (₹)", price)
        if price:
            gap = (intrinsic - price) / price * 100
            c3.metric("Gap vs Current Price", f"{gap:+.1f}%")
        st.caption(
            "Graham formula: V = EPS × (8.5 + 2g). A rough, decades-old back-of-envelope "
            "estimate — treat as one input among many, not a precise fair value."
        )


def render_price_chart(symbol: str):
    period = st.selectbox("Chart period", ["3mo", "6mo", "1y", "2y", "5y", "max"], index=2, key=f"period_{symbol}")
    hist = df_.get_price_history(symbol, period=period)
    if hist.empty:
        st.info("No price history available.")
        return
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.75, 0.25], vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(
        x=hist.index, open=hist["Open"], high=hist["High"], low=hist["Low"], close=hist["Close"],
        name="Price"
    ), row=1, col=1)
    fig.add_trace(go.Bar(x=hist.index, y=hist["Volume"], name="Volume"), row=2, col=1)
    fig.update_layout(height=550, xaxis_rangeslider_visible=False, showlegend=False,
                       margin=dict(t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)


def render_financial_statements(symbol: str):
    stmts = df_.get_financial_statements(symbol)
    tabs = st.tabs(["Income Statement", "Balance Sheet", "Cash Flow"])
    with tabs[0]:
        if not stmts["income_statement"].empty:
            st.dataframe(stmts["income_statement"], use_container_width=True)
        else:
            st.info("Not available for this company.")
    with tabs[1]:
        if not stmts["balance_sheet"].empty:
            st.dataframe(stmts["balance_sheet"], use_container_width=True)
        else:
            st.info("Not available for this company.")
    with tabs[2]:
        if not stmts["cash_flow"].empty:
            st.dataframe(stmts["cash_flow"], use_container_width=True)
        else:
            st.info("Not available for this company.")


def render_news_section(symbol: str, company_name: str):
    """
    News block — 2 free sources (Yahoo Finance + Google News RSS) combined,
    de-duplicated, and tagged with rule-based sentiment + topic labels
    (see news_engine.py for the full algorithm, no AI/ML model involved).
    The 3 dropdowns below just filter the already-tagged list in-memory.
    """
    st.markdown("### 📰 News (rule-based filtered, no AI)")
    st.caption(
        "Sources: Yahoo Finance news feed + Google News RSS search. Sentiment and "
        "topic tags are computed with plain keyword matching (see news_engine.py) — "
        "deterministic, not a machine-learning prediction."
    )

    with st.spinner("Fetching & processing news..."):
        news_items = ne.get_processed_news(symbol, company_name)

    if not news_items:
        st.info("No news found for this company right now.")
        return

    c1, c2, c3 = st.columns(3)
    sentiment_choice = c1.selectbox("Sentiment", ["All", "Positive", "Negative", "Neutral"], key=f"sent_{symbol}")
    topic_choice = c2.selectbox("Topic", ["All"] + list(NEWS_TOPIC_KEYWORDS.keys()), key=f"topic_{symbol}")
    keyword = c3.text_input("Keyword search", key=f"kw_{symbol}")

    filtered = ne.filter_news(news_items, sentiment=sentiment_choice, topic=topic_choice, keyword=keyword)
    st.caption(f"Showing {len(filtered)} of {len(news_items)} headlines after filters (and de-duplication).")

    sentiment_color = {"Positive": "green", "Negative": "red", "Neutral": "gray"}
    for item in filtered:
        color = sentiment_color.get(item["sentiment"], "gray")
        topics_str = ", ".join(item["topics"]) if item["topics"] else "—"
        with st.container(border=True):
            st.markdown(f"**[{item['title']}]({item['link']})**")
            badge = f":{color}[{item['sentiment']}]"
            st.caption(f"{badge} · Topics: {topics_str} · Source: {item['source']} ({item.get('publisher', '')})")


# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------
st.sidebar.title("📊 StockLens India")
page = st.sidebar.radio("Navigate", ["Company Deep-Dive", "Screener (score all)", "Market News", "Compare", "Watchlist"])
st.sidebar.divider()
st.sidebar.caption(f"⭐ Watchlist: {len(get_watchlist())} companies (saved permanently)")
render_disclaimer()

# ---------------------------------------------------------------------------
# Page 1: Company Deep-Dive
# ---------------------------------------------------------------------------
if page == "Company Deep-Dive":
    st.title("Company Deep-Dive")

    options = [f"{sym} — {name}" for sym, name in STOCK_UNIVERSE.items()]
    choice = st.selectbox("Pick from Nifty 50, or type any NSE symbol below", ["(custom symbol)"] + options)
    if choice == "(custom symbol)":
        symbol = st.text_input("Enter NSE symbol (e.g. TCS, INFY, ZOMATO)", value="TCS").strip().upper()
    else:
        symbol = choice.split(" — ")[0]

    if symbol:
        colA, colB = st.columns([5, 1])
        with colB:
            if db.is_in_watchlist(symbol):
                if st.button("★ Remove", key="rm_wl"):
                    remove_from_watchlist(symbol)
                    st.rerun()
            else:
                if st.button("☆ Add to Watchlist", key="add_wl"):
                    add_to_watchlist(symbol)
                    st.rerun()

        with st.spinner(f"Fetching data for {symbol}..."):
            overview = df_.get_company_overview(symbol)

        if overview.get("error") and not overview.get("name"):
            st.error(f"Couldn't fetch data for '{symbol}'. Check the symbol is correct and try again.")
        else:
            render_overview(overview)
            st.divider()
            render_score(overview)
            st.divider()
            st.markdown("### 📈 Price Chart")
            render_price_chart(symbol)
            st.divider()
            st.markdown("### 📑 Financial Statements (Yahoo Finance)")
            render_financial_statements(symbol)
            st.divider()
            render_news_section(symbol, overview.get("name", symbol))

# ---------------------------------------------------------------------------
# Page 2: Screener
# ---------------------------------------------------------------------------
elif page == "Screener (score all)":
    st.title("Screener — Quality Score across the universe")
    st.caption(
        "Scores every company in the configured universe (config.py → STOCK_UNIVERSE) "
        "using the same transparent rules-based checks as the Deep-Dive page. "
        "This can take a minute since each company needs its own network call."
    )

    max_n = st.slider("How many companies to screen (fewer = faster)", 5, len(STOCK_UNIVERSE), 15)
    run = st.button("Run Screener", type="primary")

    # Screened results persist in session_state so filters below can be
    # tweaked without re-fetching data from the network every time.
    if run:
        rows = []
        progress = st.progress(0.0)
        symbols = list(STOCK_UNIVERSE.items())[:max_n]
        for i, (sym, name) in enumerate(symbols):
            overview = df_.get_company_overview(sym)
            result = metrics.score_company(overview)
            mcap = overview.get("market_cap")
            rows.append({
                "Symbol": sym,
                "Name": name,
                "Sector": overview.get("sector"),
                "Score": f"{result['score']}/{result['max_score']}",
                "Score %": result["percentage"],
                "Price (₹)": overview.get("current_price"),
                "P/E": overview.get("pe_ratio_ttm"),
                "ROE %": overview.get("roe_pct"),
                "Debt/Equity": overview.get("debt_to_equity"),
                "Rev Growth %": overview.get("revenue_growth_pct"),
                "Market Cap (Cr)": round(mcap / 1e7, 0) if mcap else None,
                "Market Cap (raw)": mcap,
            })
            progress.progress((i + 1) / len(symbols))
        progress.empty()
        st.session_state.screener_rows = rows

    rows = st.session_state.get("screener_rows")
    if not rows:
        st.info("Click 'Run Screener' to fetch and score companies, then filter the results below.")
    else:
        # --- Top Picks leaderboard ---
        # IMPORTANT FRAMING: this is a deterministic SORT of already-computed,
        # fully-transparent metrics — not a prediction and not personalized
        # advice. See ranking.py for the exact algorithm (multi-key sort:
        # Quality Score desc, then P/E asc as a tie-breaker).
        st.markdown("### 🏆 Top Picks (by Quality Score — not investment advice)")
        st.caption(
            "This is a plain sort, not a forecast: the companies below simply passed "
            "the most fundamental health checks (see the Quality Score breakdown on the "
            "Deep-Dive page) among what was screened. A high score describes today's "
            "financials — it does not predict tomorrow's price. Please do your own "
            "research (or talk to a SEBI-registered advisor) before acting on any of this."
        )
        top_picks = ranking.rank_top_picks(rows, top_n=5, min_score_pct=60)
        if not top_picks:
            st.info("No company crossed the 60% Quality Score floor in this batch — try screening more companies.")
        else:
            cols = st.columns(len(top_picks))
            for col, item in zip(cols, top_picks):
                with col:
                    st.metric(f"#{item['Rank']} {item['Symbol']}", f"{item['Score %']}%",
                               help=ranking.explain_ranking(item))
                    st.caption(item.get("Name", ""))

        st.divider()

        st.markdown("#### 🔍 Filters")
        sectors = ["All"] + flt.unique_sectors(rows)
        f1, f2 = st.columns(2)
        sector_choice = f1.selectbox("Sector", sectors)
        score_range = f2.slider("Quality Score % range", 0, 100, (0, 100))

        f3, f4, f5 = st.columns(3)
        pe_range = f3.slider("P/E range", 0, 200, (0, 200))
        roe_range = f4.slider("ROE % range", -50, 100, (-50, 100))
        de_max = f5.slider("Max Debt/Equity", 0.0, 5.0, 5.0, step=0.1)

        mcap_range = st.slider("Market Cap range (₹ Crore)", 0, 2_000_000, (0, 2_000_000), step=1000)

        filtered_rows = flt.apply_all_filters(
            rows,
            sector=sector_choice,
            min_score_pct=score_range[0], max_score_pct=score_range[1],
            pe_range=pe_range,
            roe_range=roe_range,
            de_max=de_max,
            mcap_range_cr=mcap_range,
        )

        display_cols = ["Symbol", "Name", "Sector", "Score", "Score %", "Price (₹)",
                         "P/E", "ROE %", "Debt/Equity", "Rev Growth %", "Market Cap (Cr)"]
        result_df = pd.DataFrame(filtered_rows)[display_cols].sort_values("Score %", ascending=False).reset_index(drop=True) \
            if filtered_rows else pd.DataFrame(columns=display_cols)

        st.markdown(f"#### Results — {len(filtered_rows)} of {len(rows)} companies match filters")
        st.dataframe(result_df, use_container_width=True, height=500)
        st.caption(
            "Sorted by Quality Score — higher means more of the fundamental health checks "
            "passed *today*, not a forecast of returns. Visit the Deep-Dive page for the "
            "full breakdown of any company."
        )

elif page == "Market News":
    st.title("📰 Market News (general, rule-based filtered)")
    st.caption(
        "Source: MoneyControl public RSS feeds (Markets/Business/Economy/Results) — "
        "general market news, not tied to one company. Same rule-based sentiment/topic "
        "tagging as the Deep-Dive news section (no AI/ML model)."
    )

    category = st.selectbox("Category", list(df_.MONEYCONTROL_RSS_FEEDS.keys()))
    with st.spinner("Fetching market news..."):
        raw = df_.get_moneycontrol_rss(category, limit=25)
        normalized = [ne._normalize_google_item(item) for item in raw]  # same flat shape works
        normalized = [n for n in normalized if n]
        deduped = ne.deduplicate_news(normalized)
        processed = []
        for item in deduped:
            s = ne.tag_sentiment(item["title"])
            t = ne.tag_topics(item["title"])
            processed.append({**item, **s, "topics": t})

    if not processed:
        st.info("Couldn't fetch market news right now — try again shortly.")
    else:
        c1, c2, c3 = st.columns(3)
        sentiment_choice = c1.selectbox("Sentiment", ["All", "Positive", "Negative", "Neutral"], key="mn_sent")
        topic_choice = c2.selectbox("Topic", ["All"] + list(NEWS_TOPIC_KEYWORDS.keys()), key="mn_topic")
        keyword = c3.text_input("Keyword search (e.g. a company name)", key="mn_kw")

        filtered = ne.filter_news(processed, sentiment=sentiment_choice, topic=topic_choice, keyword=keyword)
        st.caption(f"Showing {len(filtered)} of {len(processed)} headlines after filters.")

        sentiment_color = {"Positive": "green", "Negative": "red", "Neutral": "gray"}
        for item in filtered:
            color = sentiment_color.get(item["sentiment"], "gray")
            topics_str = ", ".join(item["topics"]) if item["topics"] else "—"
            with st.container(border=True):
                st.markdown(f"**[{item['title']}]({item['link']})**")
                st.caption(f":{color}[{item['sentiment']}] · Topics: {topics_str} · {item['source']}")

# ---------------------------------------------------------------------------
# Page 3: Compare
# ---------------------------------------------------------------------------
elif page == "Compare":
    st.title("Compare Companies")
    default = list(STOCK_UNIVERSE.keys())[:2]
    chosen = st.multiselect("Pick 2-4 companies to compare", options=list(STOCK_UNIVERSE.keys()),
                             default=default, max_selections=4,
                             format_func=lambda s: f"{s} — {STOCK_UNIVERSE.get(s, s)}")
    extra = st.text_input("Or add a custom symbol not in the list (optional)")
    symbols = chosen + ([extra.strip().upper()] if extra.strip() else [])

    if len(symbols) >= 2:
        overviews = {s: df_.get_company_overview(s) for s in symbols}
        fields = [
            ("Current Price (₹)", "current_price"),
            ("Market Cap", "market_cap"),
            ("P/E (TTM)", "pe_ratio_ttm"),
            ("P/B", "pb_ratio"),
            ("PEG", "peg_ratio"),
            ("ROE %", "roe_pct"),
            ("Net Margin %", "net_profit_margin_pct"),
            ("Debt/Equity", "debt_to_equity"),
            ("Current Ratio", "current_ratio"),
            ("Revenue Growth %", "revenue_growth_pct"),
            ("Earnings Growth %", "earnings_growth_pct"),
            ("Dividend Yield %", "dividend_yield_pct"),
        ]
        table = {"Metric": [f for f, _ in fields]}
        scores = {}
        for s in symbols:
            table[s] = [overviews[s].get(key) for _, key in fields]
            scores[s] = metrics.score_company(overviews[s])

        st.dataframe(pd.DataFrame(table).set_index("Metric"), use_container_width=True)

        st.markdown("#### Quality Score comparison")
        score_cols = st.columns(len(symbols))
        for col, s in zip(score_cols, symbols):
            with col:
                st.metric(s, f"{scores[s]['score']}/{scores[s]['max_score']}", f"{scores[s]['percentage']}%")
    else:
        st.info("Pick at least 2 companies to compare.")

# ---------------------------------------------------------------------------
# Page 4: Watchlist
# ---------------------------------------------------------------------------
elif page == "Watchlist":
    st.title("⭐ Watchlist")
    st.caption("Saved permanently in a local SQLite file (stocklens.db) — survives app restarts, not just this session.")

    saved_symbols = get_watchlist()
    if not saved_symbols:
        st.info("Your watchlist is empty. Add companies from the Deep-Dive page.")
    else:
        for sym in saved_symbols:
            overview = df_.get_company_overview(sym)
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
                c1.markdown(f"**{sym}** — {overview.get('name', '')}")
                c2.metric("Price", overview.get("current_price"))
                c3.metric("ROE %", overview.get("roe_pct"))
                if c4.button("Remove", key=f"rm_{sym}"):
                    remove_from_watchlist(sym)
                    st.rerun()
