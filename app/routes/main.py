"""
app/routes/main.py — general pages (the home page), the site-wide
"Sample data" label, and the friendly error pages.

A Blueprint is a group of related routes. Instead of attaching every route
to the app directly, each area of the site gets its own blueprint, and
create_app() registers them all. This keeps routes organized as the app grows.
"""
from zoneinfo import ZoneInfo

from flask import Blueprint, current_app, g, render_template

from app.extensions import db
from app.services import sample_data

# "main" is the blueprint's name. Templates link to its pages with
# url_for("main.home").
main_bp = Blueprint("main", __name__)

ET = ZoneInfo("America/New_York")


@main_bp.route("/")
def home():
    return render_template("home.html")


# A context processor runs just before any page is drawn and adds values the
# templates can use. This one feeds the "Sample data" banner in base.html. The
# cache sets g.sample_data_used whenever it hands out bundled sample data
# while this page is being built, so the banner appears exactly on the pages
# that show some, and never on pages with only live or locally saved data.
@main_bp.app_context_processor
def sample_data_notice():
    if not g.get("sample_data_used"):
        return {"sample_notice": None}
    info = sample_data.info()
    return {"sample_notice": {
        "date": info["created_at"].astimezone(ET).strftime("%b %d, %Y") if info else "an earlier date",
        "mode": current_app.config.get("DATA_MODE", "auto"),
    }}


# ---------- Friendly error pages (templates/error.html) ----------
# Without these, Flask shows a plain, unstyled page. Each message says what
# happened and what to do next; technical details stay in the server's log.
ERRORS = {
    400: ("This request couldn't be processed",
          "If you were submitting a form, the page may have expired. Go back, reload the page, and try again."),
    404: ("Page not found",
          "That address doesn't exist on MarketMind or isn't available to your account. "
          "Check the address, or use the menu above."),
    405: ("That address can't be opened directly",
          "It only works from a button or form on the site. Use the menu above to find the page you wanted."),
    500: ("Something went wrong on our side",
          "MarketMind hit an unexpected error, and the details were recorded in the server's log. "
          "Try again, or go back to a page that worked."),
}


def _error_page(code: int):
    heading, message = ERRORS[code]
    return render_template("error.html", code=code, heading=heading, message=message), code


# app_errorhandler (rather than errorhandler) makes each one apply to the whole
# site, not just this blueprint's pages.
@main_bp.app_errorhandler(400)
def bad_request(error):  # also catches a form submitted without a valid CSRF token
    return _error_page(400)


@main_bp.app_errorhandler(404)
def not_found(error):
    return _error_page(404)


@main_bp.app_errorhandler(405)
def method_not_allowed(error):  # e.g. typing /logout into the address bar
    return _error_page(405)


@main_bp.app_errorhandler(500)
def server_error(error):
    db.session.rollback()  # undo a half-finished database step so this page can still load
    return _error_page(500)
