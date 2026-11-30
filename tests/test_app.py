"""
tests/test_app.py — the whole app, used the way a person would use it,
through Flask's test client (a pretend browser; no server needed).

    Accounts          registration rules, wrong password, pages need a login
    Holdings          adding a stock; every input rule; one user can't touch
                      another user's holdings
    No internet       every page still opens (or says "Data unavailable")
                      when providers can't be reached and nothing is saved
    Fresh download    the app starts without a .env file; dates format the
                      same way on Mac, Windows, and Linux

Run:  python -m unittest tests.test_app -v
"""
import os
import re
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from tests import AppTestCase, TestConfig

PROJECT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
class AccountTests(AppTestCase):

    def user_count(self):
        from app.models import User

        with self.app.app_context():
            return User.query.count()

    def test_register_then_log_in(self):
        """Normal use: create an account, log in, see the portfolio page."""
        response = self.register_and_login()
        self.assertEqual(response.status_code, 302)  # redirected after logging in
        self.assertEqual(self.client.get("/portfolio/").status_code, 200)

    def test_registration_rules(self):
        """Problem case: bad input is rejected with a message per field, nothing saved."""
        response = self.client.post("/register", data={
            "username": "a!", "email": "not-an-email",
            "password": "short", "confirm_password": "different",
        })
        page = response.get_data(as_text=True)
        self.assertIn("Letters, numbers, and underscores only.", page)
        self.assertIn("Invalid email address.", page)
        self.assertIn("Field must be between 8 and 128 characters long.", page)
        self.assertIn("Passwords must match.", page)
        self.assertEqual(self.user_count(), 0)

    def test_duplicate_username(self):
        self.register_and_login("alice")
        self.logout()
        response = self.client.post("/register", data={
            "username": "alice", "email": "other@example.com",
            "password": "password123", "confirm_password": "password123",
        })
        self.assertIn("That username is already taken.", response.get_data(as_text=True))
        self.assertEqual(self.user_count(), 1)

    def test_wrong_password(self):
        self.register_and_login("alice")
        self.logout()
        response = self.client.post("/login", data={"username": "alice", "password": "wrong-password"})
        self.assertEqual(response.status_code, 401)
        # One message for both cases, so the page can't reveal which usernames exist.
        self.assertIn("Invalid username or password", response.get_data(as_text=True))

    def test_pages_need_a_login(self):
        for url in ["/portfolio/", "/news/", "/market/", "/research/", "/insights/"]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/login", response.headers["Location"])


# ---------------------------------------------------------------------------
# Holdings: adding, the input rules, and privacy between users
# ---------------------------------------------------------------------------
class HoldingTests(AppTestCase):

    def setUp(self):
        super().setUp()
        self.register_and_login()
        self.seed_quote("AAPL", price=200, previous_close=195)

    def add(self, **fields):
        data = {"ticker": "AAPL", "shares": "10", "avg_price": "150"}
        data.update(fields)
        response = self.client.post("/portfolio/add", data=data, follow_redirects=True)
        return response.get_data(as_text=True)

    def saved_tickers(self):
        from app.models import Holding

        with self.app.app_context():
            return [h.ticker for h in Holding.query.order_by(Holding.id)]

    def test_add_holding(self):
        """Normal use: lower-case input with spaces is cleaned up and saved."""
        page = self.add(ticker=" aapl ")
        self.assertIn("Added AAPL to your portfolio.", page)
        self.assertEqual(self.saved_tickers(), ["AAPL"])

    def test_input_rules(self):
        """Problem cases: each invalid input is rejected with its own message."""
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        cases = [
            ({"ticker": "apple!"}, "Use a stock symbol such as AAPL"),
            ({"ticker": ""}, "This field is required."),
            ({"shares": "0"}, "Shares must be greater than 0."),
            ({"shares": "-5"}, "Shares must be greater than 0."),
            ({"avg_price": "-1"}, "Price must be greater than 0."),
            ({"shares": "ten"}, "Not a valid decimal value."),
            ({"purchase_date": tomorrow}, "be in the future."),
        ]
        for fields, message in cases:
            with self.subTest(fields=fields):
                self.assertIn(message, self.add(**fields))
        self.assertEqual(self.saved_tickers(), [])  # none of them was saved

    def test_unknown_symbol(self):
        self.seed("quote:ZZZZQ", None)  # Yahoo answered: no such stock or ETF
        self.assertIn("ZZZZQ was not found as a stock or ETF symbol", self.add(ticker="ZZZZQ"))
        self.assertEqual(self.saved_tickers(), [])

    def test_duplicate_holding(self):
        self.add()
        self.assertIn("AAPL is already in your portfolio.", self.add(shares="3"))
        self.assertEqual(self.saved_tickers(), ["AAPL"])

    def test_provider_unreachable_saves_with_a_warning(self):
        """Problem case: the symbol can't be checked offline; the user is told, nothing breaks."""
        page = self.add(ticker="MSFT")  # no saved quote for MSFT and the internet is blocked
        self.assertIn("Could not verify MSFT", page)
        self.assertEqual(self.saved_tickers(), ["MSFT"])

    def test_users_cannot_see_or_change_each_others_holdings(self):
        self.add()
        self.logout()
        self.register_and_login("bob")
        self.assertNotIn("AAPL", self.client.get("/portfolio/").get_data(as_text=True))
        self.assertEqual(self.client.get("/portfolio/1/edit").status_code, 404)
        self.assertEqual(self.client.post("/portfolio/1/delete").status_code, 404)
        self.assertEqual(self.saved_tickers(), ["AAPL"])  # still there


# ---------------------------------------------------------------------------
# No internet: every page must open, or say clearly that data is unavailable
# ---------------------------------------------------------------------------
PAGES = [
    "/", "/portfolio/", "/portfolio/add", "/stocks/AAPL", "/stocks/AAPL/history.json?range=1M",
    "/news/", "/market/", "/market/performance.json?range=1M", "/market/developments",
    "/research/", "/research/AAPL", "/insights/", "/insights/?a=AAPL&b=MSFT",
]
# 503 = the app's own "Data unavailable" response; anything else unexpected is a failure.
OK_STATUSES = {200, 503}


class NoInternetTests(AppTestCase):

    def check_every_page(self):
        for url in PAGES:
            with self.subTest(url=url):
                try:
                    status = self.client.get(url).status_code
                except Exception as exc:  # noqa: BLE001 — a crash is exactly what we're looking for
                    self.fail(f"{url} crashed: {exc!r}")
                self.assertIn(status, OK_STATUSES, f"{url} returned {status}")

    def test_with_nothing_saved(self):
        """A brand-new install with no internet: nothing in the cache at all."""
        self.register_and_login()
        self.client.post("/portfolio/add", data={"ticker": "AAPL", "shares": "10", "avg_price": "150"})
        self.check_every_page()

    def test_with_saved_prices_but_no_history_or_news(self):
        """Prices were saved earlier, but charts, news, and statements can't be fetched."""
        self.register_and_login()
        self.seed_quote("AAPL", price=200, previous_close=195)
        self.client.post("/portfolio/add", data={"ticker": "AAPL", "shares": "10", "avg_price": "150"})
        self.check_every_page()


# ---------------------------------------------------------------------------
# A fresh download: no .env file, any operating system
# ---------------------------------------------------------------------------
class NoSecretKeyConfig(TestConfig):
    SECRET_KEY = None  # as if there were no .env file


class FreshDownloadTests(AppTestCase):

    def test_starts_without_a_secret_key(self):
        """Problem case: no .env. The app makes its own key and keeps it for next time."""
        from app import create_app

        first = create_app(NoSecretKeyConfig, instance_path=self.instance_dir)
        key_file = os.path.join(self.instance_dir, "secret_key")
        self.assertTrue(os.path.exists(key_file))
        self.assertGreaterEqual(len(first.config["SECRET_KEY"]), 32)

        second = create_app(NoSecretKeyConfig, instance_path=self.instance_dir)
        self.assertEqual(first.config["SECRET_KEY"], second.config["SECRET_KEY"])  # logins survive a restart

    def test_key_from_env_is_used_when_present(self):
        self.assertEqual(self.app.config["SECRET_KEY"], "test-only-secret")
        self.assertFalse(os.path.exists(os.path.join(self.instance_dir, "secret_key")))


class TimeFormatTests(unittest.TestCase):

    def test_market_time(self):
        from app.routes.portfolio import et_time

        utc = timezone.utc
        self.assertEqual(et_time(datetime(2026, 11, 13, 21, 0, tzinfo=utc)), "Nov 13, 4:00 PM ET")
        self.assertEqual(et_time(datetime(2026, 11, 13, 17, 5, tzinfo=utc)), "Nov 13, 12:05 PM ET")
        self.assertEqual(et_time(datetime(2026, 11, 14, 5, 30, tzinfo=utc)), "Nov 14, 12:30 AM ET")
        self.assertEqual(et_time(datetime(2026, 7, 1, 14, 30, tzinfo=utc)), "Jul 01, 10:30 AM ET")  # summer time
        self.assertEqual(et_time(None), "time unavailable")

    def test_no_date_codes_that_fail_on_windows(self):
        """'%-I' (hour without a leading zero) works on Mac and Linux but raises on Windows."""
        offenders = []
        for path in list((PROJECT / "app").rglob("*.py")) + list((PROJECT / "app").rglob("*.html")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#", 1)[0] if path.suffix == ".py" else line  # comments may mention it
                if re.search(r"%-[A-Za-z]", code):
                    offenders.append(f"{path.relative_to(PROJECT)}:{number}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
