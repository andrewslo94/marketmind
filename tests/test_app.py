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

from tests import AppTestCase, TestConfig, close_database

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
        self.addCleanup(close_database, first)
        key_file = os.path.join(self.instance_dir, "secret_key")
        self.assertTrue(os.path.exists(key_file))
        self.assertGreaterEqual(len(first.config["SECRET_KEY"]), 32)

        second = create_app(NoSecretKeyConfig, instance_path=self.instance_dir)
        self.addCleanup(close_database, second)
        self.assertEqual(first.config["SECRET_KEY"], second.config["SECRET_KEY"])  # logins survive a restart

    def test_key_from_env_is_used_when_present(self):
        self.assertEqual(self.app.config["SECRET_KEY"], "test-only-secret")
        self.assertFalse(os.path.exists(os.path.join(self.instance_dir, "secret_key")))

    @staticmethod
    def env_example():
        """The settings in .env.example as {name: value} (comment lines skipped)."""
        text = (PROJECT / ".env.example").read_text(encoding="utf-8")
        pairs = [line.split("=", 1) for line in text.splitlines() if line.strip() and not line.startswith("#")]
        return text, {name.strip(): value.strip() for name, value in pairs}

    def test_env_example_lists_every_setting_with_no_real_values(self):
        text, values = self.env_example()
        settings = re.findall(r'os\.environ\.get\(\s*"([A-Z_]+)"', (PROJECT / "config.py").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(settings), 6)
        for name in settings:
            with self.subTest(setting=name):
                if name == "DATABASE_URL":  # advanced: documented but switched off, since an empty value would break it
                    self.assertIn(f"# {name}=", text)
                else:
                    self.assertIn(name, values)
        for name in ("SECRET_KEY", "FINNHUB_API_KEY", "FRED_API_KEY", "FMP_API_KEY"):
            self.assertEqual(values[name], "", f"{name} must be empty in .env.example")
            real = os.environ.get(name)  # from the developer's own .env
            if real and len(real) >= 8:
                self.assertNotIn(real, text)

    def test_env_example_copied_unchanged_works(self):
        """A new user copies .env.example to .env without filling anything in: empty means 'not set'."""
        from app import create_app

        _, values = self.env_example()
        copied = type("CopiedEnvExample", (TestConfig,), values)  # a config class with exactly those values
        app = create_app(copied, instance_path=self.instance_dir)
        self.addCleanup(close_database, app)
        self.assertGreaterEqual(len(app.config["SECRET_KEY"]), 32)  # generated, since it was empty
        client = app.test_client()
        client.post("/register", data={"username": "newuser", "email": "new@example.com",
                                       "password": "password123", "confirm_password": "password123"})
        client.post("/login", data={"username": "newuser", "password": "password123"})
        page = client.get("/market/").get_data(as_text=True)
        self.assertIn("FRED_API_KEY is not set in .env", page)  # an empty key is reported as missing, no crash


# ---------------------------------------------------------------------------
# Friendly error pages (templates/error.html, handlers in routes/main.py)
# ---------------------------------------------------------------------------
class ErrorPageTests(AppTestCase):

    def setUp(self):
        super().setUp()

        def crash():
            raise RuntimeError("deliberate test crash")

        # A page that fails on purpose, to see what a visitor gets from an unexpected error.
        self.app.add_url_rule("/test-crash", "test_crash", crash)

    def check(self, response, code, words):
        page = response.get_data(as_text=True)
        self.assertEqual(response.status_code, code)
        self.assertIn(words, page)
        self.assertIn("mm-navbar", page)  # inside the normal site layout, not Flask's plain page
        self.assertIn('href="/"', page)  # a way back
        return page

    def test_unknown_address(self):
        self.check(self.client.get("/no-such-page"), 404, "Page not found")

    def test_someone_elses_holding(self):
        self.register_and_login("alice")
        self.seed_quote("AAPL", price=200, previous_close=195)
        self.client.post("/portfolio/add", data={"ticker": "AAPL", "shares": "1", "avg_price": "100"})
        self.logout()
        self.register_and_login("bob")
        page = self.check(self.client.get("/portfolio/1/edit"), 404, "Page not found")
        self.assertIn("Go to your portfolio", page)  # logged-in visitors get a link to their own

    def test_address_typed_into_the_browser(self):
        self.register_and_login()
        self.check(self.client.get("/logout"), 405, "opened directly")  # logout only works as a button

    def test_expired_form(self):
        self.register_and_login()
        self.app.config["WTF_CSRF_ENABLED"] = True
        self.check(self.client.post("/portfolio/load-sample"), 400, "may have expired")

    def test_unexpected_error(self):
        self.app.config["PROPAGATE_EXCEPTIONS"] = False  # behave like the real server, not a test
        with self.assertLogs(self.app.logger, level="ERROR") as logs:
            page = self.check(self.client.get("/test-crash"), 500, "Something went wrong")
        self.assertNotIn("deliberate test crash", page)  # no technical details for the visitor...
        self.assertNotIn("Traceback", page)
        self.assertIn("deliberate test crash", "\n".join(logs.output))  # ...but they are in the server's log


# ---------------------------------------------------------------------------
# Works without Wi-Fi: every file a page loads comes from the app itself
# ---------------------------------------------------------------------------
# SHA-256 fingerprints of the bundled third-party files, recorded when they were
# downloaded and checked (Bootstrap against its published integrity hashes,
# plotly.js against a second copy from npm). Any change to a file changes this.
VENDOR_SHA256 = {
    "bootstrap.min.css": "3c8f27e6009ccfd710a905e6dcf12d0ee3c6f2ac7da05b0572d3e0d12e736fc8",
    "bootstrap.bundle.min.js": "0833b2e9c3a26c258476c46266e6877fc75218625162e0460be9a3a098a61c6c",
    "plotly-3.0.1.min.js": "a32e817bb121e9e89016ce4cee85ee3f1c66f6a6c95c4b53a5f488f77756d7a4",
    "inter-latin-wght-normal.woff2": "3100e775e8616cd2611beecfa23a4263d7037586789b43f035236a2e6fbd4c62",
}
# A <script src> or <link href> pointing at another website (http://, https:// or //).
EXTERNAL_ASSET = re.compile(r"<(?:script|link)\b[^>]*\b(?:src|href)\s*=\s*[\"'](?:https?:)?//", re.I)


class OfflineAssetsTests(AppTestCase):

    def test_pages_load_nothing_from_other_websites(self):
        self.register_and_login()
        self.seed_quote("AAPL", price=200, previous_close=195)
        self.client.post("/portfolio/add", data={"ticker": "AAPL", "shares": "10", "avg_price": "150"})
        for url in ["/", "/login", "/portfolio/", "/stocks/AAPL", "/news/", "/market/",
                    "/market/developments", "/research/", "/insights/"]:
            with self.subTest(url=url):
                page = self.client.get(url).get_data(as_text=True)
                self.assertIsNone(EXTERNAL_ASSET.search(page), EXTERNAL_ASSET.search(page))
        css = (PROJECT / "app/static/css/style.css").read_text(encoding="utf-8")
        self.assertNotRegex(css, r"url\(\s*[\"']?(?:https?:)?//")  # no web fonts or images from elsewhere

    def test_bundled_files_are_served(self):
        for name in VENDOR_SHA256:
            with self.subTest(name=name):
                response = self.client.get(f"/static/vendor/{name}")
                self.assertEqual(response.status_code, 200)
                self.assertGreater(len(response.data), 10_000)
                response.close()

    def test_bundled_files_are_unchanged(self):
        import hashlib

        for name, expected in VENDOR_SHA256.items():
            with self.subTest(name=name):
                data = (PROJECT / "app/static/vendor" / name).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
        self.assertTrue((PROJECT / "app/static/vendor/inter-LICENSE.txt").exists())  # the font's license must travel with it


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
