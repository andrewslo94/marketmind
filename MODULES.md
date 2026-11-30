# Third-party modules used by MarketMind

The course guarantees the Python standard library, pandas, and seaborn. This file lists every other module MarketMind uses, what it does, why the standard library can't do the job, and what happens if it isn't approved.

**Status (2026-11-30):** approval for the three modules below is being requested in class on Tuesday, December 1, 2026. yfinance is already optional. The six modules under "Being removed" are still in the code today. They are being replaced with standard-library code, and this file is updated as each one goes.

## Summary

| Group | Modules | Needed to run the app? |
|---|---|---|
| Required | **Flask** | Yes |
| Optional (live data) | **yfinance**, **vaderSentiment** | No. Without yfinance the app uses bundled, clearly labeled sample data (done and tested); vaderSentiment can be bundled into the project instead of installed (if needed) |
| Already guaranteed | pandas, the standard library | — |
| Being removed | python-dotenv, requests, Flask-SQLAlchemy, Flask-Login, Flask-WTF + WTForms, email-validator | No, after the replacement |
| Not Python modules | Bootstrap, plotly.js, the Inter font (used by the browser) | Bundled in `app/static/vendor/`, nothing to install |

Tests use the standard library's `unittest`, so no test framework needs installing either.

---

## Required

### Flask 3.1 — web framework (BSD-3-Clause license)
- **What it does here:** serves every page (URL routing, Jinja page templates), keeps the login session in a signed cookie, hashes passwords (Werkzeug's scrypt), and runs maintenance commands such as `flask --app run research-scores` (click).
- **Why no standard-library alternative:** `http.server` and `wsgiref` can answer web requests, but they have no URL routing, page templates, signed session cookies, or form handling. Rebuilding those would mean writing most of a web framework, including security-sensitive parts.
- **Installs automatically with it:** Werkzeug, Jinja2, click, itsdangerous, MarkupSafe, blinker (all from the same Pallets project).
- **If not approved:** the web pages can't run. All calculations, scoring, and validation live in plain-Python files in `app/services/`, separate from the web layer, so a command-line front end could reuse them. That would be a much smaller product.

## Optional — live data

### yfinance 1.8 — delayed prices, price history, company statements (Apache-2.0)
- **What it does here:** delayed stock, index, and commodity quotes; price history for the charts; company statements for the companies the free Financial Modeling Prep plan doesn't cover.
- **Why no standard-library alternative:** Yahoo Finance has no official public API. Its endpoints need a cookie handshake and change without notice. yfinance is the maintained open-source library that handles this. Calling the endpoints directly with `urllib` would break whenever Yahoo changes them.
- **Installs automatically with it:** requests, curl_cffi, lxml, beautifulsoup4, peewee, protobuf, websockets, platformdirs, pytz (and numpy, which pandas already needs).
- **If not installed:** prices, charts, and the statements Yahoo would supply come from the bundled snapshot of real past data, and every such page is labeled "Sample data · Snapshot from &lt;date&gt;, not live". A stock outside the sample data can still be added to a portfolio, with a "could not verify" warning. The automated tests check this by starting the app in a Python process where yfinance can't be imported and opening every page.
- **Note:** until `requests` is replaced (see "Being removed"), MarketMind's own code still imports it. Today `requests` is installed along with yfinance, so without yfinance it has to be installed on its own until then.

### vaderSentiment 3.3.2 — sentiment word list (MIT)
- **What it does here:** the published VADER word list (about 7,500 words with sentiment scores from Hutto & Gilbert, 2014) and its rules for negation ("not good") and intensifiers ("very good"). MarketMind adds about 170 finance terms on top (`app/services/sentiment.py`) and shows which words produced each label.
- **Why no standard-library alternative:** the standard library has no sentiment tools. Writing our own scores for thousands of words would mean inventing them, while VADER's come from a published study.
- **Installs automatically with it:** nothing new (it declares `requests`, which yfinance also uses).
- **If not approved:** its MIT license allows including its code in the project with the license notice. It would be bundled in the repository, so nothing needs installing.

## Already guaranteed by the course
- **pandas:** price-history tables. MarketMind won't require a specific pandas version, so your installed copy is used. Compatibility is checked in the clean-install test.
- **Standard library:** `sqlite3`, `urllib.request`, `json`, `csv`, `datetime`, `zoneinfo`, `secrets`, `re`, `statistics`, `unittest`, and others.

## Being removed (replaced with standard-library code)

| Module | Used for | Replacement | Status |
|---|---|---|---|
| python-dotenv | Reading the `.env` settings file | A short reader in `config.py` | Planned |
| requests | Finnhub, FRED, and FMP web calls | `urllib.request` | Planned |
| Flask-SQLAlchemy (+ SQLAlchemy) | Users, holdings, and cache tables | `sqlite3` with plain SQL | Planned |
| Flask-Login | Remembering who is logged in | Flask's built-in `session` | Planned |
| Flask-WTF + WTForms | Forms, validation, CSRF protection | Validation functions in a plain-Python service file + a CSRF token from `secrets` | Planned |
| email-validator | Checking email format | A regular expression | Planned |

`requests` is still installed if yfinance is (yfinance depends on it), but MarketMind's own code won't import it.

## Not Python modules
These files are used by the browser, not by Python, and are bundled in `app/static/vendor/`. Every file a page loads therefore comes from MarketMind itself, so styling and charts work without an internet connection, and no visitor's browser contacts a third-party site. No Python plotly package is used.

| File | What it is | License | Where it came from and how it was checked |
|---|---|---|---|
| `bootstrap.min.css`, `bootstrap.bundle.min.js` | Bootstrap 5.3.3: page styling, mobile menu | MIT (header in each file) | jsDelivr; both match Bootstrap's published integrity hashes (SHA-384) |
| `plotly-3.0.1.min.js` | plotly.js 3.0.1: interactive charts | MIT (header in the file) | cdn.plot.ly; byte-for-byte identical to the copy in the npm package `plotly.js-dist-min@3.0.1` |
| `inter-latin-wght-normal.woff2` | Inter font (latin characters, weights 100–900) | SIL Open Font License 1.1 (`inter-LICENSE.txt`) | npm package `@fontsource-variable/inter@5.2.8` |

The automated tests record each file's SHA-256 fingerprint and fail if a file changes, and they fail if any page refers to a script, stylesheet, or font on another website.

## Python version
Developed on Python 3.13. The oldest supported version will be confirmed during the clean-install test and stated in the README.
