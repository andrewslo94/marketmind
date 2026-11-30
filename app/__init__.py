"""
app/__init__.py — the application factory.

create_app() builds and configures the Flask app. Using a factory function
(instead of a global `app = Flask(...)`) makes it easy to create separate
apps for testing and to plug in blueprints, the database, and login later.
"""
import os
import secrets

from flask import Flask

from app.extensions import csrf, db, login_manager
from config import Config


def _load_or_create_secret_key(folder: str) -> str:
    """
    Read the key saved in instance/secret_key, or create one the first time.
    secrets.token_hex(32) gives 64 random hex characters from the operating
    system's secure random generator. The instance/ folder is git-ignored,
    so the key never goes to GitHub, and keeping it in a file means logins
    survive a restart.
    """
    path = os.path.join(folder, "secret_key")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            key = f.read().strip()
        if key:
            return key
    key = secrets.token_hex(32)
    with open(path, "w", encoding="utf-8") as f:
        f.write(key)
    os.chmod(path, 0o600)  # readable only by your user account (Mac/Linux; Windows ignores it)
    return key


def create_app(config_class=Config, instance_path=None):
    # instance_relative_config=True tells Flask the instance/ folder lives at
    # the project root — that's where the SQLite database goes. Tests pass
    # their own temporary folder as instance_path so they never touch it.
    app = Flask(__name__, instance_relative_config=True, instance_path=instance_path)
    app.config.from_object(config_class)

    # Create the instance/ folder if it doesn't exist yet (SQLite DB lives here).
    os.makedirs(app.instance_path, exist_ok=True)

    # The secret key signs the login cookie. It normally comes from .env; a
    # fresh download of the project has no .env, so make one instead of
    # refusing to start.
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _load_or_create_secret_key(app.instance_path)

    # Attach the extensions (created in app/extensions.py) to this app.
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Import the models so SQLAlchemy knows which tables exist, then create
    # any tables that are missing. Existing tables and data are left alone.
    from app import models  # noqa: F401  (imported for its side effect)

    with app.app_context():
        db.create_all()

    # Register blueprints (groups of routes). Imported here, inside the
    # function, so each blueprint is loaded when the app is built.
    from app.routes.auth import auth_bp
    from app.routes.insights import insights_bp
    from app.routes.main import main_bp
    from app.routes.market import market_bp
    from app.routes.news import news_bp
    from app.routes.portfolio import portfolio_bp
    from app.routes.research import research_bp
    from app.routes.stocks import stocks_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(portfolio_bp)
    app.register_blueprint(stocks_bp)
    app.register_blueprint(news_bp)
    app.register_blueprint(market_bp)
    app.register_blueprint(research_bp)
    app.register_blueprint(insights_bp)

    # Terminal commands, e.g. `flask --app run refresh-fundamentals` (app/cli.py).
    from app.cli import register_cli, register_research_commands

    register_cli(app)
    register_research_commands(app)

    return app
