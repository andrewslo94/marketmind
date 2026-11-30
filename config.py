"""
config.py — central settings for MarketMind.

Reads secrets from the .env file (via python-dotenv) so that nothing
sensitive is ever hardcoded in the source code.
"""
import os

from dotenv import load_dotenv

# Absolute path of the folder this file lives in (the project root).
BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load key=value pairs from .env into environment variables.
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Default settings. Later phases add API-key settings here."""

    # Used by Flask to sign session cookies (logins). Must stay secret.
    SECRET_KEY = os.environ.get("SECRET_KEY")

    # --- Database ---
    # SQLAlchemy connects using a "database URL". For SQLite that is just a
    # file path. Default: instance/marketmind.db inside the project.
    # Switching to PostgreSQL later is a one-line change in .env, e.g.
    #   DATABASE_URL=postgresql://user:password@host/dbname
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "sqlite:///" + os.path.join(BASE_DIR, "instance", "marketmind.db"),
    )

    # Turns off a legacy change-tracking feature that uses extra memory.
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # --- External API keys (each loaded from .env; None if not set) ---
    # Finnhub: company + market news. Free tier, personal use, 60 calls/min.
    FINNHUB_API_KEY = os.environ.get("FINNHUB_API_KEY")
    # FRED (St. Louis Fed): U.S. economic indicators. Free key, 120 calls/min.
    FRED_API_KEY = os.environ.get("FRED_API_KEY")
    # Financial Modeling Prep: company statements. Free plan: 250 calls/day,
    # fixed list of covered symbols (others fall back to Yahoo statements).
    FMP_API_KEY = os.environ.get("FMP_API_KEY")

    # --- Sample data (data/sample/, see app/services/sample_data.py) ---
    # auto:   live data; the bundled sample data fills in when a provider fails
    #         (no key, no internet) and nothing is saved on this computer.
    # sample: the bundled sample data first, e.g. for a demo without Wi-Fi.
    # live:   never use the sample data.
    DATA_MODE = os.environ.get("DATA_MODE", "auto").strip().lower()
