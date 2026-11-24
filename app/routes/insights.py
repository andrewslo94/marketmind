"""
app/routes/insights.py — Section E, Insights.

GET /insights/?a=AAPL&b=MSFT   four built-in questions answered from the
                               user's own data; a and b pick the companies
                               for "compare" (from the research list).
All answers come from services/insights.py.
"""
from flask import Blueprint, render_template, request
from flask_login import current_user, login_required

from app.models import Holding
from app.services import insights
from app.services import research_data as rd
from app.services.portfolio_calc import build_portfolio

insights_bp = Blueprint("insights", __name__, url_prefix="/insights")


@insights_bp.route("/")
@login_required
def index():
    holdings = Holding.query.filter_by(user_id=current_user.id).all()
    summary = build_portfolio(holdings)  # prices fetched (from the cache) once for all answers

    # "Compare": default to the first two of the user's holdings that are in the research list
    universe = rd.load_universe()
    held = [h.ticker for h in sorted(holdings, key=lambda h: h.ticker) if rd.get_company(h.ticker)]
    defaults = (held + [t for t in ("AAPL", "MSFT") if t not in held])[:2]
    a = (request.args.get("a") or defaults[0]).strip().upper()[:10]
    b = (request.args.get("b") or defaults[1]).strip().upper()[:10]

    answers = [
        insights.why_today(summary),
        insights.biggest_risks(summary),
        insights.rate_exposure(summary),
        insights.compare(a, b),
    ]
    by_sector = {}
    for c in universe:
        by_sector.setdefault(c.sector, []).append(c)
    return render_template("insights/index.html", answers=answers, by_sector=dict(sorted(by_sector.items())),
                           pick={"a": a, "b": b})
