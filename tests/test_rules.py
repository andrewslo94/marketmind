"""
tests/test_rules.py — MarketMind's rules and calculations (rubric item 5),
each checked against an answer worked out by hand.

    Portfolio math        value, profit/loss, % return, today's change, allocation
    Sector exposure       share of portfolio value per sector; funds kept apart
    Concentration check   the 25% sector warning on the Research page
    Research score        band tables, weighted average, missing data, outlook
    Sentiment             positive / negative / neutral labels with reasons
    Cache                 fresh copy, stale copy when a provider fails, no copy

Run:  python -m unittest tests.test_rules -v
"""
import unittest
from datetime import datetime, timedelta, timezone

from tests import AppTestCase


def holding(ticker, shares, avg_price):
    """An unsaved Holding: the dashboard math only reads these fields."""
    from app.models import Holding

    return Holding(ticker=ticker, shares=shares, avg_price=avg_price)


# ---------------------------------------------------------------------------
# Portfolio math (app/services/portfolio_calc.py)
# ---------------------------------------------------------------------------
class PortfolioMathTests(AppTestCase):
    push_app_context = True

    def test_normal_portfolio_totals(self):
        """Normal use: two U.S. stocks with known delayed prices."""
        from app.services.portfolio_calc import build_portfolio

        self.seed_quote("AAPL", price=200, previous_close=195)
        self.seed_quote("MSFT", price=500, previous_close=510)
        summary = build_portfolio([holding("AAPL", 10, 150), holding("MSFT", 6, 400)])

        # AAPL: cost 10 x 150 = 1,500   value 10 x 200 = 2,000   gain +500   today 10 x (+5)  = +50
        # MSFT: cost  6 x 400 = 2,400   value  6 x 500 = 3,000   gain +600   today  6 x (-10) = -60
        self.assertAlmostEqual(summary.total_cost, 3900)
        self.assertAlmostEqual(summary.total_value, 5000)
        self.assertAlmostEqual(summary.total_gain, 1100)
        self.assertAlmostEqual(summary.total_gain_pct, 1100 / 3900 * 100)  # 28.21%
        self.assertAlmostEqual(summary.day_change, -10)
        self.assertAlmostEqual(summary.day_pct, -10 / 5010 * 100)  # vs. yesterday's value of 5,010
        self.assertTrue(summary.complete)

        msft, aapl = summary.rows  # largest position first
        self.assertEqual((msft.ticker, aapl.ticker), ("MSFT", "AAPL"))
        self.assertAlmostEqual(aapl.gain_pct, 500 / 1500 * 100)  # 33.33%
        self.assertAlmostEqual(aapl.day_pct, 5 / 195 * 100)
        self.assertAlmostEqual(msft.allocation_pct, 60)
        self.assertAlmostEqual(aapl.allocation_pct, 40)

    def test_unpriced_and_foreign_holdings_stay_out_of_totals(self):
        """Different scenario: an unknown symbol and a stock priced in Canadian dollars."""
        from app.services.portfolio_calc import build_portfolio

        self.seed_quote("AAPL", price=200, previous_close=195)
        self.seed("quote:ZZZZQ", None)  # the provider answered "no such symbol"
        self.seed_quote("SHOP.TO", price=150, previous_close=148, currency="CAD")
        summary = build_portfolio([holding("AAPL", 10, 150), holding("ZZZZQ", 5, 10),
                                   holding("SHOP.TO", 2, 100)])

        # Only AAPL can be added up in U.S. dollars.
        self.assertAlmostEqual(summary.total_value, 2000)
        self.assertAlmostEqual(summary.total_cost, 1500)
        self.assertEqual(summary.unpriced, ["ZZZZQ"])
        self.assertEqual(summary.non_usd, ["SHOP.TO"])
        self.assertFalse(summary.complete)
        last = summary.rows[-1]
        self.assertEqual((last.ticker, last.note), ("ZZZZQ", "Data unavailable"))

    def test_provider_down_and_nothing_saved(self):
        """Problem case: no internet and no saved prices -> 'Data unavailable', no crash."""
        from app.services.portfolio_calc import build_portfolio

        summary = build_portfolio([holding("AAPL", 10, 150)])
        self.assertEqual(summary.unpriced, ["AAPL"])
        self.assertEqual(summary.total_value, 0)
        self.assertEqual(summary.rows[0].note, "Data unavailable")


# ---------------------------------------------------------------------------
# Sector exposure and the concentration check
# ---------------------------------------------------------------------------
class SectorExposureTests(AppTestCase):
    push_app_context = True

    def test_sector_shares_and_funds(self):
        from app.services.portfolio_calc import build_portfolio, sector_exposure

        self.seed_quote("AAPL", price=200, previous_close=200, sector="Technology")
        self.seed_quote("XOM", price=100, previous_close=100, sector="Energy")
        self.seed_quote("SPY", price=500, previous_close=500, sector=None, quote_type="ETF")
        summary = build_portfolio([holding("AAPL", 10, 150), holding("XOM", 10, 90),
                                   holding("SPY", 2, 400)])
        exposure = sector_exposure(summary)

        # Values: AAPL 2,000 + XOM 1,000 + SPY 1,000 = 4,000
        self.assertEqual(list(exposure["sectors"]), ["Technology", "Energy"])  # largest first
        self.assertAlmostEqual(exposure["sectors"]["Technology"]["pct"], 50)
        self.assertAlmostEqual(exposure["sectors"]["Energy"]["pct"], 25)
        fund = exposure["unclassified"][0]
        self.assertEqual(fund["ticker"], "SPY")
        self.assertIn("fund", fund["reason"])
        self.assertAlmostEqual(fund["pct"], 25)  # 50 + 25 + 25 = 100%


class ConcentrationCheckTests(unittest.TestCase):
    """The warning shown beside a research idea (threshold: 25% of portfolio value)."""

    @staticmethod
    def exposure(tech_pct):
        return {"has_holdings": True, "unclassified": [],
                "sectors": {"Technology": {"pct": tech_pct, "value": 0, "tickers": ["AAPL"]}}}

    def test_threshold_edges(self):
        from app.routes.research import concentration_check

        self.assertEqual(concentration_check("Technology", self.exposure(25.0))["level"], "heavy")
        self.assertEqual(concentration_check("Technology", self.exposure(24.9))["level"], "some")
        self.assertEqual(concentration_check("Healthcare", self.exposure(60.0))["level"], "none")

    def test_no_holdings(self):
        from app.routes.research import concentration_check

        empty = {"has_holdings": False, "sectors": {}, "unclassified": []}
        self.assertEqual(concentration_check("Technology", empty)["level"], "empty")


# ---------------------------------------------------------------------------
# Research Confidence Score (app/services/scoring.py)
# ---------------------------------------------------------------------------
class ScoreRuleTests(unittest.TestCase):

    def test_band_edges(self):
        from app.services.scoring import band_points

        # Debt to equity: lower is better. <= 0.5 earns 100 ... above 3.0 earns 0.
        self.assertEqual(band_points("debt_to_equity", 0.50)[0], 100)
        self.assertEqual(band_points("debt_to_equity", 0.51)[0], 75)
        self.assertEqual(band_points("debt_to_equity", 3.00)[0], 25)
        self.assertEqual(band_points("debt_to_equity", 3.01)[0], 0)
        # Net margin: higher is better. >= 20% earns 100; a loss earns 0.
        self.assertEqual(band_points("net_margin", 0.20)[0], 100)
        self.assertEqual(band_points("net_margin", 0.00)[0], 25)
        self.assertEqual(band_points("net_margin", -0.01)[0], 0)

    @staticmethod
    def categories(health, industry, news, valuation, performance):
        from app.services.scoring import WEIGHTS, Category

        scores = dict(health=health, industry=industry, news=news,
                      valuation=valuation, performance=performance)
        return [Category(key, key, WEIGHTS[key], score=scores[key]) for key in WEIGHTS]

    def test_weighted_average(self):
        from app.services.scoring import overall_score

        # (25x80 + 20x50 + 20x60 + 20x40 + 15x80) / 100 = 6,200 / 100 = 62
        self.assertEqual(overall_score(self.categories(80, 50, 60, 40, 80)), (62, "Neutral"))

    def test_missing_category_is_left_out_not_zero(self):
        from app.services.scoring import overall_score

        # No news: (25x90 + 20x50 + 20x40 + 15x80) / (100 - 20) = 5,250 / 80 = 65.6 -> 66.
        # Counting the missing news as 0 would give 52.5 instead.
        self.assertEqual(overall_score(self.categories(90, 50, None, 40, 80)), (66, "Positive"))

    def test_too_few_categories_gives_no_score(self):
        from app.services.scoring import overall_score

        self.assertEqual(overall_score(self.categories(90, None, None, None, 80)), (None, None))

    def test_outlook_cutoffs(self):
        from app.services.scoring import overall_score

        for score, outlook in [(65, "Positive"), (64, "Neutral"), (45, "Neutral"), (44, "Negative")]:
            with self.subTest(score=score):
                cats = self.categories(score, score, score, score, score)
                self.assertEqual(overall_score(cats), (score, outlook))


# ---------------------------------------------------------------------------
# Sentiment labels (app/services/sentiment.py)
# ---------------------------------------------------------------------------
class SentimentTests(unittest.TestCase):

    def check(self, text, label, term=None):
        from app.services.sentiment import analyze

        result = analyze(text)
        self.assertEqual(result["label"], label, f"{text!r} scored {result['score']}")
        if term:  # the reason shown on the page must name the word that decided it
            self.assertIn(term, [m["term"] for m in result["matched"]])

    def test_positive(self):
        self.check("Apple beats earnings estimates and raises guidance", "positive", "raises guidance")

    def test_negative(self):
        self.check("Company cuts dividend after quarterly losses", "negative", "cuts dividend")

    def test_finance_words_plain_vader_misses(self):
        # Plain VADER scored this +0.08 (neutral); "tumble" and "misses" are finance terms we added.
        self.check("Shares tumble after the company misses revenue expectations", "negative", "tumble")

    def test_neutral(self):
        self.check("Apple to report quarterly results on Thursday", "neutral")


# ---------------------------------------------------------------------------
# Cache rules (app/services/cache.py): how the app copes with a failing provider
# ---------------------------------------------------------------------------
class CacheTests(AppTestCase):
    push_app_context = True

    @staticmethod
    def failing_provider():
        raise ConnectionError("provider unreachable")

    def test_fresh_copy_is_used_without_calling_the_provider(self):
        from app.services import cache

        cache.put("demo:key", {"price": 1})
        result = cache.get_or_fetch("demo:key", ttl_seconds=60, fetch=self.failing_provider)
        self.assertEqual(result.value, {"price": 1})
        self.assertTrue(result.from_cache)
        self.assertFalse(result.stale)

    def test_old_copy_is_served_when_the_provider_fails(self):
        from app.services import cache

        two_hours_ago = datetime.now(timezone.utc) - timedelta(hours=2)
        cache._write_db("demo:key", {"price": 1}, two_hours_ago)
        result = cache.get_or_fetch("demo:key", ttl_seconds=60, fetch=self.failing_provider)
        self.assertEqual(result.value, {"price": 1})
        self.assertTrue(result.stale)  # the page then says when the data is from
        self.assertIn("provider unreachable", result.error)

    def test_no_copy_and_provider_fails_raises(self):
        from app.services import cache

        with self.assertRaises(ConnectionError):
            cache.get_or_fetch("demo:missing", ttl_seconds=60, fetch=self.failing_provider)


if __name__ == "__main__":
    unittest.main()
