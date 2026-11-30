"""
app/services/sample_data.py — the bundled sample data in data/sample/.

Why it exists
-------------
Someone who downloads MarketMind (for example, to grade it) has no API keys
and may have no internet connection. Instead of pages full of "Data
unavailable", the app can use data/sample/snapshot.json: a saved copy of
REAL provider data (delayed quotes, price history, news, company
statements, economic indicators) plus a batch of research scores calculated
from it. `flask --app run export-sample` makes it on a computer that has
the keys. Nothing in it is made up, every entry keeps the time it was really
fetched, and the pages label it as sample data.

data/sample/portfolio.csv is the sample investor's holdings (see its notes).

How the cache uses it (cache.py)
--------------------------------
DATA_MODE=auto    (default) live providers first. If a provider fails (no key,
                  no internet, rate limit) and this computer has no saved copy,
                  the snapshot's copy is used.
DATA_MODE=sample  the snapshot first, for every item it holds; anything else
                  goes the normal way. For a demo that must look the same
                  with or without Wi-Fi.
DATA_MODE=live    never use the snapshot (export-sample uses this, so a new
                  snapshot can't quietly contain the old one).
A value served from the snapshot comes back with sample=True so the page can
label it.
"""
import csv
import functools
import json
import logging
import os
import secrets
import tempfile
import threading
import time
from datetime import date, datetime, timezone
from typing import Any, Optional

from flask import current_app, has_app_context

log = logging.getLogger(__name__)

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE_DIR = os.path.join(PROJECT_DIR, "data", "sample")
SNAPSHOT_PATH = os.path.join(SAMPLE_DIR, "snapshot.json")
PORTFOLIO_PATH = os.path.join(SAMPLE_DIR, "portfolio.csv")

# A research page shows a company's 8 most recent articles. For companies
# outside the sample portfolio the snapshot keeps only those 8 (a smaller
# file, and less republished news text); sample holdings keep all of theirs.
NEWS_KEPT_OUTSIDE_PORTFOLIO = 8

EMPTY = {"meta": None, "entries": {}}
_snapshot: Optional[dict] = None  # loaded from the file the first time it's needed
_lock = threading.Lock()

# Keys a page asked for that the snapshot doesn't hold. The tests check this
# is empty, which proves the snapshot covers every page.
misses: set = set()


# ---------------------------------------------------------------------------
# Reading the snapshot
# ---------------------------------------------------------------------------
def _mode() -> str:
    if not has_app_context():
        return "auto"
    return (current_app.config.get("DATA_MODE") or "auto").lower()


def preferred() -> bool:
    """True when DATA_MODE=sample: the snapshot is used before anything else."""
    return _mode() == "sample"


def _load() -> dict:
    global _snapshot
    with _lock:
        if _snapshot is None:
            try:
                with open(SNAPSHOT_PATH, encoding="utf-8") as f:
                    _snapshot = json.load(f)
            except FileNotFoundError:
                _snapshot = EMPTY
            except (OSError, ValueError) as exc:  # unreadable or not valid JSON
                log.warning("Sample data could not be read (%s); continuing without it.", exc)
                _snapshot = EMPTY
        return _snapshot


def lookup(key: str) -> Optional[tuple[Any, datetime]]:
    """(value, time it was fetched) from the snapshot, or None if it isn't there."""
    if _mode() == "live":
        return None
    entry = _load()["entries"].get(key)
    if entry is None:
        misses.add(key)
        return None
    return entry["value"], datetime.fromisoformat(entry["fetched_at"])


def info() -> Optional[dict]:
    """The snapshot's description (meta), with created_at as a datetime; None if there's no snapshot."""
    meta = _load().get("meta")
    if not meta:
        return None
    return {**meta, "created_at": datetime.fromisoformat(meta["created_at"])}


def load_portfolio(path: str = PORTFOLIO_PATH) -> list[dict]:
    """The sample investor's holdings from data/sample/portfolio.csv (lines starting with # are notes)."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if line.strip() and not line.startswith("#")]
    return [
        {
            "ticker": row["ticker"].strip().upper(),
            "shares": float(row["shares"]),
            "avg_price": float(row["avg_price"]),
            "purchase_date": date.fromisoformat(row["purchase_date"]) if row.get("purchase_date") else None,
            "notes": (row.get("notes") or "").strip() or None,
        }
        for row in csv.DictReader(lines)
    ]


def page_urls(portfolio: list[str], universe: list[str]) -> list[str]:
    """Every page (and chart-data address) a visitor can open with the sample
    portfolio. export-sample visits all of them; the tests visit them again
    with the internet blocked to prove the snapshot covers each one."""
    from app.services.market_data import HISTORY_RANGES
    from app.services.market_overview import PERFORMANCE_RANGES

    urls = ["/", "/portfolio/", "/portfolio/add", "/news/", "/market/", "/market/developments",
            "/research/", "/insights/", f"/insights/?a={universe[0]}&b={universe[1]}"]
    urls += [f"/market/performance.json?range={r}" for r in PERFORMANCE_RANGES]
    for t in portfolio:
        urls.append(f"/stocks/{t}")
        urls += [f"/stocks/{t}/history.json?range={r}" for r in HISTORY_RANGES]
    urls += [f"/research/{t}" for t in universe]
    return urls


# ---------------------------------------------------------------------------
# Making a new snapshot: flask --app run export-sample
# ---------------------------------------------------------------------------
def export(echo=print, news_pause: float = 1.1) -> dict:
    """
    1. Build a temporary MarketMind with an EMPTY in-memory database
       (the real database is never touched) and DATA_MODE=live.
    2. Calculate the research scores for all companies (this fetches their
       quotes, statements, 1-year history, and news).
    3. Log in as a temporary sample investor, add the sample portfolio, and
       open every page, so whatever the pages need gets fetched too.
    4. Save everything the temporary database now holds to snapshot.json.
    Because the database started empty, every entry was fetched in this run.
    """
    from app import create_app
    from app.services import cache, scoring
    from app.services import research_data as rd
    from config import Config

    class ExportConfig(Config):
        SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
        WTF_CSRF_ENABLED = False  # the in-process browser below doesn't carry CSRF tokens
        DATA_MODE = "live"

    portfolio = load_portfolio()
    tickers = [h["ticker"] for h in portfolio]
    universe = [c.ticker for c in rd.load_universe()]
    started = time.time()

    with tempfile.TemporaryDirectory() as instance_dir:
        app = create_app(ExportConfig, instance_path=instance_dir)
        for name in ("FINNHUB_API_KEY", "FRED_API_KEY", "FMP_API_KEY"):
            if not app.config.get(name):
                echo(f"Warning: {name} is not set, so that provider's data will be missing from the snapshot.")
        cache.clear_memory()
        with app.app_context():
            echo(f"1/3 Research scores for {len(universe)} companies (several minutes when nothing is cached)...")
            scoring.score_universe(news_pause=news_pause, save=True)

            echo("2/3 Opening every page as the sample investor...")
            client = app.test_client()
            password = secrets.token_urlsafe(16)
            client.post("/register", data={"username": "sample_investor", "email": "sample@example.com",
                                           "password": password, "confirm_password": password})
            client.post("/login", data={"username": "sample_investor", "password": password})
            for h in portfolio:
                client.post("/portfolio/add", data={
                    "ticker": h["ticker"], "shares": h["shares"], "avg_price": h["avg_price"],
                    "purchase_date": h["purchase_date"].isoformat() if h["purchase_date"] else "",
                    "notes": h["notes"] or ""})
            failed_pages = []
            for url in page_urls(tickers, universe):
                status = client.get(url).status_code
                if status != 200:
                    failed_pages.append(f"{url} ({status})")

            echo("3/3 Saving...")
            entries = {}
            for key in cache.stored_keys():
                result = cache.peek(key)
                value = result.value
                parts = key.split(":")
                if parts[0] == "news" and parts[1] not in tickers and parts[1] != "market" and value:
                    value = value[:NEWS_KEPT_OUTSIDE_PORTFOLIO]
                entries[key] = {"fetched_at": result.fetched_at.isoformat(), "value": value}
        cache.clear_memory()

    if not entries:
        raise RuntimeError("Nothing was fetched, so the existing snapshot was kept. Check the internet connection.")
    times = sorted(e["fetched_at"] for e in entries.values())
    counts = {}
    for key in entries:
        counts[key.split(":")[0]] = counts.get(key.split(":")[0], 0) + 1
    meta = {
        "about": ("Sample data for MarketMind: a saved copy of real data from the providers below, for running "
                  "the app without API keys or an internet connection. It is NOT live. Each entry keeps the time "
                  "it was fetched (fetched_at, UTC)."),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fetched_between": [times[0], times[-1]],
        "made_by": "flask --app run export-sample",
        "portfolio": tickers,
        "counts": dict(sorted(counts.items())),
        "news_note": (f"News for companies outside the sample portfolio is limited to the "
                      f"{NEWS_KEPT_OUTSIDE_PORTFOLIO} most recent articles, which is what the research pages show."),
        "sources": [
            "Yahoo Finance (via yfinance): delayed quotes, price history, some company statements",
            "Finnhub: company and market news (headlines, publishers, provider summaries, links)",
            "FRED, Federal Reserve Bank of St. Louis: U.S. economic indicators",
            "Financial Modeling Prep: company statements",
            "MarketMind: research scores calculated from the data above",
        ],
    }
    _write(SNAPSHOT_PATH, meta, entries)
    global _snapshot
    _snapshot = None  # re-read the new file next time
    return {"entries": len(entries), "counts": meta["counts"], "failed_pages": failed_pages,
            "seconds": round(time.time() - started), "size_kb": os.path.getsize(SNAPSHOT_PATH) // 1024,
            "fetched_between": meta["fetched_between"]}


def _write(path: str, meta: dict, entries: dict) -> None:
    """Valid JSON with one entry per line, so a single item can be found with a
    text search. Written to a temporary file first, then swapped in, so a failed
    export never leaves a half-written snapshot."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    dump = functools.partial(json.dumps, ensure_ascii=False, separators=(",", ":"))
    lines = [f"{json.dumps(key)}: {dump(entries[key])}" for key in sorted(entries)]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write('{"meta": ' + json.dumps(meta, ensure_ascii=False, indent=1) + ',\n"entries": {\n')
        f.write(",\n".join(lines))
        f.write("\n}}\n")
    with open(tmp, encoding="utf-8") as f:
        json.load(f)  # refuse to replace the old file with something unreadable
    os.replace(tmp, path)
