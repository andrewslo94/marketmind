"""
app/routes/main.py — general pages (the home page) and the site-wide
"Sample data" label.

A Blueprint is a group of related routes. Instead of attaching every route
to the app directly, each area of the site gets its own blueprint, and
create_app() registers them all. This keeps routes organized as the app grows.
"""
from zoneinfo import ZoneInfo

from flask import Blueprint, current_app, g, render_template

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
