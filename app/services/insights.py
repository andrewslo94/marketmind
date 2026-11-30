"""
app/services/insights.py — Section E, Insights: built-in questions answered
from the user's real data. (MarketMind's answer to "ask a chatbot": every
sentence comes from a template filled with calculated numbers, so nothing
can be made up, and every answer lists its sources and data times.)

    why_today(summary)         "Why is my portfolio up or down today?"
    biggest_risks(summary)     "What are the biggest risks and concentrations in my portfolio?"
    rate_exposure(summary)     "Which of my holdings are most exposed to interest-rate changes?"
    compare(a, b)              "How do two companies compare?"

Each returns an Answer. `summary` is portfolio_calc.build_portfolio(holdings),
built once per page so prices are fetched (from the cache) only once.
"""
import math
import statistics
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from app.services import research_data as rd
from app.services import topic_map as tm
from app.services.fred_service import get_indicator
from app.services.market_data import get_history, get_market_quote, get_quote
from app.services.market_overview import instrument_row
from app.services.news_service import get_company_news
from app.services.portfolio_calc import sector_exposure
from app.services.scoring import load_snapshot, price_stats
from app.services.sentiment import analyze_article

# Rule-based flags (the same 25% sector level as the Research page's concentration check)
SECTOR_HEAVY = 25.0  # % of portfolio value in one sector
POSITION_LARGE = 20.0  # % of portfolio value in one holding
VOLATILITY_HIGH = 0.40  # annualized
DRAWDOWN_DEEP = -0.30  # worst drop from a 1-year high
MIN_OVERLAP_DAYS = 120  # trading days needed to measure a past relationship with yields
WEAK_CORRELATION = 0.2  # below this the past relationship is called weak ...
STRONG_CORRELATION = 0.5  # ... and at or above this, strong (moderate in between)


@dataclass
class Answer:
    key: str
    question: str
    headline: Optional[str] = None  # the one-paragraph answer, from a template
    available: bool = True
    reason: Optional[str] = None  # why there's no answer
    data: dict = field(default_factory=dict)  # details for the page
    sources: list = field(default_factory=list)  # [{"name", "detail", "as_of"}]
    notes: list = field(default_factory=list)


def _money(v: float) -> str:
    return f"{'-' if v < 0 else '+'}${abs(v):,.2f}"


def _none_answer(key, question, reason) -> Answer:
    return Answer(key, question, available=False, reason=reason)


# ---------------------------------------------------------------------------
# 1. Why is my portfolio up or down today?
# ---------------------------------------------------------------------------
def why_today(summary) -> Answer:
    q = "Why is my portfolio up or down today?"
    if not summary.holding_count:
        return _none_answer("today", q, "Add holdings to your portfolio to answer this question.")
    rows = [r for r in summary.rows if r.in_totals and r.day_change is not None]
    if not rows:
        return _none_answer("today", q, "Data unavailable: no current prices for your holdings.")

    total, prev_value = summary.day_change, summary.total_value - summary.day_change
    for r in rows:  # contribution to the portfolio's % move, in percentage points (they add up to it)
        r.contribution = r.day_change / prev_value * 100 if prev_value else None
    direction = "up" if total > 0.005 else "down" if total < -0.005 else "flat"
    drivers = sorted(rows, key=lambda r: r.day_change, reverse=(direction != "down"))
    lead = drivers[0]
    offsets = [r for r in rows if (r.day_change < 0 if direction == "up" else r.day_change > 0)]
    offset = max(offsets, key=lambda r: abs(r.day_change)) if offsets else None

    if direction == "flat":
        headline = "Your portfolio is roughly unchanged versus the previous close."
    else:
        headline = (f"Your portfolio is {direction} ${abs(total):,.2f} ({summary.day_pct:+.2f}%) versus the previous close. "
                    f"The biggest contributor was {lead.ticker} ({_money(lead.day_change)}, {lead.day_pct:+.2f}% on the day)")
        headline += (f"; {offset.ticker} moved the other way ({_money(offset.day_change)})." if offset else ".")

    market = None
    try:
        sp = get_market_quote("^GSPC").value
        if sp and sp.get("change_pct") is not None:
            market = {"change_pct": sp["change_pct"], "time": sp.get("market_time")}
            headline += f" For comparison, the S&P 500 is {sp['change_pct']:+.2f}% over the same session."
    except Exception:  # noqa: BLE001 — the comparison is optional
        pass

    # Recent headlines for the two biggest movers (facts; not proven to be the cause)
    news, news_time = [], None
    for r in sorted(rows, key=lambda r: abs(r.day_change), reverse=True)[:2]:
        try:
            result = get_company_news(r.ticker, 7)
        except Exception:  # noqa: BLE001
            continue
        news_time = result.fetched_at if news_time is None else min(news_time, result.fetched_at)
        for a in (result.value or [])[:3]:
            news.append({"ticker": r.ticker, "headline": a["headline"], "url": a["url"], "publisher": a["publisher"],
                         "published_at": a["published_at"], "sentiment": analyze_article(a)["label"]})

    ans = Answer("today", q, headline, data={
        "rows": sorted(rows, key=lambda r: r.day_change, reverse=True), "total": total, "pct": summary.day_pct,
        "market": market, "news": news, "market_state": summary.market_state,
    })
    ans.sources = [
        {"name": "Yahoo Finance quotes", "detail": "delayed; change vs previous close", "as_of": summary.latest_market_time},
    ]
    if market:
        ans.sources.append({"name": "S&P 500 (Yahoo Finance)", "detail": "delayed", "as_of": _iso(market["time"])})
    if news:
        ans.sources.append({"name": "Finnhub company news", "detail": "last 7 days", "as_of": news_time})
    if summary.unpriced or summary.non_usd:
        ans.notes.append("Not included: " + ", ".join(summary.unpriced + summary.non_usd)
                         + " (no price, or priced in another currency).")
    if summary.market_state and summary.market_state != "REGULAR":
        ans.notes.append("The U.S. market isn't in its regular session, so these are the latest session's moves.")
    return ans


def _iso(text) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(text) if text else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# 2. What are the biggest risks and concentrations in my portfolio?
# ---------------------------------------------------------------------------
def biggest_risks(summary) -> Answer:
    q = "What are the biggest risks and concentrations in my portfolio?"
    rows = sorted([r for r in summary.rows if r.in_totals], key=lambda r: r.allocation_pct or 0, reverse=True)
    if not rows:
        return _none_answer("risks", q, "Add holdings with current prices to answer this question.")
    ex = sector_exposure(summary)
    sectors = [{"sector": s, "pct": i["pct"], "tickers": i["tickers"]} for s, i in ex["sectors"].items()]
    funds = [u for u in ex["unclassified"] if u.get("pct")]

    flags = []
    for s in sectors:
        if s["pct"] >= SECTOR_HEAVY:
            flags.append(f"{s['sector']} is {s['pct']:.0f}% of your portfolio value ({', '.join(s['tickers'])}), "
                         f"at or above the {SECTOR_HEAVY:.0f}% level MarketMind flags as a heavy sector concentration.")
    for r in rows:
        if (r.allocation_pct or 0) >= POSITION_LARGE:
            flags.append(f"{r.ticker} alone is {r.allocation_pct:.0f}% of your portfolio value "
                         f"(at or above the {POSITION_LARGE:.0f}% level flagged as a large single position).")
    if not funds and len(sectors) < 3:
        flags.append(f"Your stocks span {len(sectors)} sector{'s' if len(sectors) != 1 else ''}, so news affecting "
                     f"{'that sector' if len(sectors) == 1 else 'those sectors'} moves most of your portfolio.")

    risk_rows, history_window = [], None
    for r in rows:
        st = price_stats(r.ticker)
        if st:
            history_window = (st["start"], st["end"])
            if st["volatility"] > VOLATILITY_HIGH:
                flags.append(f"{r.ticker} has been volatile: annualized volatility of {st['volatility'] * 100:.0f}% over the past year.")
            if st["max_drawdown"] < DRAWDOWN_DEEP:
                flags.append(f"{r.ticker} fell as much as {abs(st['max_drawdown']) * 100:.0f}% from a 1-year high.")
        risk_rows.append({"row": r, "stats": st})

    snap = load_snapshot()
    research = []
    if snap:
        cards = {c["ticker"]: c for c in snap["cards"]}
        for r in rows:
            card = cards.get(r.ticker)
            if card:
                research.append({"ticker": r.ticker, "overall": card["overall"], "outlook": card["outlook"],
                                 "risks": card["risks"][:2]})

    top_sector = sectors[0] if sectors else None
    largest = rows[0]
    headline = ""
    if top_sector:
        headline = (f"Your biggest concentration is {top_sector['sector']} at {top_sector['pct']:.0f}% of your portfolio value "
                    f"({', '.join(top_sector['tickers'])}). ")
    headline += f"Your largest single holding is {largest.ticker} at {largest.allocation_pct:.0f}%. "
    headline += (f"MarketMind's rules flag {len(flags)} item{'s' if len(flags) != 1 else ''} below."
                 if flags else "None of MarketMind's concentration or volatility rules are triggered.")

    ans = Answer("risks", q, headline, data={"sectors": sectors, "funds": funds, "flags": flags,
                                             "risk_rows": risk_rows, "research": research, "snap": snap})
    ans.sources = [{"name": "Yahoo Finance quotes and sectors", "detail": "delayed values", "as_of": summary.latest_market_time}]
    if history_window:
        ans.sources.append({"name": "Yahoo Finance 1-year daily closes", "detail": f"{history_window[0]} to {history_window[1]}", "as_of": None})
    if research:
        ans.sources.append({"name": "Research Confidence Score batch", "detail": "risk sentences", "as_of": snap["calculated_at"]})
    ans.notes.append(f"Rule-based flags: a sector at {SECTOR_HEAVY:.0f}% or more, a single holding at {POSITION_LARGE:.0f}% or more, "
                     f"volatility above {VOLATILITY_HIGH * 100:.0f}%, a drop deeper than {abs(DRAWDOWN_DEEP) * 100:.0f}%. "
                     "These are common rules of thumb, not personal advice.")
    if funds:
        ans.notes.append("Funds (" + ", ".join(u["ticker"] for u in funds) + ") hold many sectors and aren't split up, "
                         "so your real sector exposure can differ from the shares shown.")
    return ans


# ---------------------------------------------------------------------------
# 3. Which holdings are most exposed to interest-rate changes?
# ---------------------------------------------------------------------------
def _rate_rules() -> dict:
    """sector -> (effect of RISING rates, reason), from the topic map's 'rates' topic."""
    topic = next(t for t in tm.TOPICS if t["key"] == "rates")
    rising = next(s for s in topic["scenarios"] if s["key"] == "tightening")
    rules = {}
    for sector, detail, _ex in rising["negative"]:
        rules[sector] = ("Hurt by rising rates", detail)
    for sector, detail, _ex in rising["positive"]:
        rules[sector] = ("Helped by rising rates", detail)
    return rules


def _closes_by_date(ticker: str) -> dict:
    """Past year's closing prices by date; empty when history is unavailable
    (provider down and nothing cached), so the answer says "Data unavailable"."""
    try:
        rows = get_history(ticker, "1Y").value or []
    except Exception:  # noqa: BLE001
        return {}
    return {r["t"][:10]: r["c"] for r in rows if r.get("c")}


def rate_sensitivity(ticker: str, yields: dict) -> Optional[dict]:
    """
    How the stock moved with the 10-year Treasury yield over the past year:
    slope of daily stock return against the daily change in the yield, shown
    as % per +0.10 point (10 basis points), and the correlation (how
    consistent that was). A description of the past, not a forecast.
    """
    prices = _closes_by_date(ticker)
    days = sorted(d for d in prices if d in yields)
    pairs = []
    for prev, day in zip(days, days[1:]):
        dy = (yields[day] - yields[prev]) * 100  # basis points
        r = prices[day] / prices[prev] - 1
        pairs.append((dy, r))
    if len(pairs) < MIN_OVERLAP_DAYS:
        return None
    xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
    vx = statistics.pvariance(xs)
    if vx == 0:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    cov = sum((x - mx) * (y - my) for x, y in pairs) / len(pairs)
    corr = cov / math.sqrt(vx * statistics.pvariance(ys)) if statistics.pvariance(ys) else 0.0
    return {"per_10bp": cov / vx * 10 * 100, "correlation": corr, "days": len(pairs), "start": days[0], "end": days[-1]}


def rate_exposure(summary) -> Answer:
    q = "Which of my holdings are most exposed to interest-rate changes?"
    rows = [r for r in summary.rows if r.in_totals]
    if not rows:
        return _none_answer("rates", q, "Add holdings with current prices to answer this question.")
    rules = _rate_rules()
    yields = _closes_by_date("^TNX")

    items = []
    for r in rows:
        sector = tm.YAHOO_TO_SECTOR.get(r.sector or "")
        if sector is None:
            rule, why = "Fund: holds many sectors", "Rules apply to single-sector companies."
        else:
            rule, why = rules.get(sector, ("No direct rule", "MarketMind's rate rules don't name this sector."))
        items.append({"row": r, "sector": sector or "Fund", "rule": rule, "why": why,
                      "sens": rate_sensitivity(r.ticker, yields) if yields else None})
    order = {"Hurt by rising rates": 0, "Helped by rising rates": 1}
    items.sort(key=lambda i: (order.get(i["rule"], 2), -abs(i["sens"]["per_10bp"]) if i["sens"] else 0))

    hurt = [i for i in items if i["rule"] == "Hurt by rising rates"]
    helped = [i for i in items if i["rule"] == "Helped by rising rates"]
    hurt_pct = sum(i["row"].allocation_pct or 0 for i in hurt)
    headline = (f"{hurt_pct:.0f}% of your portfolio value is in sectors MarketMind's rules treat as hurt by rising rates"
                + (f" ({', '.join(i['row'].ticker for i in hurt)})" if hurt else "") + ".")
    if helped:
        names = ", ".join(i["row"].ticker for i in helped)
        headline += (f" {names} is in a sector the rules treat as helped by rising rates." if len(helped) == 1
                     else f" {names} are in sectors the rules treat as helped by rising rates.")
    measured = [i for i in items if i["sens"]]
    if measured:
        top = max(measured, key=lambda i: abs(i["sens"]["per_10bp"]))
        s = top["sens"]
        r_abs = abs(s["correlation"])
        strength = "a weak" if r_abs < WEAK_CORRELATION else "a moderate" if r_abs < STRONG_CORRELATION else "a strong"
        headline += (f" Over the past year, {top['row'].ticker} moved most with the 10-year Treasury yield: about "
                     f"{s['per_10bp']:+.2f}% for each +0.10-point rise, {strength} relationship (correlation {s['correlation']:+.2f}).")

    context = {}
    try:
        tnx = instrument_row("^TNX")
        if tnx and tnx.available:
            context["ten_year"] = {"value": tnx.value_text, "time": tnx.market_time}
    except Exception:  # noqa: BLE001
        pass
    try:
        ff = get_indicator("fed_funds")
        if ff and ff.available:
            context["fed_funds"] = {"value": ff.value_text, "period": ff.period, "detail": ff.comparison, "fetched": ff.fetched_at}
    except Exception:  # noqa: BLE001
        pass

    # Key is "holdings", not "items": in a template, data.items would find the dict's .items() method.
    ans = Answer("rates", q, headline, data={"holdings": items, "hurt_pct": hurt_pct, "context": context})
    ans.sources = [{"name": "MarketMind topic map, 'Interest rates & central banks' rules", "detail": "interpretation", "as_of": None},
                   {"name": "Yahoo Finance 1-year daily closes, incl. the 10-year Treasury yield (^TNX)",
                    "detail": f"{measured[0]['sens']['start']} to {measured[0]['sens']['end']}" if measured else "unavailable", "as_of": None}]
    if "ten_year" in context:
        ans.sources.append({"name": "10-year Treasury yield (Yahoo Finance)", "detail": "delayed", "as_of": context["ten_year"]["time"]})
    if "fed_funds" in context:
        ans.sources.append({"name": "Fed funds target range (FRED)", "detail": context["fed_funds"]["period"], "as_of": context["fed_funds"]["fetched"]})
    # Say so when the past year's data runs against the rule (and how strong that data was)
    against = [i for i in measured if (i["rule"] == "Hurt by rising rates" and i["sens"]["per_10bp"] > 0)
               or (i["rule"] == "Helped by rising rates" and i["sens"]["per_10bp"] < 0)]
    if against:
        weak = all(abs(i["sens"]["correlation"]) < WEAK_CORRELATION for i in against)
        ans.notes.append("For " + ", ".join(i["row"].ticker for i in against) + ", the past year's moves ran opposite to the "
                         "sector rule" + (", but the relationship was weak (correlation near 0), so the data neither confirms nor "
                                          "contradicts the rule." if weak else "; the rule describes the sector in general, "
                                          "and individual companies can differ."))
    ans.notes.append("Sensitivity = the slope of each day's stock return against that day's change in the 10-year yield over the past "
                     "year, shown per +0.10 point. It describes the past, can change, and is not a forecast; a correlation near 0 "
                     "means the relationship was weak.")
    return ans


# ---------------------------------------------------------------------------
# 4. Compare two companies
# ---------------------------------------------------------------------------
def _fmt_metric(m) -> str:
    if m.value is None:
        return "—"
    if m.key in {"revenue_growth", "revenue_cagr_3y", "net_income_growth", "net_margin", "roe", "fcf_margin", "fcf_yield"}:
        return f"{m.value * 100:.1f}%"
    if m.key == "free_cash_flow":
        return f"{'-' if m.value < 0 else ''}${abs(m.value) / 1e9:,.2f}B"
    if m.key == "profitable_years":
        return f"{int(m.value)} {m.note}"
    return f"{m.value:.2f}"


def compare(a: str, b: str) -> Answer:
    q = "How do two companies compare?"
    ca, cb = rd.get_company(a or ""), rd.get_company(b or "")
    if not ca or not cb:
        return _none_answer("compare", q, "Choose two companies from the research list.")
    if ca.ticker == cb.ticker:
        return _none_answer("compare", q, "Choose two different companies.")

    snap = load_snapshot()
    cards = {c["ticker"]: c for c in snap["cards"]} if snap else {}
    sides = []
    for c in (ca, cb):
        try:
            quote = get_quote(c.ticker).value or {}
        except Exception:  # noqa: BLE001
            quote = {}
        try:
            record = rd.get_fundamentals(c.ticker).value
        except Exception:  # noqa: BLE001
            record = {"years": [], "source": "unavailable", "currency": c.financial_currency}
        metrics = rd.compute_metrics(record, quote.get("market_cap"), c.industry)
        sides.append({"company": c, "quote": quote, "record": record, "metrics": metrics,
                      "stats": price_stats(c.ticker), "card": cards.get(c.ticker)})

    keys = list(rd.FORMULAS)
    table = [{"label": rd.LABELS[k], "formula": rd.FORMULAS[k],
              "cells": [_fmt_metric(s["metrics"][k]) for s in sides],  # not "values": that's a dict method in Jinja
              "notes": [s["metrics"][k].note if s["metrics"][k].value is None else None for s in sides]} for k in keys]

    def ann(s):
        card, st = s["card"], s["stats"]
        bits = [f"{s['company'].ticker}"]
        if card and card["overall"] is not None:
            bits.append(f"a Research Confidence Score of {card['overall']}/100 ({card['outlook'].lower()} outlook)")
        m = s["metrics"]
        if m["net_margin"].value is not None:
            bits.append(f"a {m['net_margin'].value * 100:.1f}% net margin")
        if m["pe"].value is not None:
            bits.append(f"a P/E of {m['pe'].value:.1f}")
        if st:
            bits.append(f"a {st['return_1y'] * 100:+.1f}% 1-year return")
        return bits[0] + (" has " + ", ".join(bits[1:]) if len(bits) > 1 else "")

    headline = f"{ann(sides[0])}; {ann(sides[1])}."
    if ca.sector == cb.sector:
        headline += f" Both are {ca.sector} companies, so their measures compare directly."
    else:
        headline += f" They're in different sectors ({ca.sector}, {cb.sector}), where typical margins and valuations differ."

    ans = Answer("compare", q, headline, data={"sides": sides, "table": table})
    for s in sides:
        ans.sources.append({"name": f"{s['company'].ticker} statements: {s['record'].get('source', 'unavailable')}",
                            "detail": f"fiscal year ending {(s['record'].get('years') or [{}])[0].get('period_end', '—')}", "as_of": None})
        ans.sources.append({"name": f"{s['company'].ticker} price (Yahoo Finance)", "detail": "delayed",
                            "as_of": _iso(s["quote"].get("market_time"))})
    if snap:
        ans.sources.append({"name": "Research Confidence Score batch", "detail": "scores and outlooks", "as_of": snap["calculated_at"]})
    ans.notes.append("Side by side, not ranked: a higher or lower number isn't automatically better (for example, a lower P/E can "
                     "reflect lower expected growth).")
    return ans
