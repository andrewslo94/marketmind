"""
tests/ — MarketMind's automated tests, written with Python's built-in
unittest module (nothing to install).

Run every test from the project folder:
    python -m unittest          # add -v to list each test by name

Every test starts from a clean slate:
  - an in-memory database, so the real instance/marketmind.db is never touched;
  - a temporary instance folder, deleted afterwards;
  - no API keys; and
  - the internet blocked: any attempt to reach Yahoo Finance or another
    provider fails, exactly as it would on a computer with no connection.
So the results are the same on any machine, online or offline. When a test
needs market data, it puts that data into the cache first (seed_quote),
which is where the app looks before it ever calls a provider.

AppTestCase below is the shared starting point. A test class that
inherits from it gets self.app (a fresh MarketMind) and self.client (a
pretend browser that sends requests to it without starting a server).
"""
import importlib.util
import logging
import tempfile
import unittest
from unittest import mock

from config import Config

# The app logs a warning each time a provider fails and a fallback is used.
# The tests cause that on purpose hundreds of times, which buried the result
# line under ~1,200 lines of warnings. Hide warnings (errors still show);
# the tests check the fallbacks themselves.
logging.disable(logging.WARNING)

NETWORK_BLOCKED = OSError("network blocked in tests")
# find_spec looks for a module without importing it: None means not installed.
HAVE_YFINANCE = importlib.util.find_spec("yfinance") is not None


class TestConfig(Config):
    """The normal settings, with everything that reaches outside replaced."""

    TESTING = True  # errors raise inside the test instead of becoming a 500 page
    SECRET_KEY = "test-only-secret"
    DATA_MODE = "auto"  # whatever .env says
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False  # the pretend browser doesn't carry CSRF tokens
    FINNHUB_API_KEY = None
    FRED_API_KEY = None
    FMP_API_KEY = None


def close_database(app):
    """Close an app's database connection when a test is done with it
    (Python warns about connections left open)."""
    from app.extensions import db

    with app.app_context():
        db.session.remove()
        db.engine.dispose()


class AppTestCase(unittest.TestCase):
    config = TestConfig
    # Service-level tests call functions directly, which need an "app
    # context" (Flask's record of which app is running). Page tests must not
    # keep one open: Flask-Login would then remember the logged-in user
    # between requests.
    push_app_context = False
    # Tests run without the bundled sample data (data/sample/), so "no data"
    # really means none. Sample-data tests set this to True.
    use_sample_data = False

    def setUp(self):
        from app import create_app
        from app.services import cache, sample_data

        if not self.use_sample_data:
            patcher = mock.patch.object(sample_data, "_snapshot", sample_data.EMPTY)
            patcher.start()
            self.addCleanup(patcher.stop)
        sample_data.misses.clear()

        # 1. Block the internet. getaddrinfo/connect cover anything that uses
        #    Python's own sockets (requests, urllib); yfinance talks to Yahoo
        #    through a C library, so its entry point is blocked directly
        #    (when it's installed: the tests also run without it).
        targets = ["socket.getaddrinfo", "socket.socket.connect"]
        if HAVE_YFINANCE:
            targets.append("yfinance.Ticker")
        for target in targets:
            patcher = mock.patch(target, side_effect=NETWORK_BLOCKED)
            patcher.start()
            self.addCleanup(patcher.stop)

        # 2. Forget anything an earlier test left in the in-memory cache.
        cache.clear_memory()
        self.addCleanup(cache.clear_memory)

        # 3. A fresh app with its own temporary instance folder.
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.instance_dir = folder.name
        self.app = create_app(self.config, instance_path=self.instance_dir)
        self.addCleanup(close_database, self.app)
        self.client = self.app.test_client()

        if self.push_app_context:
            ctx = self.app.app_context()
            ctx.push()
            self.addCleanup(ctx.pop)

    # ---------- putting known data in the cache ----------
    def seed(self, key, value):
        """Store a value in the cache as if a provider had just returned it."""
        from app.services import cache

        with self.app.app_context():
            cache.put(key, value)

    def seed_quote(self, ticker, price, previous_close=None, currency="USD",
                   sector="Technology", quote_type="EQUITY", name=None):
        """A delayed quote shaped like the one market_data builds from Yahoo."""
        change = price - previous_close if previous_close else None
        self.seed(f"quote:{ticker}", {
            "ticker": ticker, "name": name or f"{ticker} Inc.", "quote_type": quote_type,
            "exchange": "Test", "currency": currency, "sector": sector, "industry": None,
            "price": price, "previous_close": previous_close, "open": None,
            "day_high": None, "day_low": None, "change": change,
            "change_pct": change / previous_close * 100 if change is not None else None,
            "volume": None, "avg_volume": None, "market_cap": None,
            "week52_high": None, "week52_low": None,
            "market_time": "2026-11-24T21:00:00+00:00", "market_state": "CLOSED",
            "source": "test data", "delayed": True,
        })

    # ---------- acting as a user ----------
    def register_and_login(self, username="alice", password="password123"):
        self.client.post("/register", data={
            "username": username, "email": f"{username}@example.com",
            "password": password, "confirm_password": password,
        })
        return self.client.post("/login", data={"username": username, "password": password})

    def logout(self):
        return self.client.post("/logout")
