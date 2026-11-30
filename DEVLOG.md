# MarketMind — Development Log

A record of how MarketMind was built with AI assistance (Claude Code).

---

## 2026-11-12 — Phase 1A: Project setup and minimal Flask app

**What we built**
- Created the `marketmind/` project folder and a Python 3.13 virtual environment (`.venv`).
- Created `.env` with a randomly generated `SECRET_KEY` (made with Python's `secrets` module) and a `.gitignore` that keeps `.env`, `.venv/`, and `instance/` out of Git.
- `config.py` loads settings from `.env` using python-dotenv.
- `app/__init__.py` holds the `create_app()` application factory, with a temporary home route.
- `run.py` starts the dev server on port 5001 (macOS reserves port 5000 for AirPlay).
- `app/templates/home.html` is a placeholder home page.

**Problems encountered / fixes**
- CLAUDE.md existed only as pasted text, so it was saved into the new project folder.
- No GitHub account yet. The GitHub setup was moved to a later Phase 1 step.
- The VS Code ▶ Run button runs whichever file is open. With `app/__init__.py` open, nothing started, because that file only defines `create_app()`. Fix: run `run.py`.
- `python run.py` failed because Flask and python-dotenv had never been installed in `.venv` (`pip list` showed only pip). Fix: installed both with `.venv/bin/python -m pip install flask python-dotenv`, then saved versions with `pip freeze > requirements.txt` (Flask 3.1.3, python-dotenv 1.2.4). Checked with Flask's test client: `GET /` returned 200.

---

## 2026-11-12 — Phase 1B: Blueprint, base layout, dark theme

**What we built**
- `app/routes/main.py`: a `main` **blueprint** (a group of routes) holding the home page. `create_app()` now registers blueprints instead of defining routes itself.
- `app/templates/base.html`: a shared layout that every page extends. It has the navbar (collapses on mobile), a content block, and a footer with the disclaimer. It uses Bootstrap 5.3.3 from a CDN with SRI integrity hashes and Bootstrap's built-in dark mode.
- `app/static/css/style.css`: the MarketMind dark fintech theme, built on color tokens (CSS variables).
- `app/templates/home.html` was rewritten to extend `base.html`. It shows a hero, the planned feature sections (each clearly badged "Planned · Phase N", not clickable), and the data-honesty principles.

**Decisions**
- The navbar only links to pages that exist. Future sections appear as clearly labeled "Planned" cards, so there are no buttons that do nothing.

**Testing**
- Flask test client: `/` returns 200 and the Home link is highlighted as active, `/static/css/style.css` returns 200, and an unknown URL returns 404.
- Checked the Bootstrap CDN SRI hashes against the live files. Both match.

---

## 2026-11-12 — Phase 1C: GitHub

**What we did**
- Created a GitHub account and published the repository (private for now) from VS Code using **Publish to GitHub**, which handles sign-in through the browser. No GitHub CLI or Homebrew needed.
- Verified on github.com that `.env` and `.venv/` are not in the repo (kept out by `.gitignore`) and that both Phase 1A and 1B commits are there.

**Notes**
- Found that Phase 1B had not been committed yet (`git status` showed modified and untracked files), so we committed it before publishing.
- From here on, each step ends with `git add .`, `git commit -m "..."`, `git push`.

Phase 1 complete.

---

## 2026-11-14 — Phase 2A: Database and User model

**What we built**
- Installed **Flask-SQLAlchemy 3.1.1** (database ORM) and **Flask-Login 0.6.3** (login sessions). `requirements.txt` updated with `pip freeze`.
- `config.py`: added `SQLALCHEMY_DATABASE_URI`. Defaults to SQLite at `instance/marketmind.db`; a `DATABASE_URL` line in `.env` overrides it, so switching to PostgreSQL later is a config change only.
- `app/extensions.py`: creates the shared `db` and `login_manager` objects. They live in their own module (not in `__init__.py`) to avoid circular imports between the app factory and the models.
- `app/models.py`: the `User` table (id, username, email, password_hash, created_at) with `set_password()` / `check_password()` using Werkzeug hashing, plus the `user_loader` that Flask-Login uses to look up the logged-in user from the session cookie.
- `app/__init__.py`: `create_app()` now calls `db.init_app()`, `login_manager.init_app()`, imports the models, and runs `db.create_all()` so the tables are created on first start.

**Testing**
- Built the app in a script: the `users` table was created in `instance/marketmind.db`. Added a test user, read it back, confirmed the correct password returns True and a wrong one returns False, confirmed Flask-Login's `get_id()` works, then deleted the test user. Home page still returns 200.
- Werkzeug's default hash is scrypt (hash string starts with `scrypt:32768`), so no plain-text passwords are ever stored.

**Notes**
- `instance/` is git-ignored, so the database file never goes to GitHub.

---

## 2026-11-14 — Phase 2B: Registration, login, logout

**What we built**
- Installed **Flask-WTF 1.3.0** (forms + CSRF protection) and **email-validator 2.4.0** (needed by the Email validator). `requirements.txt` updated.
- `app/forms.py`: `RegistrationForm` (username 3–30 chars, letters/numbers/underscore; valid email; password ≥ 8 chars; confirm must match; username and email must be unused) and `LoginForm` (username, password, "keep me logged in").
- `app/routes/auth.py`: the `auth` blueprint with `/register`, `/login`, and `/logout`. Login uses one generic "Invalid username or password" message so the page can't be used to discover which usernames exist. The `?next=` redirect is only followed if it is a relative path on our own site. Logout is POST-only.
- `app/templates/auth/`: `register.html`, `login.html`, and a `_form_field.html` macro that renders a field with its label and error messages (so both pages share one piece of markup).
- `app/templates/base.html`: navbar now shows "Log in / Create account" when logged out and the username + a "Log out" button when logged in. Added a flash-message area above the page content.
- `app/extensions.py` + `app/__init__.py`: added `CSRFProtect`, registered the auth blueprint.
- `style.css`: dark-theme styling for form inputs, the auth card, and the navbar user chip.

**Decisions**
- Flask-WTF instead of hand-written forms, for CSRF protection and declarative validation.
- Emails are stored lowercased so `Demo@Example.com` and `demo@example.com` are the same account.

**Testing (Flask test client)**
- Register/login pages load (200). Bad input shows all three validation errors. Good registration redirects to login with a success flash and stores a scrypt hash, not the password. Duplicate username/email are rejected.
- Wrong password returns 401 with the generic message. Correct login shows the username and Log out button in the navbar. GET /logout is blocked (405); POST logs out; POST while logged out redirects to login.
- A POST without a CSRF token is rejected with 400, and the token is present in the rendered form.

---

## 2026-11-15 — Phase 3A: Holding table and portfolio CRUD (no live prices yet)

**Before starting:** confirmed Phase 2B in the browser (validation errors, registration, duplicate check, bad login, good login, logout). All six steps passed.

**What we built**
- `app/models.py`: new `Holding` table (user_id FK → users with ON DELETE CASCADE, ticker, shares, avg_price, optional purchase_date and notes, created_at/updated_at). A `UniqueConstraint(user_id, ticker)` means one row per stock per user. `cost_basis` is a `@property` (shares × avg price) calculated on the fly, never stored. `user.holdings` / `holding.owner` relationship with cascade delete.
- `app/forms.py`: `HoldingForm`. Ticker is trimmed and upper-cased by a filter, then checked against a regex (1–5 letters, optional `.B`-style suffix). Shares and price use `DecimalField` + `NumberRange` (> 0). `DateField` with `Optional()`; future dates rejected. `validate_ticker` rejects a ticker the user already holds, except the row being edited (`holding_id` passed in).
- `app/routes/portfolio.py`: `portfolio` blueprint at `/portfolio` with dashboard, add, edit, and POST-only delete. Every query filters by `current_user.id`; a helper returns 404 for any holding the user doesn't own. Also registers two app-wide Jinja filters, `money` and `shares`, for consistent number formatting in later phases.
- `app/templates/portfolio/dashboard.html` (summary cards + holdings table + empty state) and `holding_form.html` (shared by add and edit; reuses the `render_field` macro from `auth/`).
- Hookups: blueprint registered in `app/__init__.py`; "Portfolio" nav link in `base.html` shown only when logged in; stat-card and table styles in `style.css`.

**Decisions**
- Ticker *format* only is validated in 3A. Checking that a ticker really exists needs the market-data service, which is 3B.
- "Current value" and "Unrealized P/L" cards are shown as dashed placeholders labeled "Needs live prices · Phase 3B" rather than fake numbers, per the no-invented-data rule.
- Float columns (not Numeric) for shares/price: SQLite has no native decimal type, and Phase 3 calculations run in pandas floats anyway.

**Testing (Flask test client, in-memory DB)**
- Logged-out `/portfolio/` redirects to login with `?next=`. Empty state renders. Bad input (ticker `apple!`, 0 shares, negative price, future date) shows all four errors. ` aapl ` is stored as `AAPL`; `brk.b` as `BRK.B`. Duplicate ticker rejected on add and on edit-to-existing. Dashboard totals correct ($1,502.50 + $1,000.00 = $2,502.50). Edit pre-fills and updates. A second user gets 404 on another user's edit/delete and sees an empty table. GET delete is 405; POST delete works. Deleting a user cascades to their holdings.
- Real app started: `holdings` table created in `instance/marketmind.db` alongside `users`.

**Problems**
- One test assertion failed on `can't` because Jinja HTML-escapes the apostrophe as `&#39;`. The page displays correctly; only the test string needed changing.

---

## 2026-11-15 — Phase 3B: yfinance market data + caching

**Before starting:** Logan confirmed the Phase 3A browser test (all seven steps) and committed 335577b. Approved installing yfinance + pandas when asked.

**What we built**
- Installed **yfinance 1.8.0** (released 2026-11-03) and **pandas 3.1.1** (plus numpy, requests, curl_cffi as dependencies). `requirements.txt` refreshed. Checked the yfinance changelog first: 1.0 declared "no breaking changes", and `Ticker.info` / `history()` are unchanged through 1.8.0.
- `app/services/__init__.py`: the services layer (routes → services → provider; routes never call APIs directly).
- `app/models.py`: `CacheEntry` table (key, JSON value, fetched_at). A database-backed cache survives the dev server's auto-restarts, so prices fetched before the demo are still there when it starts.
- `app/services/cache.py`: `get_or_fetch(key, ttl_seconds, fetch)`. Checks memory → `cache_entries` → provider. Returns a `CacheResult` dataclass (value, fetched_at, from_cache, stale, error). If the provider fails and a stale copy exists, the stale copy is served with `stale=True` so the UI can say "last updated X ago" instead of breaking.
- `app/services/market_data.py`: `get_quote` (built from `Ticker.info`: price, previous close, open, day high/low, volume, market cap, 52-week range, name, sector, industry, exchange, Yahoo's quote timestamp, market state; always `source` + `delayed=True`), `get_quotes` (batch, each cached), `ticker_exists` (True / False / None = unreachable), `get_history(ticker, range)` with the 8 UI ranges mapped to yfinance period/interval and per-range TTLs (10 min intraday → 24 h for 5Y/MAX), and `history_dataframe` to rebuild a pandas frame from the cached JSON rows. Only EQUITY and ETF quote types are accepted.
- `app/forms.py`: `HoldingForm.validate_ticker` now also asks `ticker_exists`. Unknown → "was not found as a stock or ETF symbol". Provider unreachable → the holding is still saved and `routes/portfolio.py` flashes a "could not verify" warning (small helper added there).

**About the provider (for the write-up)**
- yfinance is unofficial and free, no API key. Yahoo's terms: personal use only. Quotes are delayed; rate limits are undocumented and Yahoo temporarily blocks IPs that call too often (`YFRateLimitError`). Hence: every call goes through the cache, quotes have a 15-minute TTL, and nothing is ever fetched twice within a TTL.

**Testing (in-memory DB + live Yahoo calls)**
- Cache: second call is a hit; survives clearing memory (DB layer); refetches after TTL; serves stale copy with error text when the fetcher raises; raises if there is no copy at all.
- AAPL quote fetched in ~0.5 s, second call < 0.05 s from cache, row present in `cache_entries`. Unknown symbol → None. SPY accepted as ETF. Batch of three all served from cache.
- History: all 8 ranges returned data (1D: 78 five-minute bars … MAX: 503 monthly bars back to 1985). Unknown ticker → empty DataFrame. Bad range key → ValueError.
- Form: `ZZZZQ` rejected with the not-found message; `msft` saved as MSFT with no warning.
- Real app boots and `cache_entries` now exists in `instance/marketmind.db`.

**Notes / nuances**
- The last 5-minute bar of the 1D range (15:55 ET) can differ by a few cents from the official closing price in the quote; both are correct, they're different prints.
- yfinance logs an `HTTP Error 404` line for unknown symbols. That's the provider saying "not found", not an app error.

**Addendum (same day) — price auto-fill on the holding form.** Logan asked that entering a valid ticker fill in its current price. Added `GET /portfolio/quote/<ticker>` (login-required, returns JSON via the cache: name, price, currency, Yahoo quote time, market state, stale flag, source, `delayed: true`), a `{% block scripts %}` hook in `base.html`, `static/js/holding_form.js` (looks up the ticker on blur/Enter with `fetch()`, shows a labeled "Delayed data" quote box, fills the price box only if it is empty or still holds our previous auto-fill, and tells the user to change it to what they actually paid), and quote-box styles. Tested: 200/404/400/302 responses and the rendered form markup. Design note: the auto-filled value is today's delayed price, not the purchase price, and the box says so.

---

## 2026-11-15 — Phase 3C: Live dashboard numbers + allocation chart

**Before starting:** Logan committed 3B (8fd709f) and said "Start 3C".

**What we built**
- `app/services/portfolio_calc.py`: `build_portfolio(holdings)` → `PortfolioSummary` with one `HoldingRow` per holding (value, unrealized gain $ and %, today's change $ and %, allocation %, quote time, fetch time, stale flag) and portfolio totals. Totals include only holdings that have a quote **and** are priced in USD; others are listed in `unpriced` / `non_usd` with a note on the row, so dollars are never added to other currencies and missing data is never hidden. Rows sorted largest value first. `allocation_chart_data()` returns plain lists for the chart.
- `app/routes/portfolio.py`: dashboard route now calls the service; new Jinja filters `signed_money`, `pct`, `big_number`, `et_time` (UTC → Eastern, since that's market time).
- `app/templates/portfolio/dashboard.html` (replaced): provenance banner (Delayed-data badge, source, latest quote time + market state, provider refresh time, 15-minute cache note, warnings for stale/unpriced/non-USD), four KPI tiles, holdings table with per-row quote timestamp, and the allocation chart card. Gains/losses use color **plus** a ▲/▼ sign so they're not color-alone.
- `app/static/js/dashboard_chart.js`: ranked horizontal bars, largest first, one hue (`#3987e5`), percentage printed at each bar end, hover shows the dollar value. Data arrives as JSON in a `<script type="application/json">` tag.
- Plotly is loaded as **plotly.js 3.0.1 from cdn.plot.ly** only on the dashboard. No Python `plotly` package needed: the figure is a JSON description that we build ourselves, which also shows what the Python wrapper would generate.
- `style.css`: gain/loss colors, provenance note, delayed badge.

**Decisions**
- Ranked bars instead of a donut for allocation: bars on one baseline make close values (23.7% vs 22.7%) readable; a donut does not.
- Per-row timestamps as well as a portfolio-level "latest/oldest refresh", because cached quotes for different tickers can be fetched at different times.

**Testing (in-memory DB, live quotes)**
- Portfolio of AAPL, MSFT, SPY (USD), SHOP.TO (CAD), ZZZZQ (unknown, inserted directly to simulate a delisted symbol). Totals, overall %, today's change, and allocations (sum = 100%) all equal hand-computed values from the same quotes. SHOP.TO priced but excluded from totals with a note; ZZZZQ shows "Data unavailable" and sorts last. Dashboard renders the banner, warnings, KPI values, chart JSON, and Plotly script; empty state still renders for a user with no holdings.
- Not yet verified visually in a browser (no browser automation here): Logan to check the chart layout.

---

## 2026-11-15 — Phase 3D: Stock detail pages with range-filtered price chart (Phase 3 complete)

**Before starting:** Logan committed 3C (cae6aab) and said "Please do 3D".

**What we built**
- `app/routes/stocks.py`: `stocks` blueprint. `/stocks/<ticker>` renders the full delayed quote (price, change, previous close, open, day range, 52-week range, volume, average volume, market cap, currency, exchange, sector/industry) with the same provenance banner as the dashboard, plus a "Your position" panel when the user holds the stock. Unknown symbol → a 404 page; provider down with nothing cached → a 503 "Data unavailable" page. `/stocks/<ticker>/history.json?range=1M` returns chart points for one of the eight ranges, timestamps converted to US Eastern and sent without a timezone suffix (plotly.js plots date strings as given), values rounded to 4 decimals.
- `app/templates/stocks/detail.html` and `not_found.html`.
- `app/static/js/stock_chart.js`: one-series line chart (2px, one hue), unified hover with crosshair, y-axis padded around the data instead of starting at zero, Plotly `rangebreaks` to drop weekends and non-trading hours so intraday charts have no flat overnight segments. The range buttons fetch and redraw with `Plotly.react`. A summary line under the chart shows the period change, range, bar count, and the delayed-data/source note.
- Hookups: blueprint registered; dashboard tickers link to detail pages; `fromiso` filter; CSS for the stats grid, hero price, and range buttons.

**Testing (in-memory DB, live data)**
- Logged-out → redirect. AAPL page shows name, quote time "Nov 13, 4:00 PM ET (market closed)", key stats including $5.18T market cap, and the position panel for a held stock; MSFT shows "Not in your portfolio". ZZZZQ → 404 page, `bad!ticker` → 404. All eight ranges return points (1D: 78 five-minute bars from 09:30 to 15:55 ET; MAX: 503 monthly bars from 1985). Bad range → 400. Unknown ticker history → empty points (chart shows "Data unavailable"). Dashboard links present.
- Not viewed in a browser here; Logan to check the chart (range buttons, hover, no overnight gaps).

**Phase 3 is complete:** holdings CRUD, yfinance + cache, live dashboard, stock pages with charts.

---

## 2026-11-16 — Phase 4A: Finnhub company news for holdings

**Before starting:** Logan created a free Finnhub account and added `FINNHUB_API_KEY` to `.env` (verified structurally without printing it; one test call returned 200 with `X-Ratelimit-Limit: 60`).

**About the provider**
- Finnhub REST API, free tier: personal/non-commercial use, 60 calls per minute (confirmed by the response headers). Key sent in the `X-Finnhub-Token` header, never in the URL, so it can't leak into logs. Company-news endpoint returns id, headline, source, unix datetime, summary, url, image, category, related.
- Observed limitation: Finnhub's ticker tagging is loose (a Berkshire/Nvidia story was tagged AAPL). The page says so.

**What we built**
- `config.py`: `FINNHUB_API_KEY` setting (None if missing).
- `app/services/news_service.py`: `get_company_news(ticker, days)` → cached 30 min (`news:AAPL:7d`), normalizes each article to a plain dict (ISO UTC `published_at`, provider summary kept verbatim), caps at 40 per ticker, maps 429 / 401 / network errors to `NewsError` so the cache can serve a stale copy. `get_portfolio_news(tickers)` merges per-ticker results, de-duplicates by article id (collecting every ticker an article was tagged with), sorts newest first, and returns `meta` (fetch times, stale flag, per-ticker failures).
- `app/routes/news.py`: `news` blueprint at `/news`, login-required, holdings → tickers → articles; `?ticker=` quick filter (full filters in 4D).
- `app/templates/news/index.html`: "Verified facts" banner (source, fetch time, 30-min cache note, tagging caveat, stale/failed warnings), article list with ticker badges linking to stock pages, headline → article link (`rel="noopener noreferrer"`), publisher + time in ET, and the provider summary labeled "Provider summary". Empty states for no holdings / no articles.
- Hookups: blueprint registered, "News" nav link, CSS. `.vscode/` added to `.gitignore`.

**Testing (in-memory DB, live Finnhub)**
- Two holdings → 76 merged articles, none duplicated, 4 tagged with both tickers, newest first; second call from cache. Logged-out → redirect; page shows banner, summaries, links, nav link; `?ticker=AAPL` filters; unknown ticker filter ignored; user with no holdings sees the empty state. With `FINNHUB_API_KEY=None` the page still renders and shows "Data unavailable (FINNHUB_API_KEY is not set in .env)" per ticker with a warning border.

**Notes**
- Article URLs are Finnhub redirect links (`finnhub.io/api/news?id=...`) that forward to the publisher. That's how the provider delivers them.

---

## 2026-11-16 — Phase 4B: Rule-based sentiment with reasons

**Before starting:** Logan committed 4A (e69fcdf) and approved installing vaderSentiment.

**Why a finance keyword list was needed (measured, not assumed)**
- Plain VADER on finance headlines: "Apple beats earnings estimates, raises guidance" → 0.00; "shares tumble after it misses revenue expectations" → +0.08; "Stock hits record high as demand surges" → −0.13. None of *beats, downgrade, tumble, layoffs, record* are in its 7,506-word lexicon.

**What we built**
- Installed **vaderSentiment 3.3.2** (dictionary-based, no model, no network). `requirements.txt` refreshed.
- `app/services/sentiment.py`: `FINANCE_LEXICON` (~170 finance terms scored on VADER's −4..+4 scale: results/guidance/ratings, price action, corporate/legal/regulatory events, plus overrides for words VADER gets wrong in finance such as *sell*, *cut*, *record*, *high*). Multi-word phrases ("raises guidance", "record high", "cuts dividend") are folded into single tokens before scoring so they can live in the dictionary while VADER's negation and intensifier rules still apply. `analyze(text)` returns label (thresholds ±0.10 on the compound score), score, and the matched finance terms as the reason; `analyze_article()` scores headline + provider summary (the only article text we have).
- `app/routes/news.py`: attaches `sentiment` to each article (cheap, uncached).
- `app/templates/news/index.html`: dashed purple "Interpretation" block under each article (label with ▲/●/▼, score, matched terms colored by polarity, which text was used), plus a banner line stating sentiment is computed by MarketMind and not part of the reporting. `style.css`: interpretation styles.

**Testing**
- 12 hand-written headlines: all labeled as expected (e.g. beats/raises guidance → +0.78 positive; cuts dividend/losses → −0.72 negative; "to report results Thursday" → neutral). "Shares did not fall despite weak guidance" → positive via VADER's negation flip, which is debatable; added *weak guidance / soft guidance / disappointing* to the list afterward.
- Live page with AAPL + MSFT: 76 articles labeled (43 positive / 20 negative / 13 neutral), interpretation block and banner present.

**Notes**
- The keyword list is deliberately a plain Python dict at the top of `sentiment.py` so it can be shown and edited in the demo.

---

## 2026-11-16 — Phase 4C: Extractive summaries + rule-based implications

**Before starting:** Logan committed 4B (cf63cf7) and said "start phase 4c". No install needed.

**What we built**
- `app/services/summarizer.py`: **extractive** summaries. Sentences are split (abbreviations like *Inc.*, *U.S.* protected), scored with explainable rules (+1 first sentence, +2 names the company, +1.5 contains a figure, +0.5 per finance keyword up to +2, −1 too short/long, boilerplate such as "sign up"/"read more" excluded), and the top two are shown in original order. Nothing is paraphrased or generated. If the source text has ≤ 2 usable sentences, `is_full_text=True` and the page shows no auto-summary (the provider summary already is the whole text). Every sentence's score and reasons are returned for transparency.
- `app/services/implications.py`: 16 keyword rules (results beat/miss, guidance raised/cut, analyst upgrade/downgrade, M&A, product launch/approval, legal/regulatory, layoffs, dividend/buyback, security incident/outage, leadership change, tariffs/trade, rates/inflation, AI/technology investment). Each fires only when its keywords appear (whole-word matching; " ai " guarded so "airline" doesn't match), and reports the matched keywords, a generic implication, and "what to watch". No rule → "No rule matched" shown, nothing invented. Wording deliberately avoids buy/sell language.
- `app/routes/news.py`: attaches `summary_auto` and `implications` per article; passes company names from cached quotes to the summarizer.
- `app/templates/news/index.html`: "Auto-summary" paragraph (dashed purple left border, "n of m sentences selected; no generated wording") and a "Potential implications" block (topic colored by direction, matched keywords, implication, watch item; up to 3). Banner now states the methods for sentiment, summary, and implications. `style.css` additions.

**Testing**
- Splitter: 3 sentences from text containing "Inc." and "U.S.". Summarizer on a 5-sentence sample: picked the lead sentence (5.5 points: first, names company, figure, finance terms) and the buyback sentence; excluded the newsletter boilerplate and the low-value "based in Redmond" sentence. Short text flagged as full text.
- Implications: beat + raised guidance + buyback + upgrade all detected with their keywords; plain text matches nothing; "airline" doesn't trigger the AI rule; no buy/sell words in any rule text.
- Live page (AAPL + MSFT, 76 articles): 17 auto-summaries (the rest were ≤ 2 sentences), 39 articles with implications, 37 "No rule matched". Most common topic: AI/technology investment.

**Decisions**
- Implications are generic by design (same wording per topic). Making them company-specific would require inventing analysis, which the rules forbid; the sector-level analysis comes in Phase 5 with the topic → sector map.

---

## 2026-11-16 — Phase 4D: News filters (Phase 4 complete)

**Before starting:** Logan committed 4C (f600bf4) and said "Please start 4D". No install.

**What we built**
- `app/services/news_service.py`: `parse_filters(args, tickers)` turns the URL's query parameters into a clean dict (unknown ticker, bad date, or bogus sentiment value → that filter is simply off, so a hand-edited URL can't break the page); `filter_articles(articles, filters, names)` keeps articles that satisfy every active filter: ticker, company/keyword text (searched across headline, provider summary, publisher, tickers, and the company names from cached quotes, so "Apple" finds AAPL stories), date range (publication date in US Eastern), category, sentiment (MarketMind's label); `active_filter_count`. Filtering runs on the already-fetched list, so it never costs a provider call.
- `app/routes/news.py`: always fetches all holdings' news (each ticker is cached), analyzes, then filters; passes `total`, `categories` (from the data), `names`, `filters`, `active_filters`.
- `app/templates/news/index.html`: GET filter form (ticker select with company names, text search, from/to dates, category, sentiment, Apply, ✕ clear) replaces the quick ticker buttons; "Showing X of Y articles (N filters active)" line; "No articles match these filters" state with a Clear button. `style.css`: filter bar + dark `form-select`.

**Why a GET form:** the filters live in the URL, so a filtered view can be bookmarked or shared and the back button works. That's the conventional choice for search/filter pages.

**Testing**
- Unit tests on synthetic articles: each filter alone, invalid params ignored, company-name search via the names map, keyword search in summary, date_from excludes undated articles, combined filters with the correct active count.
- Live page (AAPL + MSFT): 76 of 76 with no filters; ticker=AAPL → 40; sentiment=negative → 20 and every badge on the page is negative; three combined filters → 25 with "3 filters active"; nonsense keyword → 0 with the no-match state; garbage parameters → 200 with no filters active.

**Phase 4 is complete:** company news → sentiment with reasons → extractive summaries + implications → filters.

---

## 2026-11-17 — Phase 5A: Market Overview (indexes, Treasury yields, commodities)

**Before starting:** Logan added `FRED_API_KEY` to `.env` (for 5B). Verified without printing it: 32 lowercase letters/digits, git-ignored, and a live test call returned the latest Fed funds rate (3.88% for October 2026).

**Probing the data first (measured, not assumed)**
- All 17 instruments return quotes from Yahoo via `Ticker.info`: indexes come back as `quoteType` INDEX, commodities as FUTURE. A cold load of all 17 takes about 4.7 s; after that the 15-minute cache serves them instantly.
- Yahoo's CBOE Treasury-yield indexes are in **percent** (^TNX 5.107 = 5.107%). Cross-checked against FRED's official series: DTB3 4.13 / DGS5 4.98 / DGS10 5.15 / DGS30 5.47 (Nov 13) versus Yahoo 4.143 / 4.907 / 5.107 / 5.461 (Nov 17 live), within 0.08 percentage point across two trading days.
- Different exchanges report different quote times (S&P 500 11:38 ET, Russell 2000 11:23 ET; Nikkei last traded 1:45 AM ET), so every row shows its own time.

**What we built**
- `app/services/market_data.py`: `get_market_quote(symbol)` (cache key `mquote:`) accepts INDEX and FUTURE; `_fetch_quote` gained an `allowed_types` parameter. `get_quote` still accepts only stocks/ETFs, so an index can't be added as a holding.
- `app/services/market_overview.py`: instrument list in four groups (U.S. indexes + VIX, global indexes, Treasury yields, commodities), unit-aware formatting (indexes in points; yields in percent with daily change in **basis points**, because a percent change of a yield is easy to misread; commodities in dollars per unit, with the futures contract month when the provider names one), session labels, the **10-year minus 13-week spread** (a calculation; its explanatory note is labeled interpretation), and `index_performance(range)` = percent change since the first close of the period.
- `app/routes/market.py`: `market` blueprint, `/market/` page and `/market/performance.json?range=` (1M, 3M, 6M, 1Y, 5Y), both login-required.
- `app/templates/market/index.html`: provenance banner, U.S. index tiles, three compact tables, yield spread + interpretation box, the performance chart with its period control above it, a table view, and unit footnotes.
- `app/static/js/market_chart.js`: plotly.js line chart. Hookups: blueprint registered, "Markets" nav link, CSS.

**Chart decisions (dataviz guidance + measured checks)**
- Percent change since the start of the period puts indexes at very different levels (S&P ≈ 7,300, Russell ≈ 2,700) on one axis, with no second axis.
- Ran the palette validator (via macOS's built-in JavaScriptCore) against our card background `#121826`. Four line colors passed the adjacent-pair check but failed the every-pair check (orange vs yellow: ΔE 10.6 normal vision, 4.8 deuteranopia). Lines cross freely, so the chart shows **three** indexes with distinct stories (S&P 500 large companies, Nasdaq tech-heavy, Russell 2000 small companies), which pass every check. The Dow keeps its tile.
- Legend always; end labels only when line ends are ≥ 18 px apart and the chart is ≥ 640 px wide (otherwise legend + table carry the names, never nudged labels); end-dots with a ring in the card color; table view built with `textContent`; the old chart stays dimmed while a new period loads; legend clicking disabled (hiding a line would orphan its dot and label).

**Visual testing in headless Chrome (first time we could see a page)**
- Rendered the real page HTML with live chart data and screenshotted desktop, 5Y, and a true 390 px phone view (Chrome won't make a window under ~500 px, so the phone view was rendered inside a 390 px iframe). Found and fixed:
  1. Empty strip on the right of the chart: Plotly stretched the axis to fit data-anchored labels, and also pads 5% wherever there are dot markers. Labels are now anchored to the plot edge, the x range is set to the first/last date, and the end-dots draw over the edge (`cliponaxis: false`).
  2. **Gain/loss colors on table cells were being overridden by Bootstrap** (`.table > :not(caption) > * > *` beats `.mm-gain`). This also affected the Portfolio dashboard's Today and Unrealized P/L columns since 3C, which showed white instead of green/red. Fixed with more specific selectors; before/after dashboard screenshots confirm.
  3. Long tile names wrapped and misaligned the numbers → two-line label height; card notes moved under titles.
  4. Phone: the table's Change column was pushed off-screen → moved next to the name, kept on one line.
- One false alarm: a screenshot showed the wrong period button highlighted. The DOM showed the correct state; the screenshot had frozen Bootstrap's 0.15 s fade. Later screenshots disable transitions.

**Testing**
- Unit rules (bps, $, points, "Data unavailable", direction at display precision); unknown symbol → "Data unavailable"; spread equals 10-yr minus 13-wk; 17/17 instruments live; every chart period returns three series starting at 0% with change matching start/end closes; bad period → 400; logged-out → redirect; quote-type separation both ways; Home, Portfolio, News, Stock, and Add pages still 200.

**Known follow-up:** the Home page still labels Portfolio, News, and Market Intelligence as "Planned" (unchanged since Phase 1B). Fix during Phase 8 polish.

---

## 2026-11-17 — Phase 5B: U.S. economic indicators from FRED

**Before starting:** Logan committed 5A and said "start 5B". No install (uses `requests`, already present).

**About the provider (checked on FRED's own documentation pages)**
- FRED = Federal Reserve Economic Data, run by the Federal Reserve Bank of St. Louis. It republishes official statistics: BLS (prices, jobs), BEA (GDP), Federal Reserve Board (policy rate). Free key.
- **Rate limit: 120 requests per minute** (FRED errors page: "Up to 120 requests per minute are allowed before being served a 429 error code"). We make 7 calls, cached 6 hours.
- **Terms of use require apps to display:** "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis." Shown in the indicators banner.
- Third-party copyrighted series need the owner's permission beyond personal use. Checked all 7 series' notes for "Copyright": none (they're U.S. government data).
- **Security:** FRED only accepts the key as a URL parameter, so a raw network error message (which includes the URL) would contain the key. All errors are replaced with plain messages (`raise FredError(...) from None`) before they can reach logs, the cache, or the page. A test injects a failure whose message contains the key and confirms it appears nowhere.

**What we built**
- `config.py`: `FRED_API_KEY`.
- `app/services/fred_service.py`: fetches observations (3 years) per series through the cache (`fred:<SERIES>`, 6 h); FRED's "." becomes `None` and is never filled in. Six indicator cards: CPI inflation and core inflation (**12-month change calculated from the price index**), unemployment rate (as published), jobs added (**monthly change in PAYEMS**, thousands), Fed funds target range (lower + upper limit, when the current range took effect and what it was before), real GDP growth (as published, annualized). Server-drawn SVG sparklines (2 years; 3 years for GDP; a staircase for the policy rate) that break at missing data, end in a blue dot, and have hover bands with native tooltips ("Sep 2026: 3.7%").
- `app/routes/market.py`: passes `econ=build_indicators()` to the page.
- `app/templates/market/index.html`: "U.S. economic indicators" section with an "Official data" banner, fetch time, the FRED notice, and six cards. Each card shows a one-line definition, the period, whether MarketMind calculated the value, the comparison with the previous period, notes, and the publishing agency with links to the official FRED series pages.
- `style.css`: card and sparkline styles. Comparisons are neutral text, not green/red: whether rising unemployment or inflation is "good" is a judgment the app doesn't make.

**What the data showed**
- FRED has **no October 2025 value** for CPI, core CPI, and the unemployment rate, while payrolls are complete. The pattern (price survey and household survey missing, establishment survey present) matches the October–November 2025 federal government shutdown, when BLS could not collect those surveys. Consequence: October 2026's 12-month inflation can't be calculated, so the card shows September 2026 (the latest calculable month) with a note saying exactly why. FRED's own transformation agrees: its "percent change from year ago" is also missing for October 2026.

**Problems and fixes**
- `TypeError: 'builtin_function_or_method' object is not iterable` in the template: `econ.items` in Jinja finds the dictionary's built-in `.items()` method before the `"items"` key. Renamed the key to `cards`.
- Headless-Chrome screenshot showed "3.75%–4.00%" wrapping next to its sparkline → compact form "3.75–4.00%", kept on one line.

**Testing**
- Calculation rules (month arithmetic across year ends, 12-month change, monthly change, gaps never bridged, formats, sparkline geometry incl. staircase).
- **Cross-checked our arithmetic against FRED's own transformations:** 12-month change for CPIAUCSL and CPILFESL vs `units=pc1` (15 months each) and payroll change vs `units=chg` (17 months): worst difference 0.0000.
- Live: 6/6 cards; cold load 2.3 s, warm 10 ms. Missing key → "Data unavailable: FRED_API_KEY is not set in .env" with the rest of the page intact. Key never in page HTML. Other pages still 200. Desktop and 390 px phone screenshots checked.

---

## 2026-11-17 — Phase 5C: Market developments (topic detection + sector impact)

**Before starting:** Logan committed 5B and said "Start 5c". No install.

**Probing first:** Finnhub general news returned 100 articles (Reuters 74, CNBC 26) covering about 36 hours, all with summaries and none tagged with tickers. A first draft of topic keywords matched only 25 of 100. The misses shaped the final map: "ahead of Nvidia results" (earnings), "Russian drone attack" and "tanker attacks" (geopolitics), "US retail sales increase" (no topic, so "employment" became **Jobs & consumer spending**). A bare "war" would also catch "trade war", so topics can list phrases to ignore.

**What we built**
- `app/services/topic_map.py` (new, **the map we write together**; pure data, meant to be read and edited): 8 topics (interest rates & central banks, inflation, jobs & consumer spending, tariffs & trade, oil & commodities, corporate earnings, technology & AI, geopolitics & conflict). Each has keywords, exclusions, why it matters, what to monitor, and **two opposite scenarios** (e.g. rates falling vs rising), each with direction phrases and the sectors that could see potential positive or negative implications, with example companies. 45 example companies, each filed under its own sector. Direction phrases are generated from subject × verb lists in both word orders (`moves(["oil"], "up")` → "oil rises", "rising oil", …): 3,888 phrases from a few short lists.
- `app/services/market_news.py` (new): normalizes text, compiles each topic's keywords and each scenario's phrases into **one combined regex** (fast), classifies articles (one keyword in the headline, or two different ones in the summary), detects direction by counting articles per scenario (a scenario "leads" with more articles and at least 2× the other; otherwise "mixed" or "none", and both scenarios are shown), spots example companies named in the text, and orders each topic's articles most-on-topic first. Earnings uses "read-through": its sector lines come from the companies named in the coverage.
- `app/services/news_service.py`: one shared `_finnhub_get` helper (same error handling for company and market news; also catches non-JSON replies now) and `get_market_news()` (cached 30 min).
- `app/routes/market.py`: `/market/developments`. `app/templates/market/developments.html` (new): banner separating **Verified facts** from **Interpretation**, topic chips (and which topics have no coverage), one card per topic with facts on the left (headlines, publisher, time, matched keywords, companies named) and a dashed interpretation panel on the right (why it matters, direction + the exact words matched, sector scenarios with example companies linking to their stock pages, opposite scenario collapsed, what to monitor), then the full headline feed with topic tags. `index.html`: Overview / Developments tabs. `style.css`: tabs, chips, panels.

**Problems and fixes**
- "Fed cuts rates" matched nothing: keywords had "the fed" but not "fed", because "fed" is also a verb. Added "fed" plus verb exclusions ("fed into", "fed up", …); spot-checked both directions.
- Sort tie-break ordered equal-coverage topics oldest-first. Fixed with two stable sorts.
- Cards led with the newest story, which put an off-topic "AI exam cheating" story first. Now most-matched-keywords first: e.g. "US to curb China's access to AI chips".
- Screenshot tooling: `sips --cropOffset 0 0` is ignored (it center-crops); offsets of 1 work.

**Testing**
- Map consistency (every sector valid, every example company under its own sector, aliases unique). Nine handwritten headlines: correct topics and directions, "airline" isn't AI, "election results" isn't earnings, "trade war" isn't geopolitics; mixed and no-signal cases.
- Live: 37 of 100 articles matched; six topic cards (geopolitics 12 leaning "tensions rising" 6–0, oil 10 mixed 1–1, tech & AI 9, earnings 6 naming NVDA, rates 4, jobs 1); no coverage for inflation or trade. Page renders, example-company links open stock pages, tabs on both Markets pages, News page unchanged after the refactor ("Showing 40 of 40"), missing key → "Data unavailable". Desktop and phone screenshots checked.

**Known limits (shown on the page):** keyword rules can't read negation ("no rate cut") or context, so every signal lists its matched words; sector effects are general textbook relationships, not predictions.

---

## 2026-11-17 — Phase 5D: Sector impact summary, portfolio exposure, live numbers (Phase 5 complete)

**Before starting:** Logan committed 5C (e3c37dd) and said "Start 5D". No install.

**Data check first:** a holding's sector comes from Yahoo, which uses its own names ("Consumer Cyclical", "Financial Services", "Basic Materials", ...). Fetched Yahoo's sector for all 45 example companies in the topic map: Yahoo uses exactly 11 names, and every company, translated, matches the sector we filed it under. Funds report no sector (SPY: `None`), so they're never guessed.

**What we built**
- `app/services/topic_map.py`: `YAHOO_TO_SECTOR` (Yahoo's names → the 11 sectors) and a `live` list per topic: the numbers to show beside it, e.g. rates → Fed funds target range (FRED) + 10-year Treasury yield (Yahoo); oil → WTI, Brent, gold; geopolitics → VIX, Brent, gold.
- `app/services/portfolio_calc.py`: each holding row keeps Yahoo's `sector` and `quote_type`; new `sector_exposure(summary)` = share of current USD value per sector, largest first. Funds, unpriced holdings, and non-USD holdings are listed separately with the reason. Reusable for Phase 6's diversification check and Phase 7's risk question.
- `app/services/market_news.py`: `sector_impact()` rolls every development up by sector (leading scenarios add ▲/▼ lines; developments without a clear direction mark their sectors "direction unclear") and labels each sector *signals lean positive / negative*, *mixed*, *direction unclear*, or *no current signal*, with the evidence and article counts; `link_holdings()` marks which of your holdings each development touches; `attach_live_numbers()` adds the related numbers (facts, each with its own time or period).
- `app/services/market_overview.py` `instrument_row(symbol)` and `app/services/fred_service.py` `get_indicator(key)`: small public lookups so other pages reuse the cached quotes and indicator cards.
- `app/routes/market.py`: the developments route now builds exposure → impact → holdings links → live numbers.
- `app/templates/market/developments.html` + `style.css`: "Sector impact summary" (labeled interpretation) with a "Your portfolio and these developments" panel (your sectors' weights, label, linked topics, funds explained) and a card per sector with signals; "Related numbers" in each topic's facts column; "Your holdings in these sectors" in each interpretation panel.

**Problems and fixes**
- The jobs topic "leaned strengthening" on **one** article, and that one article labeled Utilities and Real Estate "lean negative" and Financials "lean positive". One story isn't a trend: a direction now needs at least **2 articles** (plus the existing 2× rule). A lone article shows as "Too little to call a direction", and both scenarios are shown. This also improves the 5C cards.
- "(1 articles)" / "1 article(s)" grammar fixed.
- Earnings read-through lines kept the label "(industry of companies named...)" inside the sector name, which would break the rollup; split into a plain `sector` plus a display `qualifier`.

**Testing**
- Exposure with AAPL, MSFT, XOM, JNJ, SPY, SHOP.TO: Technology 45.8% (AAPL, MSFT), Energy 30.6%, Healthcare 10.2%, SPY 13.4% listed as a fund; sector shares + fund share = 100.0% of USD value; SHOP.TO listed as CAD.
- Rollup on controlled developments built from the real map: geopolitics "rising" makes Industrials *mixed* (defense ▲, airlines ▼), Technology *negative*, Energy and Materials *positive*; untouched sectors *no current signal*; holdings linked per development (leading scenario only vs both when unclear).
- One article → "weak"; two → "leans". Live: every topic's related numbers available (e.g. VIX 25.39, Brent $93.40, Fed range 3.75–4.00%, unemployment 4.1% Oct 2026). Page with holdings shows the panel, "You hold" badges, per-card holdings lines; a user without holdings sees an invitation instead. Portfolio, Overview, News, Stock pages unchanged. Desktop screenshots checked.

**Phase 5 is complete:** market overview (indexes, yields, commodities), FRED economic indicators, market developments with topic detection, and sector impact connected to the user's portfolio.

---

## 2026-11-19 — Phase 6A: Research universe + hybrid fundamentals (FMP + Yahoo)

**Before starting:** Logan created a free Financial Modeling Prep account and added `FMP_API_KEY` to `.env` (verified without printing it).

**Checking the provider first**
- FMP's own pages block automated reading, so free-plan limits came from summaries checked in November 2026 (250 requests/day, 500 MB per 30 days, up to 5 annual statements, legacy API for paid customers only) and from real calls.
- The key works in an `apikey` **request header**, so it never appears in a URL. All 8 endpoints we need answered for Apple.
- **Coverage test:** the free plan serves a fixed list of popular stocks. 21 of the 45 topic-map companies were covered; the rest returned HTTP 402 "not available under your current subscription". **None** of 24 Materials, Real Estate, and Utilities companies tried were covered. Yahoo had five years of statements with every needed line for blocked companies (NextEra, Prologis, Linde).
- **Decision (Logan): option 1, hybrid.** FMP where covered, Yahoo otherwise, and MarketMind calculates every ratio itself. CLAUDE.md's tech-stack row updated.

**Cross-checking the two providers before trusting the hybrid**
- Line by line for Apple, Exxon, Coca-Cola, JPMorgan: revenue, net income, equity, current assets/liabilities, operating cash flow, capex, free cash flow **identical**. Operating income differed for Coca-Cola (8%) → stored, never scored. Total debt can differ a few percent (lease obligations counted differently). Banks' revenue and debt are defined completely differently by each provider (JPMorgan revenue $280B vs $182B).

**What we built**
- `data/universe.csv`: 64 companies, 4–9 in each of the 11 sectors (all 45 topic-map companies plus AI networking, data-center power, healthcare, payments, etc.). Name, sector, industry, and reporting currency were pulled from Yahoo, and every row was checked: an equity, priced in USD, statements in USD, in the intended sector.
- `app/services/research_data.py`: `load_universe()` (validates the CSV), `get_fundamentals()` (FMP's three statements, or Yahoo's when FMP returns 402, hits its daily limit, or has no key; one normalized record of 5 annual years; cached 7 days), and `compute_metrics()`: 14 metrics by MarketMind's formulas (revenue growth 1-yr and 3-yr, net income growth, net margin, ROE, debt to equity, current ratio, free cash flow and its margin, profitable years, P/E, P/B, P/S, FCF yield), each with its formula, inputs, and a note when it isn't meaningful (net loss, negative equity, missing market value, non-USD). Banks and brokers (JPM, BAC, GS) use the 5 metrics that are comparable.
- `app/cli.py` + registration in `app/__init__.py`: `flask --app run refresh-fundamentals [TICKERS...]` loads statements into the cache and prints a summary table, the source per company, and the FMP calls used. New concept: Flask CLI commands built with `click`.
- `config.py`: `FMP_API_KEY`.

**Problems and fixes**
- "Profitable years" came out 5 of 5 from FMP but 4 of 4 from Yahoo for Apple (Yahoo lacked a 5th year of net income), so the metric depended on the provider. It now always looks at the latest 4 years.

**Testing**
- Universe: 64 rows, all 11 sectors, every topic-map company present with the same sector.
- Formulas on a handmade company (all 14 metrics exact) plus net loss, negative equity, no market value, non-USD statements, bank, and empty cases.
- **Same company from both providers:** Apple 14 of 14 metrics identical; Coca-Cola 14 of 14 identical except debt to equity (3.65%, lease accounting, disclosed in the metric's note); JPMorgan's 5 bank metrics identical.
- No FMP key → Yahoo for everyone, 0 FMP calls.
- Full run: 64 companies in 81 s, 31 from FMP and 33 from Yahoo, 0 failures, 116 FMP calls (≈205 of 250 used today including the checks). Repeat run: 0 s, 64/64 from cache, 0 FMP calls. Existing pages unchanged.

---

## 2026-11-19 — Phase 6B: Research Confidence Score

**Before starting:** Logan committed 6A (3093a47) and said "Start phase 6b". No install, no new key.

**What we built**
- `app/services/scoring.py` (new). Five categories, each 0–100, weighted 25/20/20/20/15:
  - **Financial health** (statements): debt to equity, current ratio, net margin, free cash flow margin, revenue growth (3-yr average, else 1-yr), profitable years. Banks/brokers: return on equity, net income growth, profitable years.
  - **Industry & market conditions**: the sector's label from Market developments (lean positive 75 · mixed/unclear 50 · lean negative 25; interpretation, so never 0 or 100) and the sector's 3-month price momentum vs the S&P 500 (average of the universe companies in that sector).
  - **News & catalysts**: this week's company news (Finnhub, ≥ 3 articles): sentiment `50 + 50 × (positive − negative) ÷ total` and catalyst events from the Phase 4 implication rules (`50 + 50 × (positive − negative) ÷ catalyst articles`, ≥ 2 needed).
  - **Valuation**: P/E, P/S, and free cash flow yield (banks: P/E, P/B) compared with the **median of the company's peers**, as a ratio (≤ 0.75× earns 100 … above 1.33× earns 0) or, for yields, a gap in percentage points.
  - **Historical performance & risk**: 1-year return vs the S&P 500, annualized volatility, worst drop from a 1-year high (Yahoo daily closes, dividend-adjusted).
- Every rule is a **band table at the top of the file** (`BANDS`, `SIGNAL_POINTS`, `WEIGHTS`, `OUTLOOK`). A category is the average of its sub-scores; **missing data is left out, never counted as zero**; weights rescale over the categories used, and fewer than 3 categories means no overall score. Outlook: ≥ 65 positive, ≥ 45 neutral, else negative. Key risks and strengths are plain sentences generated from the same numbers. The disclaimer ("not the probability of a profit, a price prediction, or a recommendation") is a constant shown with every result.
- `app/cli.py` + registration: `flask --app run research-scores` (ranked table) and `--explain TICKER` (every sub-score with its measured value, points, the exact rule, and context such as the sector median). Fresh Finnhub calls are spaced 1.1 s apart to respect its 60 calls/minute.

**Problems found by reading real breakdowns, and fixes**
- **Percentile ranks were too coarse in small peer groups**: JPMorgan's valuation scored 0 because its P/E was 14.9 vs Goldman's 14.2 with only two other banks. Valuation now compares with the peer *median* (ratio bands), which grades how far from typical a company is: JPMorgan's P/E is 1.18× the other banks' median → 25, and the category notes "only 2 peers, treat as a rough guide".
- **Growth bands were cliff-edged**: a 2.4% profit dip scored 0, the same as a collapse. Small declines (to −3%) now earn 25.
- **A positive event was listed under risks**: NVIDIA's risks said "catalyst events: Product launch …; Analyst downgrade …". Positive and negative events are now kept apart: positive ones under strengths, negative under risks.
- **Sector context mixed directions**: it now reads "negative: Geopolitics & conflict, Interest rates · unclear: Technology & AI, …".
- Checked JPMorgan's 6 "security incident or outage" events: real stories (a vendor data breach, a banking outage, a cyberattack disclosure) plus two loosely tagged industry stories. Rule left as is.

**Testing**
- Unit tests on an invented 7-company world with hand-checkable answers: band edges, every health sub-score, the median comparison (a loss-maker is excluded from peers), the small-bank-group note, news formulas, too-few and unavailable news left out (4 of 5 categories, weights rescaled), outlook cut-offs, and every risk/strength sentence traced to its number.
- Live, all 64 companies: first run 123 s (fresh news spaced for Finnhub), repeat 2 s from cache. 14 Positive · 44 Neutral · 6 Negative; scores 37–75, median 59; all 5 categories used for every company. Sector averages span 50–66, so no sector is favored by construction.

---

## 2026-11-19 — Phase 6C: Research pages + diversification check (Phase 6 complete)

**Before starting:** Logan committed 6B (67683df) and said "Please start phase 6c". No install.

**Design decision: pages read a saved batch.** Scoring all 64 companies needs about 64 news calls and Finnhub allows 60 per minute, so a page can't score on the fly. `flask --app run research-scores` now saves the whole batch ("snapshot"); the pages read it and add live (delayed) prices and news only for what they show. The page states when scores were calculated and warns if the batch is more than a day old.

**What we built**
- `app/services/cache.py`: `put(key, value)` (store something we calculated ourselves) and `peek(key)` (read it back however old it is).
- `app/services/scoring.py`: `score_universe(save=True)`, `save_snapshot()` / `load_snapshot()` (cards stored as plain dicts, without news articles to keep it small), and `explain_opportunity()`: "why identified" sentences built only from the score card (rank among companies you don't hold, strongest categories, top strengths, and the market-coverage topics that name the company). New risk sentence: net income fell 10% or more.
- `app/routes/research.py` (new): `/research/`: companies you **don't hold** with a positive research outlook (≥ 65), highest first, each with live price + time, why it was identified (labeled interpretation), key risks, score + five category meters, and a **concentration check**; plus a filterable table of all 64 (sector, outlook, hide holdings; "You hold" badges). `/research/<ticker>`: full research page.
- **Diversification check** (`concentration_check`): uses `sector_exposure()` from 5D. At or above **25%** of portfolio value in that sector → amber "⚠ Concentration check" warning; below → states the share; none → "you don't hold any {sector} stocks directly" (and only claims "a new sector for your portfolio" when the user holds no funds, because a fund like SPY contains every sector); no holdings → invitation. Funds are always mentioned as possibly hiding more exposure. Facts about the user's portfolio, never advice.
- Templates: `research/index.html`, `research/company.html` (score summary, why / strengths / risks, every category's rules and points like `--explain`, statements table + calculated metrics with formulas on hover, this week's news with sentiment tags, links to the stock chart and market developments), and `research/_macros.html` (outlook badge, category meters, concentration box, live price, disclaimer box, shared by both pages). Disclaimer shown prominently on both. "Research" nav link; styles.

**Problems found in screenshots, and fixes**
- Category names were cut off in the meters ("Industry & market conditio…") → short labels, full name on hover.
- "You don't hold any Healthcare stocks, so this would be a new sector" overclaimed for a user holding SPY → "directly", and the "new sector" claim only without funds.
- On the company page the "why" bullets repeated the strengths listed right below → the company page's "why" keeps rank, strongest areas, and coverage only.
- SLB's net income fell 24.4% but no risk mentioned it → new rule (≥ 10% drop).

**Testing (in-memory database seeded read-only with a copy of the real cache, so no test user touches the real database and no extra API calls are spent)**
- `put`/`peek` round trip; missing batch → None; a 30-hour-old batch flagged stale.
- Concentration levels: heavy (45.8%), some (10%), none, no holdings.
- `/research/` for a user holding AAPL, MSFT, XOM, SPY: 12 opportunities, none held; heavy warning on a Technology company; table 64 rows; filters Energy → 4, hide held → 61, Positive → 14. `/research/SLB`: 5 category tables, statements, metrics, news, concentration; AAPL page marked "You hold"; JPM bank notes; `/research/ZZZZ` → 404; user without holdings → invitation; no saved batch → "not calculated yet"; logged out → login. All older pages still 200. Desktop and 390 px phone screenshots checked.

**Phase 6 is complete:** curated universe, hybrid fundamentals, the Research Confidence Score, and research pages with a diversification check.

---

## 2026-11-24 — Phase 7: Insights page (Section E)

**Before starting:** Logan said "Start phase 7". His account had one holding; the research score batch was refreshed first (it was 5 days old; 278 s because news, prices, and history had all expired). No install.

**What we built**
- `app/services/insights.py` (new): four question builders, each returning an `Answer` (headline from a template filled with calculated numbers, question-specific data, sources with data times, notes). Nothing is written freehand.
  1. **Why is my portfolio up or down today?** Each holding's change and its *contribution* to the portfolio's move (its dollar change ÷ the portfolio's previous value, in percentage points; the contributions add up exactly to the total), the biggest driver and any holding that moved the other way, the S&P 500's move for comparison, and recent headlines for the two biggest movers (facts, explicitly "not claimed to be the cause").
  2. **What are the biggest risks and concentrations?** Sector exposure (from `sector_exposure()`), rule-based flags (sector ≥ 25%, single holding ≥ 20%, fewer than 3 sectors, volatility > 40%, drop deeper than 30%), each holding's 1-year volatility and worst drop, and the risk sentences from the research score batch for holdings in the research list.
  3. **Which holdings are most exposed to interest-rate changes?** The rule comes straight from the topic map's "rates rising" scenario (Real Estate, Utilities, Consumer Discretionary, Technology hurt; Financials helped), plus a measured **past-year sensitivity**: the slope of each day's stock return against that day's change in the 10-year Treasury yield, per +0.10 point, with its correlation. Current 10-year yield and Fed funds range shown as context. Funds and unnamed sectors say so.
  4. **How do two companies compare?** Two dropdowns (the 64 research companies, grouped by sector, so input is validated by construction), side by side: delayed price + time, market value, research score, all 14 metrics with formulas on hover, 1-year return and volatility, statement source. "Side by side, not ranked."
- `app/routes/insights.py` (new): `/insights/`, builds the portfolio summary once for all answers; compare defaults to the first two holdings in the research list.
- `app/templates/insights/index.html` (new), "Insights" nav link, styles.

**Problems and fixes**
- **The Jinja dictionary-method trap, twice more** (first seen in 5B): `ans.data.items` and `row.values` found Python's built-in dict methods instead of our keys → renamed to `holdings` and `cells`, and scanned every template for all dict-method names (`items`, `values`, `keys`, `update`, `copy`, `pop`, …): none left. Lesson: never name a dictionary key after a dict method if a template reads it.
- Wording: "up +$95.86" (double sign), "a relationship (correlation +0.35)" → weak / moderate / strong, "JPM is in sectors" → "in a sector".
- The rate table showed MSFT ("hurt by rising rates") and JPM ("helped") moving the *opposite* way over the past year. Both relationships were weak, so the answer now adds an automatic note: "the past year's moves ran opposite to the sector rule, but the relationship was weak, so the data neither confirms nor contradicts the rule."
- Phone screenshot: the contributions table ran off-screen → tables scroll sideways, company names hidden on narrow screens, arrows kept on one line.

**Testing**
- The sensitivity formula recovers a known answer: a made-up stock built to move exactly −0.30% per +0.10 point gives −0.300% (correlation −1.000) over 259 days.
- Demo portfolio (AAPL, MSFT, JPM, NEE, PLD, XOM, SPY, SHOP.TO): contributions sum to the portfolio's move (+0.811 = +0.811%); SHOP.TO noted as excluded (CAD); Technology 42% and AAPL 30% flagged; NEE/PLD/AAPL/MSFT "hurt", JPM "helped", XOM "no direct rule", SPY "fund"; every holding has a past-year measure; compare NVDA vs AMD (14 measures), same company twice, unknown and junk input handled.
- Page: 4 answers, 4 source lists; empty portfolio → invitations, compare still works; a copy of the real one-holding portfolio renders all four; logged out → login; all other pages 200. Desktop and phone screenshots checked.

---

## 2026-11-29 — Phase 8, Step 0: Rubric audit and module plan

**Before starting:** Logan added `RUBRIC.md`, a summary of the official INFO SYS 201 capstone rubric that overrides CLAUDE.md where they conflict, and asked for an audit against every item, with no code changes until he approved a plan.

**How the audit was done**
- Compared each rubric item with the code itself, not just these notes: every import, route, template, `.gitignore`, `requirements.txt`, and the git history.
- **Simulated the professor's machine:** a throwaway in-memory database, no API keys, and every Yahoo and web call forced to fail. The real database was not touched.
- Checked all 21 commits for secrets before the repository goes public: `.env` and the database were never committed, and no key appears in any change.

**What it found**
- **Met:** three or more connected actions (every page builds on the user's holdings), lasting output (SQLite), and many rules (P/L math, validation, the 25% concentration flag, score bands, sentiment thresholds).
- **Biggest risk: the professor can't run the app yet.** He only guarantees the standard library, pandas, and seaborn, and the app imports nine other modules. There's no sample data, README, or `.env.example`, and the repo is private.
- **Offline simulation:** 11 of 12 pages showed honest "Data unavailable" messages or a 503 page, but **Insights crashed with a 500 error**: `scoring.price_stats()` lets the provider's error escape. A page full of "Data unavailable" also gives a grader nothing to evaluate, so a labeled sample-data mode is needed.
- **Two more failures a grader would hit:** without a `.env` file the app refuses to start (the `SECRET_KEY` check). The time format `%-I` works on Mac and Linux but raises an error on Windows, and that filter is on nearly every page.
- Bootstrap, plotly.js, and the font load from the internet, so without Wi-Fi there's no styling and no charts.
- **Brain Fry reading:** the dashboard shows *how* the portfolio is doing but not *why* (that's on Insights, with no link). News shows up to 40 articles per holding with no summary at the top.
- **Conflicts the rubric settles:** `pip freeze` → list only direct dependencies; pytest → the standard library's `unittest`; private → public repo; demo-account command → one-click sample portfolio.

**Decisions (Logan)**
- Replace six modules with standard-library code: python-dotenv, requests, Flask-SQLAlchemy, Flask-Login, Flask-WTF/WTForms, email-validator.
- Ask the professor in class on Tuesday, December 1, to approve Flask (required) plus yfinance and vaderSentiment (optional: the app will fall back to sample data). If vaderSentiment is denied, bundle its MIT-licensed code with the license.
- Use `unittest`, not pytest. Add a one-click "Load sample portfolio" button.

**What we wrote**
- `MODULES.md`: every third-party module, what it does here, why the standard library can't replace it, what installs with it, and what happens if it isn't approved.
- `CLAUDE.md`: rubric-override note, the requirements rule, a tech-stack note, and the status section rewritten as the 10-step rubric plan.

**Lesson:** testing under the grader's conditions (no keys, no internet, empty database) found problems that weeks of testing on the developer's Mac never showed, because the Mac's cache always had data to fall back on.

---

## 2026-11-29 — Phase 8, Step 1: Automated tests + four fixes for offline use, Windows, and a missing .env

**Before starting:** Logan said "Yes start step 1". No install: `unittest` is part of Python's standard library (chosen over pytest so the professor needs nothing extra).

**What we built**
- `tests/`: **35 automated tests** run with `python -m unittest`. Every test starts clean: an in-memory database (the real one is never touched), a temporary instance folder, no API keys, and **the internet blocked** (Python's sockets plus yfinance's entry point, since yfinance reaches Yahoo through a C library that bypasses Python's sockets). When a test needs market data it puts known numbers into the cache first, which is where the app looks before calling a provider. So the results are the same on any computer, online or offline.
  - `tests/__init__.py`: the shared setup (`AppTestCase`, `TestConfig`, `seed_quote`, `register_and_login`).
  - `tests/test_rules.py` (18 tests), each compared with an answer worked out by hand in a comment: portfolio math (normal portfolio; unknown symbol + Canadian-dollar stock left out of totals; provider down with nothing saved), sector exposure with a fund, the 25% concentration edges, the score's band edges, weighted average, missing category left out (66, where counting it as zero would give 52.5), too few categories, outlook cutoffs, four sentiment labels with their reason words, and the cache's fresh / stale / no-copy rules.
  - `tests/test_app.py` (17 tests) drive the whole app through Flask's test client (a pretend browser): registration rules, duplicate username, wrong password, login required; adding a holding, 7 invalid inputs, unknown symbol, duplicate, provider unreachable (saved with a warning), and one user can't see, edit, or delete another's holdings; **every page with no internet** in two situations (nothing saved; prices saved but no history or news); starting with no `SECRET_KEY`; the market-time format; and a scan for date codes that break on Windows.
- `app/__init__.py`: `create_app(config, instance_path=None)` so tests use a temporary folder.
- `app/services/scoring.py`: the overall-score rule moved into its own function, `overall_score(categories)`, so it can be tested directly. Same formula, same results.

**Tests first, then fixes.** The first run against the unchanged code: 25 passed, 10 failed, and every failure was a real problem from the audit:
1. **Insights crashed offline**: `price_stats()` let the provider's error escape. It now returns `None` (logged), and the page shows "Data unavailable".
2. Fixing that uncovered **a second crash**: `_closes_by_date()` (the 10-year Treasury yield history for the rates question). It only happens when a holding has a saved price but no history, a case the audit's simulation hadn't covered; the second test scenario caught it. It now returns an empty result.
3. **No `.env` → the app refused to start.** The app now creates a random key once with `secrets.token_hex(32)` (64 characters from the operating system's secure random generator), saves it in `instance/secret_key` (git-ignored, readable only by the user), and reuses it so logins survive restarts. A key in `.env` still takes priority.
4. **Windows**: the time format `%-I` (hour without a leading zero) raises an error on Windows. The hour is now computed in Python (`hour % 12 or 12`), giving the same "4:00 PM ET" everywhere.

**Problems and fixes**
- The Windows check flagged its own explanatory comment ("The `%-I` shortcut…"). It now ignores Python comments.

**Testing**
- `python -m unittest`: **35 tests, all pass** in about 3.3 seconds, with the internet blocked.
- **Regression on real data** (a copy of the real database, internet blocked, copy deleted afterwards): all 64 research scores recalculated **identical** to the saved Nov 24 batch, confirming the `overall_score` move changed nothing. Portfolio, stock, News, Markets, Developments, Research, and Insights pages all returned 200 with a realistic six-stock portfolio; times read like "Nov 24, 4:03 PM ET".
- The real `instance/` folder was unchanged after every run.
- Limitation: there's no Windows computer here, so the Windows fix is checked by the format test and the source scan, not by running on Windows. The clean-install test in Step 6 should include Windows if possible.

---

## 2026-11-30 — Phase 8, Step 2: Bundled sample data (a snapshot of real data) and DATA_MODE

**Before starting:** Logan committed Steps 0 and 1 (68f73f3, dc16118) and said "start step 2 please". No install.

**What we built**
- `data/sample/portfolio.csv`: a hypothetical investor with 7 holdings (AAPL, MSFT, SPY, JPM, JNJ, XOM, NEE). The share counts were chosen for the demo (Apple about 25% and Technology about 40% of the value, so the risk rules have something to flag). **Each purchase price is the stock's actual closing price on its purchase date** from Yahoo Finance, not dividend-adjusted (adjusted prices differed by 1–3%), so no number is invented. Notes at the top of the file say so.
- `app/services/sample_data.py`: reads `data/sample/snapshot.json` (`lookup`, `info`), reads the sample portfolio (`load_portfolio`), lists every page a visitor can open (`page_urls`), and builds a new snapshot (`export`).
- `app/services/cache.py`: when a provider fails and this computer has no saved copy, the snapshot's copy is used **as a last resort**, marked `sample=True` and `stale=True` with its real fetch time. The saved research-score batch (`peek`) does the same. New `stored_keys()`.
- `config.py`: `DATA_MODE` = `auto` (default: live, sample data only as a last resort) · `sample` (snapshot first, for a demo without Wi-Fi) · `live` (never the snapshot).
- `app/cli.py`: **`flask --app run export-sample`**.
- `tests/__init__.py`: the older tests now run without the snapshot, so "no data" still means none. `tests/test_sample_data.py`: 15 new tests.

**Design decisions**
- **The export visits the pages instead of following a hand-written list of data items.** It builds a temporary MarketMind with an empty in-memory database and `DATA_MODE=live`, calculates the research scores, logs in as a temporary sample investor, adds the sample portfolio, opens every page and chart range, and saves exactly what was fetched. A list could silently fall out of date when a page changes. Because the database starts empty, every entry was fetched in that run, the new snapshot can never quietly contain the old one, and the real database is never touched.
- **In sample mode, items missing from the snapshot go the normal way** (local cache, then provider) instead of raising a new kind of error. Three places in the code catch only the news or FRED error types, so a new error type would have crashed them.
- News for companies outside the sample portfolio is cut to the 8 articles a research page shows (smaller file, less republished text). The holdings keep all of theirs.
- The file is valid JSON with one item per line, so a single item can be found with a text search, and the description ("NOT live", sources, dates) sits at the top.

**Result of the first export:** 350 items, 4.5 MB, in 187 seconds: 65 quotes, 130 price histories (every chart range for the 7 holdings, 1 year for all 64 research companies, the index chart ranges, and the 10-year yield), 66 news lists, statements for 64 companies, 17 market instruments, 7 FRED series, and the research-score batch. All of it was fetched within 3 minutes on Nov 30 (10:30–10:33 AM ET), and every page opened without errors.

**Testing**
- `python -m unittest`: **50 tests, all pass** in about 8 seconds.
- The fallback rules, using a small fake snapshot: live data wins when the provider works; the sample is used when it fails and nothing is saved (keeping its real date, never "now"); this computer's own saved copy comes before the sample; nothing anywhere raises the provider's error; sample mode serves the sample first and still fetches what it lacks; live mode never uses it; the saved score batch falls back to it.
- **Coverage:** with the internet blocked and no keys, the sample investor opens all 120 pages and chart addresses in sample mode and again with default settings. Every one loads, every chart has points, and zero items are missing. **Checking the check:** deleting one chart range from the snapshot made this test fail and name the exact address (`/stocks/AAPL/history.json?range=1D returned 503`).
- The snapshot contains none of the `.env` keys (compared with the real values on this Mac) and no `apikey=` / `token=` text.
- The real database was unchanged (last modified Nov 24).

**Notes**
- Until Step 3 adds the labels, sample prices appear under the dashboard's amber note "Provider unreachable: showing the last cached prices", with their real times. That's honest, but it doesn't yet say "Sample data".
- This snapshot was taken during trading hours, so "today's change" and the 1-day chart cover only the first hour. **Re-run `export-sample` after 4 PM ET on a weekday close to submission.** Each export fetches all 64 companies' statements fresh (about 116 of FMP's 250 free daily calls in Phase 6A's equivalent run), so don't run it twice in one day.

---

## 2026-11-30 — Phase 8, Step 3a: "Sample data" labels and the "Load sample portfolio" button

**Before starting:** Logan confirmed the Step 2 tests passed, committed it (392d760), and said "please start step 3". Step 3 was split to keep each step around 4–5 files: **3a** labels + button (this entry), **3b** making yfinance optional.

**What we built**
- **A site-wide "Sample data" banner.** When the cache hands out bundled sample data, it records that in `g` (Flask's per-request scratch space). A *context processor* in `routes/main.py` (a function Flask runs just before drawing any page, to add values the templates can use) then gives `base.html` the snapshot's date. Every page that shows any sample data gets an amber banner at the top: **"Sample data · Snapshot from Nov 30, 2026, not live."** It also gives the reason: sample-data mode is on, or a provider couldn't be reached or has no key on this computer. Pages without sample data (Home, the add form, or pages with only live or locally saved data) get no banner.
- **`stale` and `sample` now mean different things** (`cache.py`): `stale=True` only when a provider was tried and failed. In `DATA_MODE=sample` no provider is asked, so the six pages' "Provider unreachable" notes no longer appear there (they would have been false). The banner carries the label instead. This avoided editing six templates.
- **"(market open at that time)"** on the dashboard and stock page whenever the data is saved rather than fresh. The snapshot was taken while the market was open, and plain "(market open)" read as if it were open now.
- **"Load sample portfolio"** (`POST /portfolio/load-sample`), shown on an empty dashboard next to "Add your first holding", with a sentence saying what it adds. It adds the 7 holdings from `data/sample/portfolio.csv` (labeled "Sample portfolio" in each row's notes), **never overwrites a stock the user already holds**, and on a second click says nothing was added. It is POST-only with a CSRF token, like delete, so a link or image tag can't trigger it.

**Problems and fixes**
- A test expected the apostrophe in "couldn't" to be escaped as `&#39;`. Jinja only escapes *variables* (like flash messages), not text written directly into a template. The test was corrected; the page was right.

**Testing**
- `python -m unittest`: **59 tests, all pass** (about 15 seconds).
- New tests:
  - The banner appears offline with default settings (with its reason, and "Provider unreachable" is true there).
  - In sample mode: banner present, no "Provider unreachable", and "at that time" on the dashboard and stock page.
  - **Every HTML page that shows data is labeled** (all of `page_urls` except Home and the add form).
  - No banner when this computer has its own fresh prices.
  - Load button: shown on an empty portfolio; loads 7 holdings with the CSV's exact prices, dates, and "Sample portfolio" notes; keeps the user's own AAPL (3 shares at $100) and adds the other 6; a second click adds nothing; needs a login, refuses GET (405), and refuses a POST without a CSRF token (400).
- Headless-Chrome screenshots of the empty dashboard, the loaded sample portfolio in sample mode, and the AAPL page: banner, button, explanation, and "at that time" all render as intended.
- The real database was unchanged.

---

## 2026-11-30 — Phase 8, Step 3b: yfinance is optional (Step 3 complete)

**Before starting:** Logan committed 3a (b6447f1) and said "please start step 3b". No install.

**Why:** the professor may approve Flask but not yfinance, which would mean "import yfinance" fails on his computer. Before this step that one missing module would have stopped the whole app from starting.

**What we built**
- `app/services/market_data.py` and `app/services/research_data.py`: `import yfinance` is wrapped in `try/except ImportError`; when it fails, `yf = None`. Every Yahoo call first checks this and raises the module's normal error ("yfinance is not installed, so live Yahoo Finance data is unavailable"). The existing fallbacks then take over: this computer's saved copy, else the bundled sample data with its label. Both call sites were already inside `try` blocks, so without this the fallback would technically have worked, but the reason would have read `'NoneType' object has no attribute 'Ticker'`.
- `tests/__init__.py`: the tests block yfinance only if it's installed (`importlib.util.find_spec` checks without importing), so the test suite also runs without it.
- `MODULES.md`: the yfinance fallback is now described as done and tested; the table no longer implies vaderSentiment already has a fallback (it would be bundled if needed); and an honest note: until `requests` is replaced in Step 5a, the app still imports it, and today it arrives as part of yfinance.

**Testing**
- `python -m unittest`: **62 tests, all pass** (about 21 seconds).
- **A separate Python process where `import yfinance` really fails** (`sys.modules["yfinance"] = None`): the app starts, loads the sample portfolio, and 9 pages (dashboard, stock page and chart data, News, Markets, Developments, Research list and a company page, Insights) all return 200. A test inside the normal process can't prove this, because yfinance is already loaded there.
- With yfinance switched off: the reason recorded for a quote and for Yahoo statements says "yfinance is not installed"; AAPL (in the sample data) is verified when added; TSLA (not in it) is saved with the "Could not verify" warning.
- Live check after the change (one Yahoo quote + one history call, in-memory database): AAPL $355.89 from a few minutes earlier, 21 days of history, not marked as sample. The live path still works.

**Step 3 complete:** sample data is labeled everywhere it appears, one click loads the sample portfolio, and the app runs without yfinance.

---

## 2026-11-30 — Phase 8, Step 4a: Works without Wi-Fi (Bootstrap, plotly.js, and the font bundled)

**Before starting:** Logan committed Step 3b (65a9ef9) and said "please start step 4". Step 4 was split: **4a** offline assets (this entry), **4b** `.env.example` and 404/500 pages.

**Why:** pages loaded Bootstrap from jsDelivr, plotly.js from cdn.plot.ly, and the Inter font from Google Fonts. With no internet a page lost its styling and every chart, which is exactly what could happen in a demo with bad Wi-Fi or on the professor's computer. Loading Google Fonts also sent every visitor's browser to Google.

**What we built**
- `app/static/vendor/`: Bootstrap 5.3.3 (CSS + JS), plotly.js 3.0.1, and the Inter font (latin characters, one 48 KB variable-weight file) with its license (`inter-LICENSE.txt`, SIL Open Font License, which must travel with the font). 4.8 MB in total.
- **Each download was checked before it went into the project:** Bootstrap's two files match the integrity hashes already in our layout (checked against Bootstrap's official files in Phase 1B); plotly.js from cdn.plot.ly is byte-for-byte identical to the copy in the npm package `plotly.js-dist-min@3.0.1`; all three keep their MIT license headers; none fetches anything from the internet at runtime. Inter comes from the npm package `@fontsource-variable/inter@5.2.8` (Sept 2025).
- `base.html`: Google Fonts removed; Bootstrap from `static/vendor/`. The `integrity` attributes were dropped: they protect against a tampered CDN copy, and someone who could change a file inside our own app could change the template too. The tests' fingerprint check covers the files instead.
- `style.css`: an `@font-face` rule (it tells the browser where to load a font from) for "Inter", so the page and the charts, which ask for Inter by name, keep exactly the same look.
- `dashboard.html`, `stocks/detail.html`, `market/index.html`: plotly.js from `static/vendor/`.
- `MODULES.md`: a table of the four bundled files with version, license, source, and how each was checked.

**Testing**
- `python -m unittest`: **65 tests, all pass.**
- New tests: nine rendered pages contain no `<script>`/`<link>` pointing at another website, and `style.css` loads no fonts or images from elsewhere; each bundled file is served; each file's **SHA-256 fingerprint** matches the verified download, and the font license is present. **Checking the check:** the pattern finds all 5 outside files in the previous `base.html` (3 Google Fonts lines, 2 Bootstrap lines), catches the `//site.com/file.js` shorthand, and ignores ordinary article links.
- **Offline screenshots** (headless Chrome forced through a dead proxy, so any internet request fails): the sample dashboard (styling, Inter, allocation bar chart) and the MSFT stock page (1-month price chart) rendered completely.

**Problem found by Logan's test run, and the fix**
- Logan reported that the test run "did not finish with OK". His captured output did end with `Ran 65 tests … OK`, but it was **1,190 lines long**: almost all expected warnings ("Fetch failed for quote:AAPL … using the bundled sample data"), because the tests deliberately make providers fail hundreds of times. A wall of "Fetch failed" lines looks like failure, and would to the professor too.
- Fixes in the shared test setup (`tests/__init__.py`): `logging.disable(logging.WARNING)` hides those expected warnings (errors and test failures still show), and a new `close_database()` cleanup closes each test's in-memory database. That removed the remaining `ResourceWarning: unclosed database` lines, which Python 3.13 prints when a database connection is left open.
- The output is now one dot per test followed by `Ran 65 tests` and `OK`.

---

## 2026-11-30 — Phase 8, Step 4b: `.env.example` and friendly error pages (Step 4 complete)

**Before starting:** Logan confirmed the 4a test run, committed it (d3393ff), and said "please start step 4b". No install.

**What we built**
- **`.env.example`**: every setting the app reads, all empty, with what each is for, where to get each free key, and copy commands for Mac and Windows. It says plainly that a `.env` is optional: without one, MarketMind makes its own secret key and uses the labeled sample data. An empty line counts as "not set" (already true: every key is checked with `if not key`). `DATABASE_URL` is documented but commented out, because an *empty* value would break the database setting. Git tracks the file; only the exact name `.env` is ignored.
- **Friendly error pages**: one template (`templates/error.html`) inside the normal site layout, filled in by four site-wide handlers in `routes/main.py` (`app_errorhandler` applies them to every page, not just one blueprint's). Before, Flask showed a plain, unstyled page.
  - **400**: "This request couldn't be processed… the page may have expired. Go back, reload, and try again." This also catches a form sent without a valid CSRF token.
  - **404**: "Page not found… doesn't exist on MarketMind or isn't available to your account." The wording is the same for another user's holding, so it doesn't reveal that the holding exists.
  - **405**: "That address can't be opened directly", e.g. typing `/logout` into the address bar.
  - **500**: "Something went wrong on our side… the details were recorded in the server's log." The visitor never sees technical details. The handler first undoes any half-finished database step (`db.session.rollback()`) so the page itself can load.
  - Logged-in visitors get "Go to your portfolio"; everyone gets "Home".

**Testing**
- `python -m unittest`: **72 tests, all pass** (output: dots, then OK).
- `.env.example`: lists every setting `config.py` reads (found automatically in the code), the four secrets are empty, and none of the real `.env` values appear in it. **Copied unchanged into a config**: the app starts, generates its secret key, and the Markets page reports "FRED_API_KEY is not set in .env" instead of crashing.
- Error pages: unknown address → 404; another user's holding → 404 with "Go to your portfolio"; `GET /logout` → 405; form without a CSRF token → 400 "may have expired"; a page that crashes on purpose → 500 "Something went wrong", with neither the error text nor "Traceback" on the page, while the test confirms the error *is* in the server's log. Each is inside the site layout.
- **Checking the checks:** with the four handlers switched off (Flask's plain pages back), all 5 error-page tests fail.
- Screenshot of the 404 page as a logged-in visitor: site layout, message, "Go to your portfolio" and "Home" buttons.

**Step 4 complete:** the app works without Wi-Fi, a new user can see every setting in `.env.example`, and errors show friendly pages.
