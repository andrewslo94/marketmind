# Capstone Rubric — Requirements MarketMind Must Meet

This file summarizes the OFFICIAL INFO SYS 201 capstone rubric. Where it conflicts with CLAUDE.md, **this file wins**. Grading: 9.5 pts project (6 minimum requirements, 1 public accessibility, 2.5 quality & ambition) + 1.5 pts presentation (graded separately).

## Instructions for Claude Code
1. Read this file, CLAUDE.md, and DEVLOG.md, then **audit the current project** against every item below.
2. Report back to me: what's already met, what's missing, and what conflicts — as a checklist. **Do not change code yet.**
3. Propose a short, prioritized plan of changes. Reuse existing working code; do not restart or rewrite what works.
4. After I approve, make changes in small steps (same working rules as CLAUDE.md), and log them in DEVLOG.md.

---

## 1. The assignment in one sentence
Use a coding agent to build a Python tool that solves a business or organizational problem for an identified person or group, helping them complete a meaningful task.

## 2. Minimum requirements (6 pts) — the app must do ALL of these
| # | Requirement | How MarketMind should meet it (verify in code) |
|---|---|---|
| 1 | **Clear purpose**: intended user + problem | Individual retail investor who struggles to understand how their portfolio is doing and why. State this on the home page and in the README. |
| 2 | **At least 3 meaningful user actions that work together** to complete a task | e.g., (1) add/edit/remove holdings → (2) view dashboard + stock detail → (3) review news/sentiment and research/concentration insights for those holdings. They must connect, not be separate mini-apps. |
| 3 | **Uses data**: loads existing data or accepts user data | User-entered holdings + market data + **bundled sample data** (see §4). |
| 4 | **Produces something lasting** after the program closes | SQLite database persists accounts/holdings. Optional bonus: export portfolio report to CSV. |
| 5 | **At least 2 rules/decisions** (calculations, validation, flags, logic) | Portfolio P/L and % return calculations; ticker/share/price validation; sector concentration-risk flag; research score rules; sentiment labeling rules. Document which ones count. |
| 6 | **Handles a foreseeable problem** | Invalid ticker, negative/zero shares or price, missing fields, duplicate holding, API unavailable or rate-limited, no internet → clear user message, no crash. |
| 7 | **Is tested**: normal use, a different meaningful scenario, at least one problem case; compare actual vs expected | Automated tests in `tests/` AND a `TESTING.md` table (what tested / expected / actual / pass-fail) with screenshots. |

## 3. Technical requirements — ⚠️ BIGGEST RISK
- The professor only guarantees **Python standard library, pandas, and seaborn**. Any other module needs his **approval before the due date**, or he won't install it to run the app.
- MarketMind currently uses (check `requirements.txt`) modules like Flask, Flask-Login, Flask-SQLAlchemy, python-dotenv, yfinance, requests, plotly, vaderSentiment.
- **Tasks:**
  - List every third-party module the project imports, why it's needed, and whether a standard-library or pandas/seaborn alternative exists.
  - **Minimize the list.** Examples: use the stdlib `sqlite3` instead of Flask-SQLAlchemy if practical; `urllib.request` instead of `requests`; read `.env` with a small helper instead of python-dotenv; use seaborn/matplotlib-generated images instead of plotly only if plotly isn't approved.
  - Produce a short, professional **module approval request** I can email to my professor (module, purpose, why no stdlib alternative).
  - Keep business logic (calculations, scoring, validation) in plain Python/pandas service files, separate from the web layer, so the UI could be swapped if a module is denied.
- I must be able to explain what the tool does and why — keep code understandable.

## 4. Data
- Simulated data or a found dataset is allowed. **Must provide sample data so the professor can test the tool.**
- The professor will NOT have my API keys. **The app must run fully without API keys**:
  - Add a **Demo/Sample Data mode** that activates automatically when keys are missing or APIs fail: a sample portfolio, a saved snapshot of prices/history, and sample news, stored in `data/sample/`.
  - Sample/snapshot data must be **clearly labeled in the UI** ("Sample data — snapshot from <date>"), never presented as live. This keeps our no-fake-data rule.
  - Provide a pre-made demo account or a one-click "Load sample portfolio" option.

## 5. Public accessibility (1 pt)
Option 1 (recommended): **public GitHub repository** the professor can download and run. Must include:
- All application files and sample data.
- `README.md` with: short description of what the tool does and who it's for, how to use it, and **step-by-step install/run instructions** (Mac and Windows), including how to run without API keys.
- `.env.example` (no real keys). `.env` and the database must stay git-ignored.
- Verify by cloning the repo into a fresh folder and following the README exactly.

## 6. Quality & ambition (2.5 pts)
Graded on: significance of the problem, **how well features work together**, how thoughtfully the tool serves its user, and care in development and testing. Expected effort: at least 3–6 hours with a coding agent (we're well beyond that — prioritize polish and reliability over more features).

**Assigned reading: "When Using AI Leads to Brain Fry" (Bedard et al.).** A good tool helps the user accomplish something meaningful rather than adding more steps or more information to manage. Apply this:
- Avoid information overload: the dashboard should answer "how am I doing and why?" at a glance.
- Prefer a few clear, summarized insights over many raw feeds.
- **Cut or shrink features that add noise** rather than value. Remaining unbuilt sections (e.g., global market intelligence) should be small or cut if time is short.

## 7. Submission items (I write these; help me prepare)
1. Public project link (state: downloadable project).
2. **Strategic Impact Memo, 500–800 words**: problem and user; data used and outputs; main actions and rules; how it was tested and what I learned; how it helps the user and whether it creates new work/decisions; what could go wrong and what must change before an organization relied on it; design choices (why the problem matters, what's beyond minimum, one limitation that needed careful thought, one tradeoff). **Must connect to the Brain Fry article.**
3. **Evidence of testing**: normal scenario, different scenario, problem case — each with what/expected/actual + screenshots or test output.
4. **AI Use Memo**: how I used the coding agent, examples of requests, what I checked or changed myself, problems encountered (DEVLOG.md is the source).
5. Contribution note (only if working with a partner).
- Submit as PDF or Word document.

## 8. Presentation (1.5 pts, separate)
5–8 minute live demo: the problem, intended user, motivation, the tool itself, evidence it works, and reflection on developing with a coding agent. Have the demo running from sample data so it works even if APIs or Wi-Fi fail.

## 9. Administrative (for me, not code)
- Pairs are the default; **working solo requires professor approval** — request it.
- Professor is available for consultation in class during Week 14.
