"""
tests/test_sample_data.py — the bundled sample data (data/sample/), which lets
MarketMind run with no API keys and no internet connection.

    Fallback rules     when the sample data is used, and when it isn't
    Sample portfolio   data/sample/portfolio.csv follows the holding rules
    Snapshot file      readable, labeled "NOT live", every entry dated, no secrets
    Coverage           with the internet blocked, every page the sample investor
                       can open finds all its data in the sample data

Run:  python -m unittest tests.test_sample_data -v
"""
import json
import os
import unittest
from datetime import date, datetime, timezone
from unittest import mock

from tests import AppTestCase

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


if __name__ == "__main__":
    unittest.main()
