# Stroke Ledger

A website that runs on my computer for logging golf rounds and figuring out where I lose strokes.

I play golf, and I've worked at golf courses and in the golf section at Dick's.
Apps give you a score, but I wanted to know what to practice.

Made with Python, pandas, SQLite, Flask and Excel.

## What I found so far

After 8 rounds (144 holes), I average 86.4. Double bogeys or worse are only 18% of my holes,
but they cost me 55 strokes. I'm 115 over par in total. So avoiding blow-up holes should help
me more than making more birdies.

8 rounds is not a lot, and I haven't logged my putts yet. That's next.

## How to run it

1. Install Python 3.
2. In this folder, run `pip3 install -r requirements.txt`
3. Run `python3 app.py`
4. Go to http://127.0.0.1:5001

To run the tests: `python3 test_stroke_ledger.py`

## What it does

- **Log a round:** search for a course, pick your tees, type in your scores.
- **Insights:** your scores over time, what your bad holes cost you, and your average on par 3s,
  4s and 5s.
- **Strokes gained:** compares you to PGA Tour players. You only need yardage, putts and the
  length of your first putt. The math is explained in `docs/strokes_gained_methodology.md`.
- **Courses:** look up yardages, ratings and handicaps.

## The files

| File | What it does |
|---|---|
| `app.py` | The website pages |
| `database.py` | Opens the database and runs the SQL |
| `courses.py` | Courses, tees and scorecards |
| `online_courses.py` | Gets course data from OpenGolfAPI |
| `rounds.py` | Saves, edits and deletes rounds |
| `checks.py` | Checks what was typed in before it gets saved |
| `stats.py` | Scoring stats with pandas |
| `strokes_gained.py` | Strokes gained math |
| `import_round.py` | Loads a round from Excel |
| `audit_courses.py` | Checks how good the online course data is |
| `test_stroke_ledger.py` | Tests |

## Can the course data be trusted?

The course data is free and typed in by volunteers, so I checked it before relying on it.
I took 60 random courses in New Jersey, which had 248 sets of tees.

- 47% of the tees were incomplete. Most were missing yardages.
- Some courses had fake pars, like 14 par 5s.
- 4 courses had no scorecard at all.

So the app leaves bad numbers blank instead of guessing, tells you what's missing, and lets you
type in the real scorecard once. It then copies the pars to the other tees.

You can run the same check on any state with `python3 audit_courses.py`.

## How I built it

I used AI for a lot of this project, mostly for the parts I hadn't learned yet, like Flask,
SQL and HTML. The Python and pandas parts use what I learned in Application Development (ITM 251).

## Credit

Course data: © OpenStreetMap contributors (ODbL 1.0) via OpenGolfAPI.
Strokes gained numbers: Mark Broadie (2012) and the PGA Tour's 2010 putting data.
