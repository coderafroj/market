"""
metrics.py
----------
Turns the raw fundamentals from data_fetcher.get_company_overview() into a
transparent, explainable "Quality Score".

IMPORTANT — what this score IS and ISN'T:
- It IS a rules-based tally of well-known fundamental-quality checks
  (profitability, leverage, valuation, growth) commonly associated with
  Buffett/Graham-style value investing.
- It is NOT a prediction of future price and NOT investment advice. A high
  score means "this company currently looks financially healthy by these
  specific measures" — it says nothing about what the stock price will do.
- Every point awarded is shown with the exact reason, so you (or your UI)
  can always explain *why* a company scored the way it did instead of
  treating it as a black box.

Feel free to change the weights/thresholds in config.THRESHOLDS to match
your own research philosophy.
"""

from __future__ import annotations
from config import THRESHOLDS
from utils import fmt_money


def score_company(overview: dict) -> dict:
    """
    Takes the dict returned by data_fetcher.get_company_overview() and
    returns a dict: {"score": int, "max_score": int, "breakdown": [ {check, passed, detail}, ... ]}
    """
    breakdown = []

    def check(label, condition, detail):
        passed = bool(condition)
        breakdown.append({"check": label, "passed": passed, "detail": detail})
        return 1 if passed else 0

    score = 0
    max_score = 0

    # --- Profitability ---
    roe = overview.get("roe_pct")
    max_score += 1
    score += check(
        "Return on Equity (ROE)",
        roe is not None and roe >= THRESHOLDS["roe_good"],
        f"ROE = {roe}% (threshold: >= {THRESHOLDS['roe_good']}%)" if roe is not None else "ROE data unavailable",
    )

    npm = overview.get("net_profit_margin_pct")
    max_score += 1
    score += check(
        "Net Profit Margin",
        npm is not None and npm >= THRESHOLDS["profit_margin_good"],
        f"Net margin = {npm}% (threshold: >= {THRESHOLDS['profit_margin_good']}%)" if npm is not None else "Margin data unavailable",
    )

    # --- Leverage / safety ---
    de = overview.get("debt_to_equity")
    max_score += 1
    score += check(
        "Debt-to-Equity (low leverage)",
        de is not None and de <= THRESHOLDS["debt_to_equity_safe"],
        f"D/E = {de}x (threshold: <= {THRESHOLDS['debt_to_equity_safe']}x)" if de is not None else "D/E data unavailable",
    )

    cr = overview.get("current_ratio")
    max_score += 1
    score += check(
        "Current Ratio (liquidity)",
        cr is not None and cr >= THRESHOLDS["current_ratio_safe"],
        f"Current ratio = {cr} (threshold: >= {THRESHOLDS['current_ratio_safe']})" if cr is not None else "Current ratio unavailable",
    )

    fcf = overview.get("free_cashflow")
    max_score += 1
    score += check(
        "Positive Free Cash Flow",
        fcf is not None and fcf > 0,
        f"FCF = {fmt_money(fcf)}" if fcf is not None else "FCF data unavailable",
    )

    # --- Valuation ---
    peg = overview.get("peg_ratio")
    max_score += 1
    score += check(
        "PEG Ratio (growth-adjusted valuation)",
        peg is not None and 0 < peg <= THRESHOLDS["pe_cheap_multiple"],
        f"PEG = {peg} (threshold: <= {THRESHOLDS['pe_cheap_multiple']})" if peg is not None else "PEG data unavailable",
    )

    # --- Growth ---
    rev_growth = overview.get("revenue_growth_pct")
    max_score += 1
    score += check(
        "Revenue Growth (YoY)",
        rev_growth is not None and rev_growth >= THRESHOLDS["revenue_growth_good"],
        f"Revenue growth = {rev_growth}% (threshold: >= {THRESHOLDS['revenue_growth_good']}%)" if rev_growth is not None else "Growth data unavailable",
    )

    earn_growth = overview.get("earnings_growth_pct")
    max_score += 1
    score += check(
        "Earnings Growth (YoY)",
        earn_growth is not None and earn_growth > 0,
        f"Earnings growth = {earn_growth}%" if earn_growth is not None else "Earnings growth data unavailable",
    )

    return {
        "score": score,
        "max_score": max_score,
        "percentage": round(100 * score / max_score, 1) if max_score else 0,
        "breakdown": breakdown,
    }


def graham_intrinsic_value(eps: float | None, book_value_per_share: float | None,
                            growth_rate_pct: float | None = None) -> float | None:
    """
    Benjamin Graham's classic (revised) intrinsic value formula:
        V = EPS x (8.5 + 2g)
    where g is the expected annual growth rate (%) and 8.5 is the P/E of a
    no-growth company under Graham's original assumptions.

    This is a simple back-of-envelope estimate, not a discounted cash flow
    model — use it as one data point among several, not a final answer.
    """
    if eps is None or eps <= 0:
        return None
    g = growth_rate_pct if growth_rate_pct is not None else 5.0
    value = eps * (8.5 + 2 * g)
    return round(value, 2)
