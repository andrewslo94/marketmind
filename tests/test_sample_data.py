"""
tests/test_sample_data.py — the bundled sample data (data/sample/), which lets
MarketMind run with no API keys and no internet connection.

    Fallback rules     when the sample data is used, and when it isn't
    Sample portfolio   data/sample/portfolio.csv follows the holding rules
    Snapshot file      readable, labeled "NOT live", every entry dated, no secrets
    Coverage           with the internet blocked, every page the sample investor
                       can open finds all its data in the sample data
    Labels             every page showing sample data says so, with its date;
                       pages without any don't
    Load button        "Load sample portfolio" adds the holdings, never
                       overwrites the user's own, and needs login + POST + CSRF
    Without yfinance   the app starts and every page works if yfinance isn't
                       installed (yfinance is optional; see MODULES.md)

Run:  python -m unittest tests.test_sample_data -v
"""
import json
import os
import subprocess
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

from tests import AppTestCase

PROJECT = Path(__file__).resolve().parent.parent

FAKE_SNAPSHOT = {
    "meta": {"created_at": "2026-11-27T22:00:00+00:00"},
    "entries": {"demo:key": {"fetched_at": "2026-11-27T21:00:00+00:00", "value": {"price": 7}}},
}
FAKE_FETCHED_AT = datetime(2026, 11, 27, 21, 0, tzinfo=timezone.utc)


def working_provider():
    return {"price": 99}


def failing_provider():
    raise ConnectionError("provider unreachable")


# ---------------------------------------------------------------------------
# The rules: live data, this computer's saved copy, or the sample data?
# ---------------------------------------------------------------------------
class FallbackRuleTests(AppTestCase):
    push_app_context = True

    def setUp(self):
        super().setUp()
        from app.services import sample_data

        patcher = mock.patch.object(sample_data, "_snapshot", FAKE_SNAPSHOT)
        patcher.start()
        self.addCleanup(patcher.stop)

    def get(self, provider, key="demo:key"):
        from app.services import cache

        return cache.get_or_fetch(key, ttl_seconds=60, fetch=provider)

    def test_live_data_when_the_provider_works(self):
        result = self.get(working_provider)
        self.assertEqual(result.value, {"price": 99})
        self.assertFalse(result.sample)

    def test_sample_data_when_the_provider_fails_and_nothing_is_saved(self):
        """A fresh download with no keys or no internet (the grader's situation)."""
        result = self.get(failing_provider)
        self.assertEqual(result.value, {"price": 7})
        self.assertTrue(result.sample)
        self.assertTrue(result.stale)
        self.assertEqual(result.fetched_at, FAKE_FETCHED_AT)  # its real date, never "now"
        self.assertIn("provider unreachable", result.error)

    def test_this_computers_saved_copy_comes_before_the_sample_data(self):
        from app.services import cache

        cache._write_db("demo:key", {"price": 5}, datetime(2026, 11, 29, tzinfo=timezone.utc))
        cache.clear_memory()
        result = self.get(failing_provider)
        self.assertEqual(result.value, {"price": 5})
        self.assertFalse(result.sample)

    def test_nothing_anywhere_raises_the_providers_error(self):
        with self.assertRaises(ConnectionError):
            self.get(failing_provider, key="demo:not-in-sample")

    def test_sample_mode_uses_the_sample_data_first(self):
        self.app.config["DATA_MODE"] = "sample"
        result = self.get(working_provider)  # the provider would work, but isn't asked
        self.assertEqual(result.value, {"price": 7})
        self.assertTrue(result.sample)
        self.assertFalse(result.stale)  # nothing failed, so no "Provider unreachable" note

    def test_sample_mode_still_fetches_what_the_sample_data_lacks(self):
        self.app.config["DATA_MODE"] = "sample"
        result = self.get(working_provider, key="demo:not-in-sample")
        self.assertEqual(result.value, {"price": 99})
        self.assertFalse(result.sample)

    def test_live_mode_never_uses_the_sample_data(self):
        self.app.config["DATA_MODE"] = "live"
        with self.assertRaises(ConnectionError):
            self.get(failing_provider)

    def test_saved_results_fall_back_to_the_sample_data(self):
        """peek() reads the saved research-score batch the same way."""
        from app.services import cache

        self.assertTrue(cache.peek("demo:key").sample)
        self.assertIsNone(cache.peek("demo:not-in-sample"))


# ---------------------------------------------------------------------------
# The files in data/sample/
# ---------------------------------------------------------------------------
class SamplePortfolioTests(unittest.TestCase):

    def test_rows_follow_the_holding_rules(self):
        from app.services.sample_data import load_portfolio

        rows = load_portfolio()
        tickers = [r["ticker"] for r in rows]
        self.assertGreaterEqual(len(rows), 5)
        self.assertEqual(len(tickers), len(set(tickers)), "a ticker appears twice")
        for r in rows:
            with self.subTest(ticker=r["ticker"]):
                self.assertRegex(r["ticker"], r"^[A-Z]{1,5}([.-][A-Z]{1,2})?$")
                self.assertGreater(r["shares"], 0)
                self.assertGreater(r["avg_price"], 0)
                self.assertLessEqual(r["purchase_date"], date.today())
                self.assertIn("Sample", r["notes"])  # labeled in the holdings table


class SnapshotFileTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from app.services.sample_data import SNAPSHOT_PATH

        if not os.path.exists(SNAPSHOT_PATH):
            raise AssertionError("data/sample/snapshot.json is missing: run `flask --app run export-sample`")
        with open(SNAPSHOT_PATH, encoding="utf-8") as f:
            cls.text = f.read()
        cls.snapshot = json.loads(cls.text)

    def test_labeled_and_every_entry_dated(self):
        meta = self.snapshot["meta"]
        self.assertIn("NOT live", meta["about"])
        created = datetime.fromisoformat(meta["created_at"])
        for key, entry in self.snapshot["entries"].items():
            with self.subTest(key=key):
                self.assertLessEqual(datetime.fromisoformat(entry["fetched_at"]), created)

    def test_matches_the_sample_portfolio(self):
        from app.services.sample_data import load_portfolio

        self.assertEqual(self.snapshot["meta"]["portfolio"], [r["ticker"] for r in load_portfolio()])

    def test_contains_no_secrets(self):
        """The file goes to a public repository: no key from .env may be in it."""
        for name in ("SECRET_KEY", "FINNHUB_API_KEY", "FRED_API_KEY", "FMP_API_KEY"):
            value = os.environ.get(name)  # set from .env on the developer's computer
            if value and len(value) >= 8:
                self.assertNotIn(value, self.text, f"{name} appears in the sample data")
        self.assertNotRegex(self.text, r"(?i)\b(apikey|api_key|token)=")


# ---------------------------------------------------------------------------
# Coverage: every page works from the sample data alone
# ---------------------------------------------------------------------------
class SampleCoverageTests(AppTestCase):
    use_sample_data = True

    def load_sample_portfolio(self):
        """Log in and add data/sample/portfolio.csv through the normal form (so its rules apply)."""
        from app.services.sample_data import load_portfolio

        self.register_and_login("sample_investor")
        rows = load_portfolio()
        for h in rows:
            self.client.post("/portfolio/add", data={
                "ticker": h["ticker"], "shares": h["shares"], "avg_price": h["avg_price"],
                "purchase_date": h["purchase_date"].isoformat(), "notes": h["notes"]})
        return [h["ticker"] for h in rows]

    def check_every_page(self):
        from app.services import research_data as rd
        from app.services import sample_data

        tickers = self.load_sample_portfolio()
        universe = [c.ticker for c in rd.load_universe()]
        problems = []
        for url in sample_data.page_urls(tickers, universe):
            response = self.client.get(url)
            if response.status_code != 200:
                problems.append(f"{url} returned {response.status_code}")
            elif "history.json" in url and not response.get_json()["points"]:
                problems.append(f"{url} has no chart points")
        self.assertEqual(problems, [])
        self.assertEqual(sorted(sample_data.misses), [], "data the pages asked for that the sample data lacks")

    def test_every_page_in_sample_mode(self):
        """DATA_MODE=sample, as for a demo without Wi-Fi."""
        self.app.config["DATA_MODE"] = "sample"
        self.check_every_page()

    def test_every_page_with_default_settings_offline(self):
        """A grader's computer: default settings, no API keys, no internet."""
        self.check_every_page()

    def test_dashboard_prices_every_sample_holding(self):
        from app.models import Holding
        from app.services.portfolio_calc import build_portfolio

        tickers = self.load_sample_portfolio()
        with self.app.app_context():
            holdings = Holding.query.all()
            summary = build_portfolio(holdings)
        self.assertEqual(sorted(h.ticker for h in holdings), sorted(tickers))  # all saved by the form
        self.assertEqual(summary.unpriced, [])
        self.assertTrue(summary.complete)
        self.assertGreater(summary.total_value, 0)
        self.assertTrue(all(r.stale for r in summary.rows))  # shown as saved data, not live


# ---------------------------------------------------------------------------
# Labels: sample data is never presented as live
# ---------------------------------------------------------------------------
class SampleLabelTests(AppTestCase):
    use_sample_data = True

    def setUp(self):
        super().setUp()
        from app.routes.main import ET
        from app.services import sample_data

        self.register_and_login()
        self.client.post("/portfolio/load-sample")
        self.label = f"Snapshot from {sample_data.info()['created_at'].astimezone(ET):%b %d, %Y}, not live."

    def page(self, url):
        return self.client.get(url).get_data(as_text=True)

    def test_offline_with_default_settings(self):
        page = self.page("/portfolio/")
        self.assertIn("Sample data", page)
        self.assertIn(self.label, page)
        self.assertIn("couldn't be reached", page)  # the reason
        self.assertIn("Provider unreachable", page)  # true here: Yahoo was tried and failed

    def test_sample_mode(self):
        self.app.config["DATA_MODE"] = "sample"
        for url in ["/portfolio/", "/stocks/AAPL"]:
            with self.subTest(url=url):
                page = self.page(url)
                self.assertIn(self.label, page)
                self.assertIn("DATA_MODE=sample", page)
                self.assertNotIn("Provider unreachable", page)  # no provider was asked, so that note would be false
                self.assertIn("at that time)", page)  # the market's state then, not now

    def test_every_page_showing_data_is_labeled(self):
        from app.services import research_data as rd
        from app.services import sample_data

        self.app.config["DATA_MODE"] = "sample"
        tickers = [h["ticker"] for h in sample_data.load_portfolio()]
        universe = [c.ticker for c in rd.load_universe()]
        no_data_pages = {"/", "/portfolio/add"}
        unlabeled = [url for url in sample_data.page_urls(tickers, universe)
                     if ".json" not in url and url not in no_data_pages and self.label not in self.page(url)]
        self.assertEqual(unlabeled, [])

    def test_no_label_without_sample_data(self):
        from app.services import sample_data

        self.assertNotIn("Snapshot from", self.page("/"))
        for h in sample_data.load_portfolio():  # this computer has its own fresh prices
            self.seed_quote(h["ticker"], price=100, previous_close=99)
        self.assertNotIn("Snapshot from", self.page("/portfolio/"))


# ---------------------------------------------------------------------------
# The "Load sample portfolio" button
# ---------------------------------------------------------------------------
class LoadSamplePortfolioTests(AppTestCase):
    use_sample_data = True

    def holdings(self):
        from app.models import Holding

        with self.app.app_context():
            return {h.ticker: (h.shares, h.avg_price, h.purchase_date, h.notes) for h in Holding.query}

    def load(self):
        return self.client.post("/portfolio/load-sample", follow_redirects=True).get_data(as_text=True)

    def test_button_on_an_empty_portfolio(self):
        self.register_and_login()
        page = self.client.get("/portfolio/").get_data(as_text=True)
        self.assertIn('action="/portfolio/load-sample"', page)
        self.assertIn("Load sample portfolio", page)

    def test_loads_the_sample_holdings(self):
        self.register_and_login()
        page = self.load()
        self.assertIn("Loaded the sample portfolio: 7 hypothetical holdings", page)
        held = self.holdings()
        self.assertEqual(len(held), 7)
        self.assertEqual(held["AAPL"], (25, 227.48, date(2025, 3, 10), "Sample portfolio"))
        self.assertNotIn('action="/portfolio/load-sample"', page)  # the button only shows on an empty portfolio

    def test_keeps_the_users_own_holding(self):
        self.register_and_login()
        self.seed_quote("AAPL", price=200, previous_close=195)
        self.client.post("/portfolio/add", data={"ticker": "AAPL", "shares": "3", "avg_price": "100"})
        self.assertIn("6 hypothetical holdings", self.load())
        held = self.holdings()
        self.assertEqual(len(held), 7)
        self.assertEqual(held["AAPL"][:2], (3, 100))  # untouched

    def test_second_click_adds_nothing(self):
        self.register_and_login()
        self.load()
        self.assertIn("nothing was added", self.load())
        self.assertEqual(len(self.holdings()), 7)

    def test_needs_login_post_and_csrf(self):
        response = self.client.post("/portfolio/load-sample")
        self.assertIn("/login", response.headers["Location"])  # logged out
        self.register_and_login()
        self.assertEqual(self.client.get("/portfolio/load-sample").status_code, 405)  # a link can't trigger it
        self.app.config["WTF_CSRF_ENABLED"] = True
        self.assertEqual(self.client.post("/portfolio/load-sample").status_code, 400)  # no CSRF token
        self.assertEqual(self.holdings(), {})


# ---------------------------------------------------------------------------
# Without yfinance (it's optional): the professor may not install it
# ---------------------------------------------------------------------------
# Runs in a separate Python process, where `import yfinance` really fails
# (sys.modules["yfinance"] = None makes Python treat it as not installed), so
# this proves the app can START without it, not just run with it switched off.
NO_YFINANCE_SCRIPT = r'''
import json, sys, tempfile
sys.modules["yfinance"] = None
from tests import TestConfig
from app import create_app
from app.services import market_data, research_data
app = create_app(TestConfig, instance_path=tempfile.mkdtemp())
c = app.test_client()
c.post("/register", data={"username": "prof", "email": "prof@example.com",
                          "password": "password123", "confirm_password": "password123"})
c.post("/login", data={"username": "prof", "password": "password123"})
c.post("/portfolio/load-sample")
urls = ["/portfolio/", "/stocks/AAPL", "/stocks/AAPL/history.json?range=1Y", "/news/", "/market/",
        "/market/developments", "/research/", "/research/NVDA", "/insights/"]
print(json.dumps({"yfinance_missing": market_data.yf is None and research_data.yf is None,
                  "pages": {url: c.get(url).status_code for url in urls}}))
'''


class WithoutYfinanceTests(AppTestCase):
    use_sample_data = True

    def setUp(self):
        super().setUp()
        from app.services import market_data, research_data

        for module in (market_data, research_data):  # as if it weren't installed
            patcher = mock.patch.object(module, "yf", None)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_app_starts_and_every_page_loads(self):
        result = subprocess.run([sys.executable, "-c", NO_YFINANCE_SCRIPT], cwd=PROJECT,
                                capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
        report = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertTrue(report["yfinance_missing"])
        self.assertEqual({url: s for url, s in report["pages"].items() if s != 200}, {})

    def test_the_reason_is_clear(self):
        from app.services.market_data import get_quote
        from app.services.research_data import get_fundamentals

        with self.app.app_context():
            quote = get_quote("AAPL")  # from the sample data, with the reason recorded
            statements = get_fundamentals("NEE")  # FMP has no key here, and Yahoo needs yfinance
        self.assertTrue(quote.sample)
        self.assertIn("yfinance is not installed", quote.error)
        self.assertIn("yfinance is not installed", statements.error)

    def test_adding_holdings(self):
        self.register_and_login()

        def add(ticker):
            return self.client.post("/portfolio/add", data={"ticker": ticker, "shares": "1", "avg_price": "10"},
                                    follow_redirects=True).get_data(as_text=True)

        self.assertNotIn("Could not verify", add("AAPL"))  # the sample data knows AAPL
        self.assertIn("Could not verify TSLA", add("TSLA"))  # unknown here: saved, with a warning


if __name__ == "__main__":
    unittest.main()
